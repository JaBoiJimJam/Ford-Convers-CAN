"""Tests with a pretend cluster. They need no hardware.

python -m unittest discover tests
"""

import contextlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulator"))

import frames  # noqa: E402
import ignition  # noqa: E402
from letters import encode  # noqa: E402
from radio_sim import RadioSim  # noqa: E402

FLOW_CONTROL = bytes.fromhex("3008000000000000")
ANSWERS_ON = {0x4B1: 0x4B9, 0x4C0: 0x4C8, 0x4C1: 0x4C9, 0x4C6: 0x4CE, 0x4C7: 0x4CF}


class Bench:
    """Runs a RadioSim against a clock of its own and gives flow control like the cluster."""

    def __init__(self, **options):
        self.now, self.sent, self.answers = 100.0, [], []
        with mock.patch("time.monotonic", lambda: self.now):
            self.sim = RadioSim(self.on_send, **options)

    def on_send(self, can_id, data):
        self.sent.append((can_id, bytes(data)))
        if data and data[0] >> 4 == 1 and can_id in ANSWERS_ON:
            self.answers.append((ANSWERS_ON[can_id], FLOW_CONTROL))

    def run(self, seconds):
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(round(seconds / 0.005)):
                self.now += 0.005
                self.sim.tick(self.now)
                answers, self.answers = self.answers, []
                for can_id, data in answers:
                    self.sim.on_frame(can_id, data, self.now)

    def cluster(self, can_id, data, seconds=1.0):
        """The cluster sends a frame. Returns what the simulator sent afterwards."""
        self.sent.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            self.sim.on_frame(can_id, bytes.fromhex(data), self.now)
        self.run(seconds)
        return self.sent

    def command(self, line, seconds=1.0):
        self.sent.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            self.sim.command(line, self.now)
        self.run(seconds)
        return self.sent

    def messages(self, tx):
        """The complete text messages sent on one ID."""
        done, size, body = [], 0, b""
        for data in (d for i, d in self.sent if i == tx):
            kind = data[0] >> 4
            if kind == 0:
                done.append(data[1 : 1 + data[0]])
            elif kind == 1:
                size, body = (data[0] & 15) << 8 | data[1], data[2:]
            elif kind == 2:
                body += data[1:]
                if size and len(body) >= size:
                    done.append(body[:size])
                    size = 0
        return done


