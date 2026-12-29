"""Pretend to be the factory radio and Bluetooth module on a bench Convers+'s MM-CAN.

    python radio_sim.py SERIAL [--phone] [--full] [--nav | --sony] [--log FILE]

Starts as a single-CD Sony playing the radio, with nothing connected. Type 'help' while it runs.
All stations, contacts, songs and destinations are made up (samples.py) and no real call is made.

Start this BEFORE the ignition (ignition.py). Otherwise the CD track list can hang.

FOR THE BENCH ONLY. It listens first, and stops if it hears a car's radio or Bluetooth module.
"""

import argparse
import queue
import sys
import threading
import time

import frames as fr
import samples
import usb_stick
from candle import Candle, raise_priority
from cd_changer import Changer
from isotp import Channel
from letters import encode

HELP = """
  phone on | phone off            connect / disconnect the phone (Phone menu)
  ring NAME or NUMBER             incoming call
  answer | hangup                 same as the buttons on the steering column
  radio | cd | bt | line | none   switch the source; none = radio on, no active source
  radio off | radio on            switch the radio off and on
  usb | ipod | unplug             plug in a USB stick or an iPod / pull it out
  player on | player off          a Bluetooth audio player is streaming / is not
  cd load N | cd eject | cd take  load slot N (1-4), eject the disc, take it out
  cd play DISC [TRACK]
  cd single | cd six              radio model: single CD or 6-CD changer
  cd mp3 | cd audio               disc type: with or without the MP3 symbol
  vol N | vol NAME N              volume 0-30; NAME = main, nav, ta, phone, voice
  voice | voice no | voice dial 123
  nav C003 0.8 [BAR] [UNIT]       arrow: direction and type, distance, bar 0-255, unit 0-3
  nav home | nav stop             start / stop a pretend drive
  nav raw HEX                     any message on 4C0
  frame ID HEX | frame ID         send HEX in place of a simulator frame / back to normal
  send ID HEX                     send one frame
  quit"""


def text(value):
    """A text as the cluster wants it: its own character set, closed by a zero byte."""
    return encode(value) + b"\0"


def hexa(value):
    return bytes.fromhex(value)


