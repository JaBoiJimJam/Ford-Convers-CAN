"""The factory radio's CD player as the Convers+ sees it on MM-CAN: 6-CD changer or single CD.

  2DC b0 high digit   drive state, see STATE (low digit = radio preset)
  2DA                 discs, see frame_2da
  2DB                 <disc length + 100> <elapsed + 100> <track> <tracks>, 2 bytes each
  1F0 (cluster)       <disc << 4> 00 00 07 00 00 <track> 00 = play (0 = this disc, first track)
  1F3 (cluster)       28 00 <rows << 3 | 1> 00 <first << 6 | 4, 2 bytes> 03 00 = list wanted
  4C1 list            37 00 <tracks << 5 | rows, 2 bytes>, then per row
                      <row, 2 bytes> name\\0 01 00 00 00 <track>
  4C1 text            0C title, 27 title, 28 artist, 08, 0B artist and album, 29 = end

The discs below are made up.
"""

from letters import encode

DISCS = {
    1: dict(
        artist="The Bench Band",
        album="Test Pressing",
        time=2998,
        titles=[
            "Opening Night",
            "Second Gear",
            "Long Road Home",
            "Static Lights",
            "Morning Drive",
            "Coastline",
            "Night Signal",
            "Lantern",
            "Echo Valley",
            "Last Exit",
            "Closing Time of the Last Bar",
        ],
    ),
    2: dict(artist="", album="", time=3131, titles=[""] * 12),  # no CD-Text
    3: dict(
        artist="Sample Artist",
        album="Demo Disc",
        time=4094,
        titles=[f"Demo Track {k:02d}" for k in range(1, 19)],
    ),
    4: dict(
        artist="Road Trip Mix",
        album="Volume Four",
        time=2650,  # not loaded at start
        titles=[
            "Highway One",
            "Service Stop",
            "Overtake",
            "Rest Area",
            "Detour",
            "Toll Gate",
            "Last Mile",
            "Home Again",
        ],
    ),
}
TEXT_MAX = 19  # characters of a title or artist; also the longest name in the track list
STATE = {
    "load": 0x00,
    "insert": 0x80,
    "going_in": 0x40,
    "reading": 0x20,
    "playing": 0x60,
    "ejecting": 0xC0,
    "remove": 0xE0,
    "empty": 0x00,
}
# Seconds each step lasts here. The car is slower.
STEPS = {
    "load": 1.5,
    "insert": 3.0,
    "going_in": 2.5,
    "reading": 2.0,
    "ejecting": 2.5,
    "remove": 4.0,
}


def z(text):
    return encode(text) + b"\0"


def column(text, width, longest):
    """A text filled up with spaces to a fixed width."""
    return encode(text).ljust(width)[:longest] + b"\0"


