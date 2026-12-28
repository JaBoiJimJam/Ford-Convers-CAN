"""A USB stick on the Bluetooth module, as the Convers+ sees it on MM-CAN.

  2E5 b0            USB stick: 24 none, 28/30/2C mounting, 2D ready, 4D playing
                    (b1 = the iPod's byte; 24 = none, so the iPod is greyed out)
  2E8 b2-b3         track number being played (1-based)
  2E7               FFFF + (elapsed seconds + 100)
  1F9 / 1F6         list request (cluster): 26 <rows << 2> 00 00 00 <first> 60 00,
                    then 80 03 FF FF FF FF 00 00. 1F9 is answered on 4C7, 1F6 on 4C2.
  3D 13 reply       3D 13 30 (ack), then 3D 13 01 01 <total (4)> <rows> + per row
                    <row (2)> name\\0 01 00 00 00 <row + 1>
  1F8               play (cluster): 06 03 FF FF 00 00 00 <track>; 00 03 ... = release
  3E 13             device info: 3E 13 01 00 00 00 01 <total (2)> 02 00 00 00 00 00 00
  text              46 title, 42 artist, 3F album, 45 genre, 43 file name, 44 folder
                    (<code> 13 01 01 text\\0), on 4C7 and 4C2
The music below is made up.
"""

from letters import encode

ARTISTS = ["The Bench Band", "Sample Artist", "Road Trip Mix", "Test Signal", "Night Shift"]
ALBUMS = ["Test Pressing", "Demo Disc", "Volume Four", "Calibration", "After Hours"]
GENRES = ["Rock", "Pop", "Electronic", "Jazz", "Hip Hop"]
TITLES = [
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
    "Highway One",
    "Service Stop",
    "Overtake",
    "Rest Area",
    "Detour",
    "Toll Gate",
    "Last Mile",
    "Home Again",
    "Low Battery",
    "Full Tank",
    "Red Line",
    "Cruise Control",
    "Wiper Blades",
    "Indicator",
    "Hazard Lights",
    "Glovebox",
    "Sunroof",
    "Fog Lamp",
    "Handbrake",
    "Closing Time",
]
TRACKS = [
    dict(
        title=t,
        artist=ARTISTS[k % 5],
        album=ALBUMS[k % 5],
        genre=GENRES[k % 5],
        file=f"{ARTISTS[k % 5]} - {t}",
    )
    for k, t in enumerate(TITLES)
]


def z(text):
    return encode(text) + b"\0"


def info():
    return (
        bytes.fromhex("3E130100000001")
        + len(TRACKS).to_bytes(2, "big")
        + bytes.fromhex("02000000000000")
    )


def track_list(req):
    """1F9/1F6 26 <rows<<2> 00 00 00 <first> 60 00 -> (ack, reply), or None."""
    if len(req) < 7 or req[0] != 0x26:
        return None
    count, first = req[1] >> 2, req[5]
    rows = range(first, min(first + count, len(TRACKS)))
    body = b"\x3d\x13\x01\x01" + len(TRACKS).to_bytes(4, "big") + bytes([len(rows)])
    for r in rows:
        body += r.to_bytes(2, "big") + z(TRACKS[r]["file"][:19]) + bytes([1, 0, 0, 0, r + 1])
    return b"\x3d\x13\x30", body


def text(track):
    t = TRACKS[track - 1]
    return [
        bytes([0x46, 0x13, 1, 1]) + z(t["title"]),
        bytes([0x42, 0x13, 1, 1]) + z(t["artist"]),
        bytes([0x3F, 0x13, 1, 1]) + z(t["album"]),
        bytes([0x45, 0x13, 1, 1]) + z(t["genre"]),
        bytes([0x43, 0x13, 1, 1]) + z(t["file"][:19]),
        bytes([0x44, 0x13, 1, 1, 0]),
    ]


def frame_2e5(since_plug, playing):
    """b0 for the stick, b1 = no iPod, then the flags the car showed."""
    if since_plug < 0.2:
        b0 = 0x28
    elif since_plug < 1.2:
        b0 = 0x30
    elif since_plug < 10:
        b0 = 0x2C
    else:
        b0 = 0x2D
    if playing:
        b0 = 0x4D
    flags = bytes.fromhex("201011") if since_plug >= 2.4 else bytes(3)
    return bytes([b0, 0x24]) + flags + bytes(3)
