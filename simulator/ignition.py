"""Turn on a bench Convers+ by pretending to be the car on MS-CAN.

    python ignition.py SERIAL                    ten frames, enough to wake the cluster
    python ignition.py SERIAL --replay LOG       replay your own car's ignition cycle
    python ignition.py SERIAL --replay LOG --ccc 111=05,156=06

Ctrl+C turns the key off and stops. Start radio_sim.py first.

--replay plays the key-on once, the ignition-on part in a loop, and the key-off at the end. Record
it with record.py: ignition off, on for at least 15 s, off again. The cluster's own IDs are left
out, the clock is this PC's, the tank is full and the coolant at 90 C.

--ccc N=VV changes byte N (decimal) of the car configuration to VV (hexadecimal) in the replayed
400 broadcast. The cluster applies it at its NEXT start, so run this twice.

FOR THE BENCH ONLY. It listens first, and stops if it hears a car's body module. A recording holds
your VIN: don't share it.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from candle import Candle, raise_priority

# From beeline09's article (part 1), with speed (084) and engine revs (078) set to zero.
IGNITION = {
    0x222: "00002C000000BA66",
    0x040: "FFFFFFFFFFFFFFFF",
    0x050: "01061B4601011100",
    0x078: "0040097820000000",
    0x084: "0300008000000000",
    0x048: "1FFF78092700E0A0",
    0x08B: "00000030001D1EFF",
    0x120: "0000000201000000",
    0x220: "FF00FFFF00000000",
    0x06B: "43D2FFFFFFFFFF00",
}
# 048 b4 is the key: 26 ignition on, 25 stopping, 21 off, 20 asleep.
KEY_OFF = [(0x25, 1.0), (0x21, 4.0), (0x20, 3.0)]
CLUSTER_IDS = {0x018, 0x030, 0x060, 0x067, 0x230, 0x270, 0x511}  # sent by the cluster itself
CAR_ONLY = {
    0x010, 0x040, 0x048, 0x050, 0x068, 0x06B, 0x078, 0x084,
    0x08B, 0x110, 0x120, 0x138, 0x200, 0x220, 0x260, 0x280,
}  # fmt: skip


def parse_ccc(text):
    changes = {}
    for item in text.split(","):
        number, _, value = item.partition("=")
        changes[int(number)] = int(value, 16)
    if not all(0 <= n < 252 and 0 <= v < 256 for n, v in changes.items()):
        raise ValueError("N is 0-251, VV is 00-FF")
    return changes


def load_recording(path):
    """Split a candump recording into (key-on, ignition-on loop, key-off)."""
    recording = []
    for line in Path(path).read_text(encoding="ascii").splitlines():
        stamp, _, frame = line.split()
        can_id, data = frame.split("#")
        can_id = int(can_id, 16)
        if can_id not in CLUSTER_IDS:
            recording.append((float(stamp.strip("()")), can_id, bytes.fromhex(data)))
    keys = [(t, d[4]) for t, i, d in recording if i == 0x048 and len(d) > 4]
    on = next((t for t, key in keys if key == 0x26), None)
    off = next((t for t, key in keys if on and t > on and key in (0x25, 0x21)), None)
    if on is None or off is None or off - on < 15:
        raise RuntimeError("the recording needs an ignition cycle, on for at least 15 s")

    def part(start, end):
        return [f for f in recording if start <= f[0] < end]

    return part(on - 1, on + 5), part(on + 5, off - 1), part(off - 0.5, off + 3)


def adjust(can_id, data, ccc):
    """Rewrite the frames of a recording that hold time, fuel, coolant and car configuration."""
    if can_id == 0x400 and data:  # <block 1-36> and 7 bytes
        data = bytearray(data)
        for number, value in ccc.items():
            if number // 7 + 1 == data[0]:
                data[1 + number % 7] = value
        return bytes(data)
    if can_id in (0x080, 0x110):  # date and time
        n = datetime.now()
        fields = [n.year % 100, n.month, n.day, n.hour, n.minute, n.second]
        if can_id == 0x110:
            fields = [n.second, n.minute, n.hour, n.day, n.month, n.year % 100]
        return bytes(fields) + data[6:]
    if can_id == 0x08B:  # b6: fuel, 0 = full
        return data[:6] + b"\x00" + data[7:]
    if can_id == 0x260:  # b7: coolant, degrees C + 60
        return data[:7] + bytes([90 + 60])
    return data


class Bench:
    def __init__(self, bus, ccc):
        self.bus, self.ccc = bus, ccc

    def play(self, recording):
        """Send recorded frames with their own timing."""
        start, first = time.monotonic(), recording[0][0]
        for t, can_id, data in recording:
            left = start + (t - first) - time.monotonic()
            if left > 0:
                self.listen(left)
            self.bus.send(can_id, adjust(can_id, data, self.ccc))

    def hold(self, seconds, key=None):
        """Send the ten frames every 100 ms, with 048 b4 set to a key position."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for can_id, text in IGNITION.items():
                data = bytes.fromhex(text)
                if can_id == 0x048 and key is not None:
                    data = data[:4] + bytes([key]) + data[5:]
                self.bus.send(can_id, data)
            self.listen(0.1)

    def listen(self, seconds):
        """Wait, and drop what the cluster sends meanwhile."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.bus.receive(left)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("serial", help="serial number of the adapter on MS-CAN")
    parser.add_argument("--replay", metavar="LOG", help="your own recording of an ignition cycle")
    parser.add_argument("--ccc", metavar="N=VV[,N=VV]", type=parse_ccc, default={})
    args = parser.parse_args()
    if args.ccc and not args.replay:
        parser.error("--ccc needs --replay: the ten frames hold no car configuration")
    parts = load_recording(args.replay) if args.replay else None
    raise_priority()
    with Candle(args.serial) as bus:
        heard = {can_id for can_id, _ in bus.receive(2)}  # listen-only first
        if heard & CAR_ONLY:
            raise RuntimeError("this is a real car's MS-CAN. Nothing sent.")
        bus.start(listen_only=False)
        bench = Bench(bus, args.ccc)
        print("Ignition on. Ctrl+C turns it off.", flush=True)
        try:
            if parts:
                bench.play(parts[0])
            while True:
                if parts:
                    bench.play(parts[1])
                else:
                    bench.hold(1.0)
        except KeyboardInterrupt:
            print("Turning the key off", flush=True)
        if parts:
            bench.play(parts[2])
        else:
            for key, seconds in KEY_OFF:
                bench.hold(seconds, key)
        print(f"Stopped. CAN error reports: {bus.errors}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError) as error:
        sys.exit(f"Error: {error}")
