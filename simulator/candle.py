"""Access to USB-CAN adapters with candleLight (gs_usb) firmware.

    python candle.py                       list the adapters and their serial numbers
    python candle.py SERIAL [SECONDS]      listen-only: what is on this bus?

Used with two DSD TECH SH-C31G adapters on Windows. The adapter's 120 ohm resistor belongs on at the
bench and off in a car.

For another kind of adapter, write a class with the same methods: start(listen_only),
send(id, data) and receive(seconds) -> [(id, data), ...]. It needs the attribute errors and must
work as a context manager.
"""

import os
import queue
import sys
import threading
import time
from collections import Counter

import libusb_package
import usb.core

# pyusb looks for libusb-1.0.dll on PATH; the pip package ships one.
os.environ["PATH"] = (
    os.path.dirname(libusb_package.get_library_path()) + os.pathsep + os.environ["PATH"]
)

from gs_usb.constants import (
    CAN_EFF_FLAG,
    CAN_ERR_FLAG,
    CAN_RTR_FLAG,  # noqa: E402
    GS_CAN_MODE_HW_TIMESTAMP,
    GS_CAN_MODE_LISTEN_ONLY,
    GS_CAN_MODE_NORMAL,
)
from gs_usb.gs_usb import GsUsb  # noqa: E402
from gs_usb.gs_usb_frame import GsUsbFrame  # noqa: E402

RECEIVED = 0xFFFFFFFF  # echo_id of a frame from the bus; sent frames come back with others


def timing(cap, bitrate, sample_point=0.875):
    """Bit timing for this adapter's own CAN clock, as (prop, seg1, seg2, sjw, brp)."""
    options = []
    for quanta in range(8, 26):
        brp, rest = divmod(cap.fclk_can, bitrate * quanta)
        seg2 = round(quanta * (1 - sample_point))
        tseg1 = quanta - 1 - seg2  # minus the sync quantum
        if (
            not rest
            and cap.brp_min <= brp <= cap.brp_max
            and cap.tseg1_min <= tseg1 <= cap.tseg1_max
            and cap.tseg2_min <= seg2 <= cap.tseg2_max
        ):
            error = abs((1 + tseg1) / quanta - sample_point)
            options.append((error, -quanta, (1, tseg1 - 1, seg2, min(4, seg2, cap.sjw_max), brp)))
    if options:  # closest sample point, then the finest resolution
        return min(options)[2]
    raise RuntimeError(f"no exact timing for {bitrate} bit/s on a {cap.fclk_can} Hz clock")


def adapters():
    """Adapters by serial number, leaving out any another program has open."""
    found = {}
    for dev in GsUsb.scan():
        try:
            found[dev.serial_number] = dev
        except (ValueError, usb.core.USBError):
            pass
    return found


class Candle:
    """One adapter at 125 kbit/s. Use as a context manager."""

    def __init__(self, serial, listen_only=True, bitrate=125_000):
        found = adapters()
        if serial not in found:
            raise RuntimeError(
                f"adapter {serial} not found; connected: {', '.join(found) or 'none'}"
            )
        self.dev, self.serial = found[serial], serial
        self.frames, self.errors, self.running = queue.Queue(), 0, False
        self.start(listen_only, bitrate)

    def start(self, listen_only, bitrate=125_000):
        """(Re)start in listen-only or normal mode."""
        self.stop()
        if listen_only and not (self.dev.device_capability.feature & GS_CAN_MODE_LISTEN_ONLY):
            raise RuntimeError(f"{self.serial} has no listen-only mode")
        self.dev.set_timing(*timing(self.dev.device_capability, bitrate))
        mode = GS_CAN_MODE_LISTEN_ONLY if listen_only else GS_CAN_MODE_NORMAL
        self.dev.start(mode | GS_CAN_MODE_HW_TIMESTAMP)
        if listen_only and not self.dev.device_flags & GS_CAN_MODE_LISTEN_ONLY:
            self.stop()
            raise RuntimeError(f"{self.serial} did not enter listen-only mode")
        self.listen_only, self.running = listen_only, True
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        frame = GsUsbFrame()
        while self.running:
            if not self.dev.read(frame, 50) or frame.echo_id != RECEIVED:
                continue
            if frame.can_id & CAN_ERR_FLAG:
                self.errors += 1
            elif not frame.can_id & (CAN_EFF_FLAG | CAN_RTR_FLAG):
                self.frames.put((frame.can_id, bytes(frame.data[: frame.can_dlc])))

    def send(self, can_id, data):
        if self.listen_only:
            raise RuntimeError("cannot send in listen-only mode")
        self.dev.send(GsUsbFrame(can_id, data))

    def receive(self, seconds):
        """Everything received up to `seconds` from now."""
        frames, end = [], time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            try:
                frames.append(self.frames.get(timeout=left))
            except queue.Empty:
                break
        return frames

    def stop(self):
        if getattr(self, "running", False):
            self.running = False
            self.thread.join(1)
        if hasattr(self, "dev"):
            self.dev.stop()

    close = stop

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stop()


def raise_priority():
    """Keep other programs from delaying the frames: the cluster then acts as if the bus is lost."""
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x80)


def main():
    if len(sys.argv) == 1:
        found = adapters()
        print(f"{len(found)} adapter(s)")
        for serial, dev in found.items():
            listen = bool(dev.device_capability.feature & GS_CAN_MODE_LISTEN_ONLY)
            print(f"  {serial}  {dev.gs_usb.product}  listen-only: {listen}")
        return
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    with Candle(sys.argv[1]) as bus:
        frames = bus.receive(seconds)
        errors = bus.errors
    counts, last = Counter(i for i, _ in frames), dict(frames)
    print(f"{len(frames)} frames, {len(counts)} IDs, {errors} error reports")
    for can_id in sorted(counts):
        print(f"{can_id:03X} {counts[can_id]:6}  {last[can_id].hex(' ').upper()}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"Error: {error}")