class SimulatorTest(unittest.TestCase):
    def test_never_sends_the_clusters_ids(self):
        bench = Bench(full=True)
        bench.cluster(0x285, "600000", 20)
        self.assertFalse({i for i, _ in bench.sent} & frames.CLUSTER_IDS)

    def test_refuses_the_clusters_ids_in_commands(self):
        self.assertNotIn(0x287, [i for i, _ in Bench().command("send 287 03FC030003FC0000")])

    def test_phone_menu_needs_the_ignition(self):
        bench = Bench(phone=True)
        bench.run(5)
        self.assertEqual(bench.messages(0x4B1), [])
        bench.cluster(0x285, "200000", 15)
        for tx in (0x4B0, 0x4B1):
            messages = bench.messages(tx)
            self.assertEqual(messages[0], b"\x5b\x01\x01\x01" + frames.FUNCTIONS)
            self.assertEqual(messages[-1], b"\x55\x01\x01\x01" + frames.FUNCTIONS)

    def test_preset_list(self):
        bench = Bench()
        bench.cluster(0x1F1, "0000260100000000")
        message = bench.messages(0x4C1)[0]
        self.assertEqual(message[:3], b"\x0a\x2a\x01")
        self.assertEqual(len(message), 2 + 6 * 9)

    def test_am_lists_cross_over(self):
        """Asking for 6 means AM (reply 5), asking for 5 means AM-AST (reply 6), as in the car."""
        bench = Bench()
        for asked, reply, first in (("C6", 0xAA, b"  540kHz"), ("A6", 0xCA, b"  585kHz")):
            bench.cluster(0x1F1, f"0000{asked}0100000000")
            message = bench.messages(0x4C1)[0]
            self.assertEqual((message[1], message[3:11]), (reply, first))

    def test_line_in(self):
        bench = Bench()
        bench.cluster(0x1F2, "290B00FFFFA00000", 2)
        self.assertEqual(bench.sim.source, "line")
        self.assertIn((0x1E6, bytes.fromhex("800CE89B00")), bench.sent)
        bench.cluster(0x1F2, "200700FFFFA00000", 2)
        self.assertIn((0x1E6, bytes.fromhex("2809B0CE00")), bench.sent)

    def test_phone_book_and_dialling(self):
        bench = Bench(phone=True)
        bench.cluster(0x285, "200000", 15)
        bench.cluster(0x4CE, "0758000000000201")
        ack, page = bench.messages(0x4C6)
        self.assertEqual(ack, b"\x48\x30")
        self.assertTrue(page.startswith(b"\x48\x01\x01\x02\x10\x00\x01\x04Brown Alice\0"))
        bench.cluster(0x4CE, "020D030000000000")
        self.assertIn((0x2D0, bytes.fromhex("3422584200000000")), bench.sent)

    def test_destination_list_fits_the_cluster(self):
        bench = Bench(nav=True)
        bench.cluster(0x1F1, "0000000074060140")
        message = next(m for m in bench.messages(0x4C0) if m[0] == 0x35)
        self.assertEqual(message[2], 3)
        self.assertLessEqual(len(message), 50)

    def test_switched_off_radio_is_silent(self):
        bench = Bench()
        bench.command("radio off", 3)
        self.assertNotIn(0x1E6, [i for i, _ in bench.sent])

    def test_bad_commands_do_not_stop_it(self):
        bench = Bench()
        for line in ("cd load", "nav xx", "frame zz", "vol loud", "cd play 9", "nonsense", "ring"):
            bench.command(line, 0.1)
        self.assertTrue(bench.sim.running)


class DocumentationTest(unittest.TestCase):
    """The examples in the documentation are what the simulator really sends."""

    text = (ROOT / "docs" / "protocol.md").read_text(encoding="utf-8")

    def assert_documented(self, can_id, data):
        self.assertIn(f"{can_id:03X}  {data.hex(' ').upper()}", self.text)

    def test_arrow(self):
        sent = [(i, d) for i, d in Bench().command("nav C003 0.5 128", 0.1) if i == 0x4C0]
        self.assertEqual(len(sent), 2)
        for can_id, data in sent:
            self.assert_documented(can_id, data)

    def test_navigation_radio_and_radio_off(self):
        for table in (frames.NAV_RADIO, frames.RADIO_OFF):
            for can_id, data in table.items():
                if can_id not in (0x50C, 0x50F):  # unchanged while off
                    self.assert_documented(can_id, bytes.fromhex(data))

    def test_phone_functions(self):
        for _, message in frames.LINK_MESSAGES:
            if message:
                self.assertIn(message.hex(" ").upper(), self.text)

    def test_ignition(self):
        for can_id, data in ignition.IGNITION.items():
            self.assert_documented(can_id, bytes.fromhex(data))

    def test_cluster_ids(self):
        block = re.search(r"Don't send these:\*\*\n\n```text\n(.*?)```", self.text, re.S)[1]
        self.assertEqual({int(x, 16) for x in block.split()}, frames.CLUSTER_IDS)


class OtherTest(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(encode("Zoë"), b"Zo\xeb")
        self.assertEqual(encode("Жук"), bytes([0x8E, 0x79, 0xA5]))
        self.assertEqual(encode("Łódź"), bytes([0x1B, 0xF3, 0x64, 0x89]))

    def test_car_configuration(self):
        changes = ignition.parse_ccc("111=05,156=06")
        block16 = ignition.adjust(0x400, bytes([16, 1, 2, 3, 4, 5, 6, 7]), changes)
        block23 = ignition.adjust(0x400, bytes([23, 1, 2, 3, 4, 5, 6, 7]), changes)
        self.assertEqual(block16, bytes([16, 1, 2, 3, 4, 5, 6, 5]))
        self.assertEqual(block23, bytes([23, 1, 2, 6, 4, 5, 6, 7]))


if __name__ == "__main__":
    unittest.main()
