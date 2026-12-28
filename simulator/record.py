"""Record one or more CAN buses in listen-only mode, in candump format. It never sends anything.

    python record.py SECONDS NAME SERIAL:BUS[:BITRATE] [SERIAL:BUS[:BITRATE] ...]

BUS is a label such as ms or mm. The bit rate is 125000 unless you give one. Example:

    python record.py 300 radio-test SERIAL1:ms SERIAL2:mm

The file goes to recordings/. All buses share one file and one clock, so you can follow a button
press from one bus to the other. Ctrl+C stops early and keeps what was recorded.

A recording from a car holds your VIN, and phone names and numbers. Don't share it as it is.
"""

import sys
import time
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path

from candle import Candle


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    seconds, name = float(sys.argv[1]), sys.argv[2]
    buses = []
    for spec in sys.argv[3:]:
        serial, label, *rate = spec.split(":")
        buses.append((serial, label, int(rate[0]) if rate else 125_000))
    path = Path("recordings") / f"{datetime.now():%Y%m%d-%H%M%S}-{name}.log"
    path.parent.mkdir(exist_ok=True)
    counts = {label: 0 for _, label, _ in buses}
    with ExitStack() as stack, open(path, "w") as out:
        opened = [
            (label, stack.enter_context(Candle(serial, bitrate=rate)))
            for serial, label, rate in buses
        ]  # listen-only by default
        print(f"Recording {seconds:g} s of {', '.join(counts)} to {path}", flush=True)
        end = time.monotonic() + seconds
        try:
            while time.monotonic() < end:
                for label, bus in opened:
                    for can_id, data in bus.receive(0.02):
                        out.write(
                            f"({time.time():.6f}) {label} {can_id:03X}#{data.hex().upper()}\n"
                        )
                        counts[label] += 1
        except KeyboardInterrupt:
            print("Stopped early", flush=True)
        errors = {label: bus.errors for label, bus in opened}
    for label in counts:
        print(f"{label}: {counts[label]} frames, {errors[label]} error reports")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"Error: {error}")