class Changer:
    def __init__(self, discs=(1, 2, 3)):
        self.discs = {n: DISCS[n] for n in discs}
        self.disc, self.track, self.elapsed = min(self.discs, default=1), 1, 0.0
        self.state = "playing" if self.discs else "empty"
        self.until, self.next_state = 0.0, None
        self.loading = None  # slot being loaded
        self.pending_track = 1  # track to start once a disc has been read
        self.on_cd = False  # set by RadioSim: CD is the source
        self.single = False  # single-CD radio instead of the 6-CD changer
        self.mp3 = False  # the disc is an MP3 disc
        self.events = []  # for RadioSim: ("clear", None), ("text", new disc), ("source", name)

    # --- frames ---
    def frame_2dc(self, preset_byte):
        return bytes([STATE[self.state] | (preset_byte & 0x0F)]) + bytes(7)

    def frame_2da(self):
        """2DA, with the disc type in byte 0 bits 7:6: 01 audio CD, 10 MP3, 11 still reading."""
        f = self.audio_2da()
        ready = self.discs and self.state == "playing"
        return bytes([f[0] & 0x3F | 0x80]) + f[1:] if self.mp3 and ready else f

    def audio_2da(self):
        if self.single:
            if not self.discs or self.state in ("insert", "remove", "empty"):
                return bytes.fromhex("002A002700")
            if self.state != "playing":
                return bytes.fromhex("C02A002100")
            # 40 = playing. 60 for "disc in, other source" is a guess from the changer.
            return bytes.fromhex("402A002200" if self.on_cd else "602A002200")
        inserting = self.state in ("insert", "going_in", "reading") and self.loading
        b1 = 0x20 if not self.discs else (0x40 if self.on_cd else 0x60)
        bitmap = 0x02
        for n in self.discs:
            bitmap |= 1 << (n + 1)
        return bytes(
            [
                0x3F if inserting or not self.discs else 0x7F,
                b1,
                bitmap,
                0x04,
                (self.disc << 5) & 0xE0 if self.discs else 0,
            ]
        )

    def frame_2db(self):
        if not self.discs or self.disc not in self.discs:
            return bytes.fromhex("FFFFFFFF00000000")
        d = self.discs[self.disc]
        ready = self.state == "playing"
        tracks = len(d["titles"]) if ready else 0
        return (
            (d["time"] + 100).to_bytes(2, "big")
            + (int(self.elapsed) + 100).to_bytes(2, "big")
            + self.track.to_bytes(2, "big")
            + tracks.to_bytes(2, "big")
        )

    def b1_2d8(self):
        return 0x22 if self.discs else 0x24

    # --- 4C1 messages ---
    def clear(self):
        return [bytes([c, 0]) for c in (0x0C, 0x27, 0x28, 0x08, 0x0B)]

    def text(self, new_disc=False):
        """After a new disc the car sends 29 first (the cluster then asks for the list again),
        after a track change at the end."""
        d = self.discs[self.disc]
        title = d["titles"][self.track - 1]
        if not title:  # no CD-Text: the cluster shows "Track n"
            return self.clear() + [b"\x29\x00"]
        fields = [
            b"\x0c" + z(title[:TEXT_MAX]),
            b"\x27" + z(title[:TEXT_MAX]),
            b"\x28" + column(d["artist"], 12, TEXT_MAX),
            b"\x08\x00",
            b"\x0b" + (encode(d["artist"]).ljust(13) + encode(d["album"]))[:14] + b"\0",
        ]
        return self.clear() + ([b"\x29\x00"] + fields if new_disc else fields + [b"\x29\x00"])

    def track_list(self, req):
        """1F3 28 00 <count<<3|1> 00 <first<<6|4> 03 00 -> one 37 reply, or None."""
        if len(req) < 6 or req[0] != 0x28 or self.disc not in self.discs:
            return None
        count, first = req[2] >> 3, int.from_bytes(req[4:6], "big") >> 6
        titles = self.discs[self.disc]["titles"]
        rows = range(first, min(first + count, len(titles)))
        # b0 >> 1 = the longest name the cluster takes, 20 with the closing 00. A row with a longer
        # name can't be played.
        width = max((req[0] >> 1 & 0x1F) - 1, 1)
        body = b"\x37\x00" + (len(titles) << 5 | len(rows)).to_bytes(2, "big")
        for r in rows:
            body += r.to_bytes(2, "big") + z(titles[r][:width]) + bytes([1, 0, 0, 0, r + 1])
        return body

    # --- actions ---
    def go(self, state, now, then=None):
        self.state, self.next_state = state, then
        self.until = now + STEPS.get(state, 0) if then else 0.0
        self.events.append(("clear", None))

    def load(self, slot, now):
        if slot in self.discs or slot not in DISCS:
            print(f"  cd: slot {slot} is full or unknown")
            return
        self.loading, self.disc = slot, slot
        self.go("load", now, "insert")

    def eject(self, now):
        if self.disc in self.discs and self.state == "playing":
            self.go("ejecting", now, "remove")

    def take(self, now):
        if self.state == "remove":
            self.until = now

    def play(self, disc, track, now):
        if disc not in self.discs or not 1 <= track <= len(self.discs[disc]["titles"]):
            return
        if disc != self.disc or self.state != "playing":  # another disc: read it first
            self.disc, self.pending_track = disc, track
            self.go("reading", now, "playing")
            return
        self.track, self.elapsed = track, 0.0
        self.go("playing", now)
        self.events.append(("text", False))

    def tick(self, now, dt):
        if self.state == "playing" and self.on_cd and self.disc in self.discs:
            self.elapsed += dt
        if not self.next_state or now < self.until:
            return
        nxt = self.next_state
        if self.state == "insert":  # the disc goes in (here always in time)
            self.discs[self.loading] = DISCS[self.loading]
        if self.state == "remove":  # the disc is taken out
            self.discs.pop(self.disc, None)
            if not self.discs:
                self.go("empty", now)
                self.events.append(("source", "radio"))
                return
            self.disc, nxt = min(self.discs), "reading"
        if nxt == "insert":
            self.go("insert", now, "going_in")
        elif nxt == "going_in":
            self.go("going_in", now, "reading")
        elif nxt == "reading":
            self.go("reading", now, "playing")
            # The Sony makes CD the source here, before it plays.
            self.events.append(("source", "cd"))
        elif nxt == "remove":
            self.go("remove", now, "gone")
        elif nxt == "playing":
            self.loading = None
            self.track, self.elapsed, self.pending_track = self.pending_track, 0.0, 1
            self.go("playing", now)
            self.events.append(("source", "cd"))
            self.events.append(("text", True))