class RadioSim:
    """Everything the radio and the Bluetooth module do. All times are time.monotonic()."""

    def __init__(self, send, nav=False, sony=False, phone=False, full=False):
        self.override = {}  # CAN ID -> data, from the 'frame' command
        self.send = lambda can_id, data: send(can_id, self.override.get(can_id, data))
        self.channels = {  # sending ID -> channel; the cluster answers on the ID in self.rx
            0x4B0: Channel(0x4B0, blind=True),
            0x4B1: Channel(0x4B1),
            0x4C0: Channel(0x4C0),
            0x4C1: Channel(0x4C1),
            0x4C2: Channel(0x4C2, blind=True),
            0x4C6: Channel(0x4C6),
            0x4C7: Channel(0x4C7),
        }
        self.rx = {
            0x4B8: 0x4B0,
            0x4B9: 0x4B1,
            0x4C8: 0x4C0,
            0x4C9: 0x4C1,
            0x4CA: 0x4C2,
            0x4CE: 0x4C6,
            0x4CF: 0x4C7,
        }
        now = time.monotonic()
        self.running, self.power = True, True
        self.later = []  # frames to send at a later time: (time, ID, data)
        # The next time each periodic frame is due, spread over its period.
        self.due = {i: now + 0.02 * k for k, i in enumerate(fr.BACKGROUND)}
        self.name_due = now
        # Radio
        self.nav_radio = nav
        self.bt_nav = not nav and not sony  # navigation in the Bluetooth module
        self.codes, self.radio_codes = dict(fr.SOURCE_1E6), dict(fr.RADIO_CODE)
        self.source, self.changed_at, self.radio_pending = "radio", -9.0, 0.0
        self.band, self.preset = 1, dict.fromkeys(samples.PRESETS, 1)
        self.volume = {"main": 4, "nav": 7, "ta": 7, "phone": 19, "voice": 7}
        self.vol_target, self.vol_step_at, self.vol_fast_until, self.vol_sent = {}, 0.0, 0.0, 0.0
        # CD
        self.cd = Changer((1, 2, 3) if full else ())
        self.cd_text_at, self.cd_new_disc, self.cd_tick_at = 0.0, False, now
        self.cd_model(not full, quiet=True)
        # iPod, USB stick, Bluetooth audio
        self.device, self.unplugged, self.unplug_at = ("ipod" if full else None), "none", -9.0
        self.player, self.player_since = full, now
        self.ipod_path, self.ipod_track, self.ipod_since = self.ipod_position(), 1, now
        self.ipod_text_times = []
        self.usb_plug, self.usb_track, self.usb_since = now, 1, now
        self.usb_info_at = self.usb_text_at = self.usb_again_at = 0.0
        # Phone
        self.phone = phone or full
        self.ignition_at = self.linked_at = None
        self.link_step, self.link_due = 0, []
        self.call, self.party, self.call_since = "idle", None, 0.0
        self.call_audio, self.last_number = False, samples.CONTACTS[1][1]
        self.buttons = (0x03, None)  # 287 b0, b2
        # Voice
        self.voice, self.voice_since, self.voice_flip, self.voice_due = None, 0.0, False, []
        # Navigation
        self.arrow, self.arrow_sent, self.drive, self.nav_sent = None, 0.0, None, 0.0
        self.nav_refused = None

    # --- periodic frames ----------------------------------------------------------------------

    def ipod_position(self):
        return hexa("000000007C000001" if self.device == "ipod" else "000000007C000000")

    def frame(self, can_id, now):
        """The current data of one periodic frame, or None to leave it out."""
        if not self.power:
            if can_id in fr.RADIO_OFF_SILENT:
                return None
            if can_id in fr.RADIO_OFF:
                return hexa(fr.RADIO_OFF[can_id])
        live = getattr(self, f"frame_{can_id:03x}", None)
        return live(now) if live else hexa(fr.BACKGROUND[can_id][1])

    def frame_1e6(self, now):
        """The current source. During a call or voice session it alternates with the muted one."""
        if self.voice:
            if now - self.voice_since < 0.5:
                return None  # VOICE_START is still going out
            self.voice_flip = not self.voice_flip
            muted = f"800CE6{self.codes[self.source]:02X}00"
            return hexa(muted if self.voice_flip else "800CE84400")
        if self.call_audio:
            return hexa("800CE6DB00" if int(now) % 2 else "800CE86100")
        return hexa(f"800CE8{self.codes[self.source]:02X}00")

    def frame_2d0(self, now):
        """Phone and call state, and the source in b0 and b3."""
        if self.call != "idle":
            return hexa(fr.CALL_2D0[self.call])
        high = 0x20 if self.voice else fr.SOURCE_2D0_HIGH.get(self.source, 0xC0)
        if self.linked_at is None:
            return bytes([0, 0, 0x18, high | 8, 0, 0, 0, 0])
        start = fr.LINK_2D0[max(self.link_step, 1) - 1][1]
        head = hexa(start) if start else bytes([fr.SOURCE_2D0.get(self.source, 0x34), 0x02, 0x58])
        return head + bytes([high | 1, 0, 0, 0, 0])

    def frame_2d1(self, now):
        return bytes([0, 0, 0, fr.VOICE_2D1[self.voice], 0x02, 0x20, 0x10, 0])

    def tuner(self):
        """The radio's tuner frames for the current preset."""
        k = self.preset[self.band]
        name, freq, pi = samples.PRESETS[self.band][k - 1]
        fm, code = self.band in fr.FM_LISTS, fr.BAND_CODE[self.band]
        n = round((freq - 76) / 0.05) if fm else freq - 153
        pi = pi.to_bytes(2, "big")
        position = bytes([k * 2 + (0 if fm else 1)])
        return {
            0x2D5: bytes([code]) + position + pi + bytes([0xC0 | n >> 8, n & 255, 0x48]),
            0x2DC: self.cd.frame_2dc(k),
            0x2DE: bytes([code]) + (pi + hexa("0080000000") if fm else bytes(7)),
            0x1E9: encode(name).ljust(8)[:8],
        }

    def frame_2d5(self, now):
        return self.tuner()[0x2D5]

    def frame_2dc(self, now):
        return self.tuner()[0x2DC]

    def frame_2de(self, now):
        return self.tuner()[0x2DE]

    def frame_2d8(self, now):
        """b0 bit 80 = the tuner is on FM whatever the source, bit 40 = station name received."""
        fm = self.band in fr.FM_LISTS
        flags = 0x08 | (0x80 if fm else 0) | (0x40 if fm and self.source == "radio" else 0)
        discs = 0x02 if self.cd.discs else 0x04
        return bytes([flags, self.volume["main"] << 3 | discs, 0x17])

    def frame_2d9(self, now):
        first = 0x01 if now - self.changed_at < 0.1 else 0x04
        levels = bytes(self.volume[k] << 3 for k in ("nav", "ta", "phone", "voice"))
        return bytes([first, 0x77, 0x77, 0x02]) + levels

    def frame_2da(self, now):
        return self.cd.frame_2da()

    def frame_2db(self, now):
        return self.cd.frame_2db()

    def frame_2e0(self, now):
        if self.call != "connected":
            return hexa("FFFF000200000000")
        return int(now - self.call_since).to_bytes(2, "big") + hexa("000200000000")

    def frame_2e3(self, now):
        return b"\x0a" if self.nav_radio else b"\x02"

    def frame_2e5(self, now):
        if self.device == "usb":
            return usb_stick.frame_2e5(now - self.usb_plug, self.source == "usb")
        if self.device == "ipod":
            return bytes([0x24, 0x4C if self.source == "ipod" else 0x6C]) + hexa("050141000000")
        if now - self.unplug_at < 0.1:
            return None  # UNPLUG_2E5 is still going out
        return hexa(fr.UNPLUG_2E5[self.unplugged][-1][1])

    def frame_2e7(self, now):
        if self.source == "ipod":
            return min(int(now - self.ipod_since) + 100, 0xFFFE).to_bytes(2, "big") + hexa("FFFF00000000")
        if self.source == "usb":
            return b"\xff\xff" + (int(now - self.usb_since) + 100).to_bytes(2, "big") + bytes(4)
        return hexa("FFFFFFFF00000000")

    def frame_2e8(self, now):
        track = self.usb_track if self.device == "usb" else 0
        return bytes(2) + track.to_bytes(2, "big") + bytes(4)

    def frame_2e9(self, now):
        return self.ipod_path

    def frame_2ea(self, now):
        if not self.player:  # 0C 04 on Bluetooth audio = "No active player"
            return hexa("00000000FFF40C04" if self.source == "bt" else "00000000FFF40404")
        state = (0x2A if self.source == "bt" else 0x25) | (0x04 if self.call_audio else 0)
        return hexa("00000000FFF5") + bytes([state, 0x16])

    def frame_2ec(self, now):
        """Bluetooth track time. It must not jump back, or the playing screen pops up again."""
        if self.source != "bt" or not self.player:
            return hexa("FFFF000000000000")
        return (int(now - self.player_since) + 100).to_bytes(2, "big") + bytes(6)

    def frame_4d0(self, now):
        """The radio type: 22 Sony, 62 navigation radio; 94 single CD, D3 six discs."""
        cd = 0x94 if self.cd.single else 0xD3
        return bytes([0x62, cd, 0xCC, 0x20] if self.nav_radio else [0x22, cd, 0x4C, 0x20])

    def frame_4db(self, now):
        return bytes([0x38 if self.bt_nav else 0x18, 0x05]) + bytes(6)  # bit 20 = navigation

    def frame_50c(self, now):
        return hexa("0F0208" if self.voice else fr.SOURCE_50C[self.source])

    # --- sources and the tuner ----------------------------------------------------------------

    def after(self, now, sequence, **values):
        """Send a list of (seconds, ID, data) from now on."""
        self.later += [(now + at, i, hexa(data.format(**values))) for at, i, data in sequence]

    def tuner_changed(self, now):
        self.changed_at = now
        for can_id, data in self.tuner().items():
            self.send(can_id, data)

    def switch(self, source, now, ipod_text=True):
        """Change the source and announce it, as the radio and the Bluetooth module do."""
        if source == self.source:
            return
        old, self.source = self.source, source
        self.cd.on_cd = source == "cd"
        print(f"  source: {source}")
        if source in self.radio_codes:
            at = now
            if old in fr.BT_MODULE_CODE:  # the Bluetooth module lets go of the audio first
                self.after(now, fr.HANDOVER["radio"], old=fr.BT_MODULE_CODE[old])
                at += 0.15
            if old in self.radio_codes or source == "cd":
                announce = [(0.00, 0x1E6, "24{radio}CE00")]
                for delay, step, code in (
                    (0.02, "E4", "new"),
                    (0.05, "E6", "old"),
                    (0.10, "E2", "old"),
                    (0.20, "E8", "new"),
                ):
                    announce.append((delay, 0x1E6, f"800C{step}{{{code}}}00"))
                self.after(
                    at,
                    announce,
                    radio=self.radio_codes[source],
                    new=f"{self.codes[source]:02X}",
                    old=f"{self.codes[old]:02X}",
                )
            if source == "cd":
                self.cd_text_at = now + 0.25
        else:
            self.after(now, fr.HANDOVER[source])
        if source == "ipod":
            self.ipod_since = now
            if ipod_text:
                self.send_ipod_text()
        elif source == "usb":
            self.usb_since, self.usb_text_at = now, now + 1.3
        elif source == "bt":
            self.player_since = now

    def radio_power(self, on, now):
        if on == self.power:
            print(f"  radio: already {'on' if on else 'off'}")
            return
        print(f"  radio: {'on' if on else 'off'}")
        self.power, self.cd.on_cd = on, on and self.source == "cd"
        if not on:
            self.arrow = self.drive = None
            for can_id, data in fr.RADIO_OFF.items():
                self.send(can_id, hexa(data))
            return
        self.send(0x2E3, self.frame_2e3(now))
        code = f"{self.codes[self.source]:02X}"
        self.after(now, [(0.0, 0x1E6, "800CE4{c}00"), (0.8, 0x1E6, "800CE8{c}00")], c=code)
        self.tuner_changed(now)
        if self.source == "cd":
            self.cd_text_at = now + 1.0

    def on_1f2(self, data, now):
        """The cluster's source menu, or OK in its Navigation menu."""
        if not self.power:
            print("  the radio is off, ignored")
            return
        if self.nav_radio and data[:2] == b"\x0c\x0e" and len(data) >= 7:
            self.nav_ok(data[5] >> 5, data[6], now)
            return
        source = fr.SOURCE_REQUEST.get(bytes(data[:2]))
        if source is None:
            print(f"  not handled: 1F2 {data.hex(' ').upper()}")
        elif source == "radio":
            if self.source != "radio":
                # Wait for 1F1 (band and preset) before answering. Without one, play as before.
                self.radio_pending = now + 0.3
        elif source == "cd" and not self.cd.discs:
            print("  cd: no discs ('cd load 1')")
        elif source in ("usb", "ipod") and source != self.device:
            print(f"  {source}: not plugged in")
        elif source != self.source:
            self.switch(source, now)
            self.tuner_changed(now)

    def on_1f1(self, data, now):
        """A preset was chosen (b0), or the cluster asks for a list (b2 and b3, or b4 to b7)."""
        if len(data) < 4:
            return
        if data[0]:
            self.radio_pending = 0.0
            band, k = data[0] >> 5, data[0] & 0x0F
            if band in samples.PRESETS:
                self.band = band
            if 1 <= k <= 10:
                self.preset[self.band] = k
            self.switch("radio", now)
            print(f"  radio: {fr.BAND_NAME[self.band]} preset {self.preset[self.band]}")
            self.tuner_changed(now)
            return
        if self.nav_radio and data[2] == 0 and len(data) >= 8 and data[4]:
            self.send_nav_list(data)
            return
        which, rows, first = data[2] >> 5, data[2] & 0x1F, data[3]
        which = fr.LIST_ASKED.get(which, which)
        presets = samples.PRESETS.get(which)
        if presets is None or not 1 <= first <= len(presets):
            print(f"  not handled: 1F1 {data.hex(' ').upper()}")
            return
        body = bytes([0x0A, which << 5 | len(presets)])
        for k in range(first, min(first + rows, len(presets) + 1)):
            name, freq, _ = presets[k - 1]
            if which in fr.FM_LISTS:
                label = encode(name).ljust(8)
            else:
                label = b"%5dkHz" % freq
            body += bytes([k]) + label[:8]
        self.channels[0x4C1].queue(body)

    # --- volume -------------------------------------------------------------------------------

    def set_volume(self, name, level):
        if name not in self.volume:
            print(f"  volume: one of {', '.join(self.volume)}")
            return
        self.vol_target[name] = max(0, min(30, level))

    def volume_tick(self, now):
        """Turn the volume like a knob: one step every 0.1 s, each sent at once."""
        if self.vol_target and now >= self.vol_step_at:
            self.vol_step_at = now + 0.1
            for name, goal in list(self.vol_target.items()):
                self.volume[name] += (goal > self.volume[name]) - (goal < self.volume[name])
                if self.volume[name] == goal:
                    del self.vol_target[name]
            self.vol_fast_until, self.vol_sent = now + 2.0, 0.0
        if self.power and now < self.vol_fast_until and now - self.vol_sent >= 0.1:
            self.vol_sent = now
            self.send(0x2D8, self.frame_2d8(now))
            self.send(0x2D9, self.frame_2d9(now))

    # --- CD -----------------------------------------------------------------------------------

    def cd_model(self, single, quiet=False):
        self.cd.single = single
        self.codes["cd"], self.radio_codes["cd"] = fr.CD_CODES[single]
        if not quiet:
            self.send(0x4D0, self.frame_4d0(0))
            self.send(0x2DA, self.cd.frame_2da())
            print(f"  cd: {'single CD' if single else '6-CD changer'}")

    def on_1f0(self, data, now):
        """A disc or a track was chosen: b0 high digit = disc (0 = this one), b6 = track."""
        if len(data) < 7:
            return
        disc, track = data[0] >> 4 or self.cd.disc, data[6] or 1
        if disc not in self.cd.discs:
            print(f"  cd: no disc {disc}")
            return
        self.cd.play(disc, track, now)
        print(f"  cd: disc {disc} track {track}")
        if self.source != "cd":
            self.switch("cd", now)
            self.tuner_changed(now)

    def on_1f3(self, data, now):
        body = self.cd.track_list(data)
        if body is None:
            print(f"  not handled: 1F3 {data.hex(' ').upper()}")
        else:
            self.channels[0x4C1].queue(body)

    def cd_tick(self, now):
        self.cd.tick(now, now - self.cd_tick_at)
        self.cd_tick_at = now
        events, self.cd.events = self.cd.events, []
        for kind, value in events:
            if kind == "clear":
                for message in self.cd.clear():
                    self.channels[0x4C1].queue(message)
                self.send(0x2DC, self.frame_2dc(now))
                self.send(0x2DA, self.frame_2da(now))
                self.send(0x2DB, self.frame_2db(now))  # the track count goes before the text
                print(f"  cd: {self.cd.state} (disc {self.cd.disc})")
            elif kind == "text" and self.source == "cd":
                self.cd_text_at, self.cd_new_disc = now + 0.1, value
            elif kind == "source" and value != self.source:
                self.switch(value, now)
                self.tuner_changed(now)
        if self.cd_text_at and now >= self.cd_text_at:
            self.cd_text_at = 0.0
            if self.source == "cd" and self.cd.state == "playing":
                for message in self.cd.text(self.cd_new_disc):
                    self.channels[0x4C1].queue(message)

    # --- iPod ---------------------------------------------------------------------------------

    # The kinds of rows at each level of a category, with the <kind> byte of the reply.
    IPOD_LEVELS = {
        1: [("Playlist", 0x23), ("Track", 0x85)],
        2: [("Artist", 0x42), ("Album", 0x23), ("Track", 0x85)],
        3: [("Album", 0x23), ("Track", 0x85)],
        4: [("Genre", 0x64), ("Artist", 0x42), ("Album", 0x23), ("Track", 0x85)],
        5: [("Track", 0x85)],
        0x1F: [("Track", 0x85)],
    }

    def on_1fc(self, data, now):
        """An iPod list is wanted: b4 = category and 'one row only', b7 = first row."""
        if len(data) < 8:
            return
        category, single, start = (data[4] & 0x7C) >> 2, data[4] & 0x80, data[7] or 1
        head = b"\x51\x14\x01\x01" + data[:4]
        if category == 0:
            count = len(samples.IPOD_ROOT)
            body = head + bytes([0, 0, 0, count, count, 0])
            for k, name in enumerate(samples.IPOD_ROOT, 1):
                body += k.to_bytes(2, "big") + text(name)
        elif category in self.IPOD_LEVELS:
            levels = self.IPOD_LEVELS[category]
            chosen = ([data[5]] if category == 4 else []) + [data[3], data[1]]
            kind, flag = levels[min(sum(1 for c in chosen if c), len(levels) - 1)]
            list_type = category | (0x20 if category == 4 and data[5] else 0)
            total = samples.IPOD_TOTAL
            count = 1 if single else max(0, min(6, total - start + 1))
            body = head + bytes([0, list_type]) + total.to_bytes(2, "big") + bytes([count, flag])
            for k in range(start, start + count):
                body += k.to_bytes(2, "big") + text(f"{kind} {k:02d}")
        else:
            print(f"  not handled: 1FC {data.hex(' ').upper()}")
            return
        self.channels[0x4C7].queue(b"\x51\x14\x30")
        self.channels[0x4C7].queue(body)

    def on_1fb(self, data, now):
        """An iPod row was chosen. Same layout as 1FC; 2E9 repeats it."""
        if len(data) < 8 or not data[4] & 0x7C:
            return
        self.switch("ipod", now, ipod_text=False)
        self.ipod_path, self.ipod_track, self.ipod_since = bytes(data), data[7] or 1, now
        print(f"  ipod: playing track {self.ipod_track}")
        self.ipod_text_times = [(now + 0.6, True), (now + 2.0, False)]

    def send_ipod_text(self, clear=False):
        k = self.ipod_track
        if clear:
            for code in (0x46, 0x42, 0x3F, 0x45):
                for tx in (0x4C7, 0x4C2):
                    self.channels[tx].queue(bytes([code, 0x14, 0x11]))
        for code, value in (
            (0x46, f"Track {k:02d}"),
            (0x42, "Artist 01"),
            (0x3F, "Album 01"),
            (0x45, "Genre 01"),
        ):
            self.channels[0x4C7].queue(bytes([code, 0x14, 1, 1]) + text(value))

    # --- USB stick ----------------------------------------------------------------------------

    def plug(self, device, now):
        if device == self.device:
            return
        if self.source in ("usb", "ipod"):
            self.switch("radio", now)
            self.tuner_changed(now)
        self.device, self.usb_plug = device, now
        self.ipod_path = self.ipod_position()
        print(f"  plugged in: {device}")
        if device == "usb":
            self.usb_info_at = now + 2.4  # when the stick has mounted
            self.send(0x50C, hexa("0F0280"))

    def on_usb_list(self, data, now, tx):
        if self.device != "usb" or data[0] == 0x80:  # 80 = the release after each request
            return
        reply = usb_stick.track_list(data)
        if reply is None:
            print(f"  not handled: USB list {data.hex(' ').upper()}")
            return
        for message in reply:
            self.channels[tx].queue(message)

    def on_1f8(self, data, now):
        if self.device != "usb" or len(data) < 8 or data[0] != 0x06:
            return
        track = data[7]
        if not 1 <= track <= len(usb_stick.TRACKS):
            print(f"  usb: no track {track}")
            return
        self.usb_track, self.usb_again_at = track, 0.0
        print(f"  usb: playing {usb_stick.TRACKS[track - 1]['file']}")
        if self.source != "usb":
            self.switch("usb", now)
            self.tuner_changed(now)
        else:
            self.usb_since, self.usb_text_at = now, now + 0.3

    def usb_tick(self, now):
        channel = self.channels[0x4C7]
        if self.usb_info_at and now >= self.usb_info_at:
            self.usb_info_at = 0.0
            channel.queue(usb_stick.info())
        if self.usb_text_at and now >= self.usb_text_at:
            # Clear the old text, send the new one, and send it again 1.4 s later.
            self.usb_text_at, self.usb_again_at = 0.0, now + 1.4
            channel.queue(usb_stick.info())
            for code in (0x46, 0x42, 0x3F, 0x45, 0x43, 0x44):
                for tx in (0x4C7, 0x4C2):
                    self.channels[tx].queue(bytes([code, 0x13, 0x11]))
            for message in usb_stick.text(self.usb_track):
                channel.queue(message)
        if self.usb_again_at and now >= self.usb_again_at:
            self.usb_again_at = 0.0
            for message in usb_stick.text(self.usb_track):
                channel.queue(message)

    def unplug(self, now):
        device = self.device
        if device is None:
            print("  nothing plugged in")
            return
        if self.voice:
            self.voice_end(now)
        self.device, self.unplugged, self.unplug_at = None, device, now
        self.usb_info_at = self.usb_text_at = self.usb_again_at = 0.0
        self.ipod_text_times = []
        self.after(now, [(at, 0x2E5, data) for at, data in fr.UNPLUG_2E5[device]])
        for code in (0x46, 0x3F, 0x42, 0x45, 0x43, 0x44):  # empty text
            for tx in (0x4C2, 0x4C7):
                self.channels[tx].queue(bytes([code, 0x14 if device == "ipod" else 0x13, 1, 1, 0]))
        # Abort a list that may still be open.
        if device == "ipod":
            self.channels[0x4C2].queue(b"\x51\x14\x26")
        else:
            self.channels[0x4C7].queue(b"\x3d\x13\x26")
        if self.source == device:  # the audio goes back to the radio
            code, (m0, m1) = fr.BT_MODULE_CODE[device], fr.UNPLUG_MUTE[device]
            src = f"{self.codes[device]:02X}"
            self.after(
                now + 0.02, fr.UNPLUG_RELEASE, code=code, digit=code[1], m0=m0, m1=m1, src=src
            )
            self.source, self.cd.on_cd = "radio", False
        print(f"  unplugged: {device}")

    # --- phone --------------------------------------------------------------------------------

    def link_tick(self, now):
        """Connect the phone 3 s after the ignition: 2D0 steps up and the function lists go out."""
        ready = self.ignition_at is not None and now - self.ignition_at >= 3
        want = self.phone and self.power and ready
        if want and self.linked_at is None:
            self.linked_at, self.link_step, self.link_due = now, 0, list(fr.LINK_MESSAGES)
            print("  phone: connected")
        elif not want and self.linked_at is not None:
            self.linked_at, self.link_due = None, []
            for tx in (0x4B0, 0x4B1):
                self.channels[tx].out.clear()
                self.channels[tx].queue(fr.LINK_GONE)
            print("  phone: disconnected")
        if self.linked_at is None:
            return
        while self.link_due and now - self.linked_at >= self.link_due[0][0]:
            message = self.link_due.pop(0)[1]
            if message is None:
                message = b"\x4a\x01\x01\x01\x01" + text(samples.PHONE_NAME)
            for tx in (0x4B0, 0x4B1):
                self.channels[tx].queue(message)
        step = sum(now - self.linked_at >= at for at, _ in fr.LINK_2D0)
        if step != self.link_step:
            self.link_step = step
            if self.call == "idle":
                self.send(0x2D0, self.frame_2d0(now))

    def set_call(self, state, now):
        self.call, self.call_since = state, now
        audio = state in ("dialling", "ringing", "connected")
        if audio != self.call_audio:
            self.call_audio = audio
            self.after(now, fr.CALL_START if audio else fr.CALL_END)
        self.send(0x2D0, self.frame_2d0(now))
        print(f"  call: {state}" + (f" ({self.party[0] or self.party[1]})" if self.party else ""))

    @staticmethod
    def lookup(who):
        """(name, number) for a name, a part of a name or a number."""
        for name, number, _ in samples.CONTACTS:
            if who == number or who.lower() in (name.lower(), *name.lower().split()):
                return name, number
        return ("", who) if who.replace("+", "").isdigit() else None

    def send_party(self, direction):
        name, number = self.party
        self.channels[0x4C6].queue(bytes([0x50, 1, 1, 1, direction]) + text(number) + text(name))

    def ring(self, who, now):
        if self.linked_at is None:
            print("  no phone connected ('phone on')")
            return
        if self.call != "idle":
            print("  there is already a call")
            return
        self.party = self.lookup(who) or (who, "5550199")
        self.channels[0x4C6].queue(b"\x47\x01\x01" + text(samples.NETWORK))
        self.set_call("ringing", now)
        self.send_party(0x00)

    def dial(self, number, now):
        self.last_number = number
        self.party = self.lookup(number) or ("", number)
        self.channels[0x4C6].queue(b"\x4f\x30")
        self.set_call("dialling", now)
        self.send_party(0x02)

    def answer(self, now):
        if self.call == "ringing":
            self.set_call("connected", now)

    def hang_up(self, now):
        if self.call in ("ringing", "dialling", "connected"):
            self.set_call("ended", now)

    def call_tick(self, now):
        since = now - self.call_since
        if self.call == "dialling":
            if since > 4:  # the other side picks up
                self.set_call("connected", now)
                self.channels[0x4C6].queue(b"\x4f\x01")
            elif int(since) != int(since - 0.02):  # once a second
                self.channels[0x4C6].queue(b"\x4f\x30")
        elif self.call == "ended" and since > 0.15:
            self.party = None
            self.set_call("idle", now)

    def phone_request(self, request, now):
        """A request on 4CE: phone book, call lists, dial and redial."""
        channel = self.channels[0x4C6]
        if request[0] == 0x58 and len(request) >= 7:
            index, count, way = request[3], request[5], request[6]
            contacts, n = samples.CONTACTS, len(samples.CONTACTS)
            if way == 0x05:  # after index
                rows = [(index + k) % n + 1 for k in range(count)]
            elif way == 0x08:  # before index
                rows = sorted((index - 2 - k) % n + 1 for k in range(count))
            elif way == 0x06:  # OK on a number too long for the cluster: right reply unknown
                rows = [min(max(index, 1), n)]
            else:
                rows = list(range(1, min(count, n) + 1))
            body = bytes([0x48, 1, 1, len(rows)])
            for i in rows:
                name, number, symbol = contacts[i - 1]
                body += bytes([0x10, 0, i, symbol]) + text(name) + text(number)
            channel.queue(b"\x48\x30")
            channel.queue(body)
        elif request[0] == 0x0E and len(request) == 2:
            which, entry = request[1] & 3, request[1] >> 2
            entries = samples.CALL_LISTS.get(which) or [0]
            name, number, _ = samples.CONTACTS[entries[entry % len(entries)]]
            channel.queue(b"\x5a\x30")
            head = bytes([0x5A, 1, 1, (8 * entry + which - 1) & 255, 1])
            channel.queue(head + text(number) + text(name))
        elif request[0] == 0x0D and len(request) > 1:
            if request[1] == 0x03:
                self.dial(self.last_number, now)
            elif len(request) > 2:
                self.dial(request[2:].split(b"\0")[0].decode("ascii", "replace"), now)
        else:
            print(f"  not handled: 4CE {request.hex(' ').upper()}")

    def on_287(self, data, now):
        """Buttons: b0 on the steering column and OK, b2 in the incoming-call pop-up."""
        if len(data) < 3:
            return
        old0, old2 = self.buttons
        new0 = data[0] & ~old0
        new2 = data[2] & ~(data[2] if old2 is None else old2)
        self.buttons = (data[0], data[2])
        if new2 & 0x40:  # Accept
            self.answer(now)
        if new2 & 0x80:  # Reject
            self.hang_up(now)
        if new0 & 0x10:  # voice
            self.voice_button(now)
        if new0 & 0x20:
            self.answer(now)
        if new0 & 0x40:
            self.hang_up(now)
        if new0 & 0x04:  # OK in the call screen
            if self.call == "ringing":
                self.answer(now)
            else:
                self.hang_up(now)

    # --- voice control ------------------------------------------------------------------------

    def voice_button(self, now):
        if self.voice:
            self.voice_end(now)
        else:
            self.voice_start(now)

    def voice_start(self, now):
        if self.voice:
            return
        if self.call != "idle":
            print("  voice: not during a call")
            return
        self.voice, self.voice_since, self.voice_flip = "on", now, False
        self.after(now, fr.VOICE_START, old=f"{self.codes[self.source]:02X}")
        self.voice_due = [
            (now + 0.29, "2d9-01"),
            (now + 0.38, "2d9-04"),
            (now + 0.42, "2d1"),
            (now + fr.VOICE_TIMEOUT, "end"),
        ]
        print("  voice: Please speak")

    def voice_end(self, now, why=fr.VOICE_ENDED):
        if not self.voice:
            return
        self.voice, self.voice_due = None, [(now + 0.16, "2d9-01"), (now + 0.24, "2d9-04")]
        self.send(0x2D1, self.frame_2d1(now))
        self.after(now, fr.VOICE_END, old=f"{self.codes[self.source]:02X}", why=why)
        print("  voice: ended")

    def voice_refuse(self, now):
        """'Not allowed': 2D1 b3 = 11, and the session ends 1.2 s later."""
        if not self.voice:
            self.voice_start(now)
            if self.voice:
                self.voice_due.append((now + 1.5, "refuse"))
            return
        self.voice = "refused"
        self.send(0x2D1, self.frame_2d1(now))
        self.voice_due = [d for d in self.voice_due if d[1] != "end"] + [(now + 1.23, "refused")]
        print("  voice: Not allowed")

    def voice_dial(self, digits, now):
        """The number box under 'Please speak'."""
        if not self.voice:
            self.voice_start(now)
        if self.voice:
            self.voice_due.append((now + 0.6, f"dial {digits}"))

    def voice_tick(self, now):
        due = sorted(d for d in self.voice_due if d[0] <= now)
        self.voice_due = [d for d in self.voice_due if d[0] > now]
        for _, what in due:
            if what.startswith("2d9"):
                self.send(0x2D9, hexa(what[-2:]) + self.frame_2d9(now)[1:])
            elif what == "2d1":
                self.send(0x2D1, self.frame_2d1(now))
            elif what == "refuse":
                self.voice_refuse(now)
            elif what == "refused":
                self.voice_end(now, fr.VOICE_REFUSED)
            elif what == "end":
                self.voice_end(now)
            else:
                digits = what.partition(" ")[2]
                self.channels[0x4C6].queue(bytes([0x50, 1, 1, 1, 2]) + text(digits) + b"\0")

    # --- navigation ---------------------------------------------------------------------------

    def arrow_message(self):
        """22 <unit> <distance, low byte first> <bar> <items> {<direction> <type>}."""
        a = self.arrow
        distance = max(0, min(0xFFFF, a["distance"]))
        return (
            bytes([0x22, a["unit"]])
            + distance.to_bytes(2, "little")
            + bytes([a["bar"], len(a["items"]) // 2])
            + a["items"]
        )

    def set_arrow(self, items, distance, bar=128, unit=0):
        """distance in km or miles; unit 0 = 10 m, 1 = 100 m, 2 = 1/100 mile, 3 = 1/10 mile."""
        steps = round(distance * (10 if unit % 2 else 100))
        self.arrow = dict(items=items, distance=steps, bar=max(0, min(255, bar)), unit=unit & 3)

    def send_nav_list(self, data):
        """One page of a destination list."""
        which, width, rows, pos, way = data[4] >> 5, data[4] & 0x1F, data[5], data[6], data[7]
        names = samples.NAV_LISTS.get(which)
        if names is None:
            print(f"  not handled: 1F1 {data.hex(' ').upper()}")
            return
        first = pos + 1 if way & 0x80 else max(pos, 1)
        body, count = b"", 0
        for k in range(first, min(first + max(rows, 1), len(names) + 1)):
            row = bytes([k]) + text(names[k - 1][: min(width or 19, 19)])
            if 4 + len(body) + len(row) > 50:  # longer replies are refused
                break
            body, count = body + row, count + 1
        reply = bytes([0x35, len(names), which, count]) + body
        # The cluster repeats a request after 0.23 s. A second copy of the answer would be taken
        # as the answer to its next request.
        if not self.channels[0x4C0].holds(reply):
            self.channels[0x4C0].queue(reply)

    def nav_ok(self, kind, entry, now):
        """OK in the Navigation menu: 0 = cancel guidance, 1 = Home, 2-4 = entry of that list."""
        if kind == 0:
            self.arrow = self.drive = None
            print("  nav: guidance off")
            return
        names = samples.NAV_LISTS.get(kind, [])
        if kind == 1:
            target, route = "Home", samples.NAV_HOME
        elif 1 <= entry <= len(names):
            target, route = names[entry - 1], samples.NAV_ROUTE
        else:
            print(f"  nav: not handled, kind {kind} entry {entry}")
            return
        print(f"  nav: guidance to {target}")
        self.drive = dict(route=route, leg=-1, left=0.0, at=now)
        self.nav_sent = 0.0  # announce the new state at once
        self.drive_tick(now)

    def drive_tick(self, now):
        """Move the pretend drive on, at 72 km/h."""
        d = self.drive
        d["left"] -= 0.02 * (now - d["at"])
        d["at"] = now
        if d["left"] <= 0:
            d["leg"] += 1
            if d["leg"] >= len(d["route"]):
                self.drive = self.arrow = None
                print("  nav: arrived")
                return
            d["left"] = d["route"][d["leg"]][2]
            print(f"  nav: {d['route'][d['leg']][1]} in {d['left']:g} km")
        code, _, length = d["route"][d["leg"]]
        self.set_arrow(hexa(code), d["left"], round(255 * d["left"] / length))

    def nav_tick(self, now):
        if self.drive and now - self.drive["at"] >= 0.5:
            self.drive_tick(now)
        if self.nav_radio and now - self.nav_sent >= 1.0:
            self.nav_sent = now
            if self.power:
                for can_id, data in fr.NAV_RADIO.items():
                    guiding = can_id == 0x2E4 and self.arrow
                    self.send(can_id, hexa(fr.NAV_GUIDING if guiding else data))
            else:
                self.send(0x2E4, hexa(fr.NAV_OFF))
        channel = self.channels[0x4C0]
        if self.arrow and now - self.arrow_sent >= 0.3 and not channel.busy:
            self.arrow_sent = now
            message = self.arrow_message()
            if len(message) > 8:  # with side roads
                channel.queue(message)
            else:  # both frames without waiting for flow control
                self.send(0x4C0, bytes([0x10, len(message)]) + message[:6])
                self.later.append((now + 0.02, 0x4C0, b"\x21" + message[6:] + bytes(5)))

    # --- the main loop's two entry points -----------------------------------------------------

    def on_frame(self, can_id, data, now):
        """A frame from the cluster."""
        if can_id in self.rx:
            tx = self.rx[can_id]
            request = self.channels[tx].feed(data, now, self.send)
            if request and tx == 0x4C6:
                self.phone_request(request, now)
            elif request and tx == 0x4C0:
                refused = request if request[0] == 0x0B else None
                if refused and refused != self.nav_refused:
                    print(f"  nav: refused by the cluster ({refused.hex(' ').upper()})")
                self.nav_refused = refused
        elif can_id == 0x285 and data:  # b0: 00 = ignition off, 20 or 60 = on
            if data[0] < 0x20:
                self.ignition_at = None
            elif self.ignition_at is None:
                self.ignition_at = now
        elif can_id in (0x1F9, 0x1F6) and len(data) == 8:
            self.on_usb_list(data, now, 0x4C7 if can_id == 0x1F9 else 0x4C2)
        elif can_id in (0x1F0, 0x1F1, 0x1F2, 0x1F3, 0x1F8, 0x1FB, 0x1FC, 0x287):
            getattr(self, f"on_{can_id:03x}")(data, now)

    def tick(self, now):
        """Send everything that is due. Call this every few milliseconds."""
        for can_id, (period, _) in fr.BACKGROUND.items():
            if now >= self.due[can_id]:
                self.due[can_id] = max(self.due[can_id] + period, now)
                data = self.frame(can_id, now)
                if data is not None:
                    self.send(can_id, data)
        self.link_tick(now)
        self.voice_tick(now)
        self.cd_tick(now)
        self.nav_tick(now)
        self.volume_tick(now)
        self.usb_tick(now)
        self.call_tick(now)
        if self.radio_pending and now >= self.radio_pending:
            self.radio_pending = 0.0
            self.switch("radio", now)
            self.tuner_changed(now)
        while self.ipod_text_times and now >= self.ipod_text_times[0][0]:
            self.send_ipod_text(clear=self.ipod_text_times.pop(0)[1])
        if self.power and now >= self.name_due:
            self.name_due = now + 3
            self.send(0x1E9, self.tuner()[0x1E9])
        due = sorted(f for f in self.later if f[0] <= now)
        self.later = [f for f in self.later if f[0] > now]
        for _, can_id, data in due:
            self.send(can_id, data)
        for channel in self.channels.values():
            channel.poll(now, self.send)

    # --- typed commands -----------------------------------------------------------------------

    def command(self, line, now):
        words = line.split()
        if not words:
            return
        try:
            if not self.run(words[0].lower(), words[1:], now):
                print(HELP)
        except (ValueError, IndexError) as error:
            print(f"  can't do that: {error}")

    def run(self, word, args, now):
        """One command. False = unknown."""
        first = args[0].lower() if args else ""
        if word == "quit":
            self.running = False
        elif word == "phone" and first in ("on", "off"):
            self.phone = first == "on"
        elif word == "ring" and args:
            self.ring(" ".join(args), now)
        elif word == "answer":
            self.answer(now)
        elif word == "hangup":
            self.hang_up(now)
        elif word == "radio" and first in ("on", "off"):
            self.radio_power(first == "on", now)
        elif word == "player" and first in ("on", "off"):
            self.player, self.player_since = first == "on", now
        elif word in ("usb", "ipod"):
            self.plug(word, now)
        elif word == "unplug":
            self.unplug(now)
        elif word in ("radio", "cd", "bt", "line", "none") and not args:
            self.choose(word, now)
        elif word == "cd":
            return self.run_cd(first, [int(a) for a in args[1:]], now)
        elif word == "vol" and args:
            self.set_volume(first if len(args) > 1 else "main", int(args[-1]))
        elif word == "voice":
            if first == "no":
                self.voice_refuse(now)
            elif first == "dial" and len(args) > 1:
                self.voice_dial(args[1], now)
            else:
                self.voice_button(now)
        elif word == "nav" and args:
            self.run_nav(first, args, now)
        elif word in ("frame", "send") and args:
            can_id, data = int(args[0], 16), hexa("".join(args[1:]))
            if can_id in fr.CLUSTER_IDS or not 0 <= can_id <= 0x7FF or len(data) > 8:
                raise ValueError("that ID is the cluster's own, or the frame is not valid")
            if word == "frame":
                self.override.pop(can_id, None)
                if data:
                    self.override[can_id] = data
            if data:
                self.send(can_id, data)
        else:
            return False
        return True

    def choose(self, source, now):
        if not self.power:
            raise ValueError("the radio is off ('radio on')")
        if source == "cd" and not self.cd.discs:
            raise ValueError("no discs ('cd load 1')")
        if source == "none" and not self.cd.single:
            raise ValueError("this only works with a single-CD radio ('cd single')")
        self.switch(source, now)
        self.tuner_changed(now)

    def run_cd(self, what, numbers, now):
        if what == "load":
            self.cd.load(numbers[0], now)
        elif what == "eject":
            self.cd.eject(now)
        elif what == "take":
            self.cd.take(now)
        elif what in ("single", "six"):
            self.cd_model(what == "single")
        elif what in ("mp3", "audio"):
            self.cd.mp3 = what == "mp3"
            self.send(0x2DA, self.cd.frame_2da())
        elif what == "play":
            self.cd.play(numbers[0], numbers[1] if len(numbers) > 1 else 1, now)
        else:
            return False
        return True

    def run_nav(self, first, args, now):
        if first == "home":
            self.nav_ok(1, 0, now)
        elif first == "stop":
            self.nav_ok(0, 0, now)
        elif first == "raw":
            message = hexa("".join(args[1:]))
            if not message:
                raise ValueError("nav raw needs a message")
            self.channels[0x4C0].queue(message)
        else:
            items = hexa(first)
            if len(items) < 2 or len(items) % 2:
                raise ValueError("an arrow is <direction><type>, such as C003")
            self.drive = None
            self.set_arrow(
                items,
                float(args[1]) if len(args) > 1 else 0.5,
                int(args[2]) if len(args) > 2 else 128,
                int(args[3]) if len(args) > 3 else 0,
            )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("serial", help="serial number of the adapter on MM-CAN")
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--nav", action="store_true", help="navigation radio, with its menu")
    kind.add_argument("--sony", action="store_true", help="Sony without navigation arrows")
    parser.add_argument("--phone", action="store_true", help="start with the phone connected")
    parser.add_argument("--full", action="store_true", help="phone, 3 discs, iPod, audio player")
    parser.add_argument("--log", help="save everything the cluster sends (candump format)")
    args = parser.parse_args()

    commands = queue.Queue()
    log = open(args.log, "w", encoding="ascii") if args.log else None
    raise_priority()
    try:
        with Candle(args.serial) as bus:
            heard = {can_id for can_id, _ in bus.receive(2)}  # listen-only first
            if heard & fr.CAR_MM_ONLY:
                raise RuntimeError("this looks like a car's MM-CAN. Nothing sent.")
            bus.start(listen_only=False)
            sim = RadioSim(bus.send, args.nav, args.sony, args.phone, args.full)
            threading.Thread(
                target=lambda: [commands.put(x) for x in sys.stdin], daemon=True
            ).start()
            print("Running. Turn on the ignition now (ignition.py). Type 'help' for commands.")
            try:
                while sim.running:
                    while not commands.empty():
                        sim.command(commands.get(), time.monotonic())
                    sim.tick(time.monotonic())
                    for can_id, data in bus.receive(0.005):
                        if log:
                            log.write(f"({time.time():.6f}) mm {can_id:03X}#{data.hex().upper()}\n")
                        sim.on_frame(can_id, data, time.monotonic())
            except KeyboardInterrupt:
                pass
            print(f"Stopped. CAN error reports: {bus.errors}")
    finally:
        if log:
            log.close()


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"Error: {error}")
