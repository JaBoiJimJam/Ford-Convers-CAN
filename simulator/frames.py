"""The CAN frames of the factory Sony radio and the Bluetooth module, as the Convers+ expects them.

See docs/protocol.md for what they mean. "Radio" below is the head unit, "BT module" the factory
Bluetooth and USB module.
"""

# --- who sends what -------------------------------------------------------------------------

# Sent by the cluster itself on MM-CAN. Never send these.
CLUSTER_IDS = {
    0x024, 0x080, 0x1EF, 0x1F0, 0x1F1, 0x1F2, 0x1F3, 0x1F6, 0x1F8, 0x1F9, 0x1FB, 0x1FC, 0x1FE,
    0x201, 0x285, 0x287, 0x289, 0x295, 0x2A5, 0x400, 0x405, 0x420, 0x433, 0x4B8, 0x4B9, 0x4C8,
    0x4C9, 0x4CA, 0x4CB, 0x4CC, 0x4CD, 0x4CE, 0x4CF, 0x4D7, 0x4D9, 0x4F3, 0x511,
}  # fmt: skip
# Sent only by the radio, the BT module and other car modules. Hearing one means: not a bench.
CAR_MM_ONLY = {0x2D0, 0x2D1, 0x2D2, 0x2D5, 0x2D8, 0x2E0, 0x2EC, 0x4D4, 0x4DB, 0x50C, 0x50F}

# --- the periodic frames: ID -> (seconds, data). RadioSim.frame() fills in the live parts. ---

BACKGROUND = {
    0x131: (0.1, "0002000000000000"),
    0x50C: (0.3, "0F1200"),
    0x50F: (0.3, "1112003100040142"),
    0x1E6: (1.0, "800CE80700"),
    0x2D0: (1.0, "000018C800000000"),
    0x2D1: (1.0, "0000000502201000"),
    0x2D2: (1.0, "0141FFFF20000FFF"),
    0x2D5: (1.0, "0001FFFF07FF48"),
    0x2D8: (1.0, "880417"),
    0x2D9: (1.0, "0477770238383838"),
    0x2DA: (1.0, "002A002700"),
    0x2DB: (1.0, "FFFFFFFF00000000"),
    0x2DC: (1.0, "0000000000000000"),
    0x2DE: (1.0, "0000000000000000"),
    0x2E0: (1.0, "FFFF000200000000"),
    0x2E3: (1.0, "02"),
    0x2E5: (1.0, "2424000001000000"),
    0x2E7: (1.0, "FFFFFFFF00000000"),
    0x2E8: (1.0, "0000000000000000"),
    0x2E9: (1.0, "000000007C000000"),
    0x2EA: (1.0, "00000000FFF40404"),
    0x2EB: (1.0, "0000000003FFFFFF"),
    0x2EC: (1.0, "FFFF000000000000"),
    0x2EE: (1.0, "FFFE3FF800000000"),
    0x2FA: (1.0, "010EF0FF00000000"),
    0x4D0: (1.0, "22944C20"),
    0x4D4: (1.0, "1200000100000000"),
    0x4DB: (1.0, "1805000000000000"),
    0x4DC: (1.0, "7807000000000000"),
}
# What a navigation radio adds, every second.
NAV_RADIO = {
    0x2E4: "C022A5",
    0x2E6: "00000000",
    0x2ED: "0000000000000000",
    0x2FB: "000FFFFF00000000",
    0x480: "0758D301BF0DA3",
    0x481: "110513051F0000",
    0x482: "0000002A02",
    0x4D2: "1100000000000000",
}
NAV_GUIDING = "4022A5"  # 2E4 while guiding: enables "Cancel guidan."
NAV_OFF = "000000"  # 2E4 with the radio off: greys out Navigation
# Radio switched off with the ignition on: these go blank, the others carry on.
RADIO_OFF = {
    0x2D0: "0000290700000000",
    0x2D5: "0001FFFF07FF48",
    0x2D8: "00040F",
    0x2D9: "00FFFF0000000000",
    0x2DC: "0000000000000000",
    0x2DE: "0000000000000000",
    0x2E3: "01",
    0x2EA: "00000000FFF40400",
    0x50C: "0F1200",
    0x50F: "1112003100040142",
}
RADIO_OFF_SILENT = {0x1E6}  # not sent at all while off

# --- radio type and bands -------------------------------------------------------------------

BAND_CODE = {1: 1, 2: 2, 3: 6, 4: 3, 5: 4, 6: 5}  # preset list -> band code in 2D5 and 2DE
BAND_NAME = {1: "FM", 2: "FM2", 3: "FM3", 4: "FM-AST", 5: "AM/MW", 6: "AM-AST/LW"}
FM_LISTS = (1, 2, 3, 4)
# The cluster asks for the two AM lists by each other's number. The reply has the right one.
LIST_ASKED = {5: 6, 6: 5}

# --- sources --------------------------------------------------------------------------------

SOURCE_1E6 = {
    "radio": 0x07,
    "ipod": 0xFB,
    "bt": 0xDB,
    "cd": 0x18,
    "usb": 0xEB,
    "line": 0x9B,
    "none": 0x38,
}
SOURCE_2D0 = {"radio": 0x24, "cd": 0x24, "none": 0x24, "line": 0x26}  # b0, the others 34
SOURCE_2D0_HIGH = {"bt": 0x80, "usb": 0xA0, "line": 0xE0}  # b3 high digit, the others C
SOURCE_50C = {
    "radio": "0F1200",
    "ipod": "0F0288",
    "bt": "0F0208",
    "cd": "0F1200",
    "usb": "0F0208",
    "line": "0F0208",
    "none": "0F1200",
}
# 1F2 from the cluster's source menu, first two bytes. USB is inferred from the others.
SOURCE_REQUEST = {
    b"\x20\x07": "radio",
    b"\x21\x08": "cd",  # single-CD radio
    b"\x23\x08": "cd",  # 6-CD changer
    b"\x29\x0b": "line",
    b"\x2d\x0b": "bt",
    b"\x2e\x0b": "usb",
    b"\x2f\x0b": "ipod",
}
RADIO_CODE = {"radio": "0070", "cd": "0180", "none": "0380"}  # 1E6 24 <code> CE
CD_CODES = {True: (0x18, "0180"), False: (0x38, "0380")}  # single CD / changer
BT_MODULE_CODE = {"ipod": "0F", "bt": "0D", "usb": "0E", "line": "09"}

# Handing over the audio when the source changes: (seconds, ID, data).
HANDOVER = {
    "ipod": [
        (0.00, 0x1D2, "0C00"),
        (0.04, 0x1D2, "0000"),
        (0.06, 0x1E6, "240FB0CE00"),
        (0.08, 0x1E7, "00000060"),
        (0.42, 0x1D2, "0860"),
        (0.42, 0x1E7, "00000000"),
        (0.45, 0x1D2, "0000"),
    ],
    "bt": [
        (0.00, 0x1D2, "0060"),
        (0.03, 0x1D2, "0000"),
        (0.06, 0x1E6, "240DB0CE00"),
        (0.08, 0x1E7, "00000040"),
        (0.18, 0x1D2, "0C40"),
        (0.18, 0x1E7, "00000000"),
        (0.20, 0x1D2, "0000"),
    ],
    "usb": [
        (0.00, 0x1D5, "2EB0000000000000"),
        (0.00, 0x1D2, "6000"),
        (0.02, 0x1E6, "240EB0CE00"),
        (0.02, 0x1D5, "0EB0000000000000"),
        (0.02, 0x1D2, "0000"),
        (0.04, 0x1E7, "00000050"),
        (0.07, 0x1D2, "4000"),
        (0.10, 0x1E7, "00000000"),
        (0.10, 0x1D2, "0000"),
    ],
    "line": [
        (0.00, 0x1D5, "29B0000000000000"),
        (0.02, 0x1D5, "09B0000000000000"),
        (0.02, 0x1E6, "2409B0CE00"),
        (0.07, 0x1E6, "800CE49B00"),
        (0.07, 0x1E7, "00000070"),
        (0.15, 0x1E7, "00000000"),
        (0.25, 0x1E6, "800CE89B00"),
    ],
    "radio": [  # {old} = BT_MODULE_CODE of the source that lets go
        (0.00, 0x1D2, "0060"),
        (0.03, 0x1D2, "0000"),
        (0.05, 0x1E6, "28{old}B0CE00"),
        (0.07, 0x1E7, "03000080"),
        (0.12, 0x1E7, "00000000"),
    ],
}

# --- phone ----------------------------------------------------------------------------------

# The function list that lights up the Phone menu. 5B = what the phone supports, 55 = what is
# available now, 55 10 = nothing. What each number means is unknown.
FUNCTIONS = bytes.fromhex("0D 01 02 03 06 07 08 0B 0C 0D 0E 0F 11 13")
LINK_MESSAGES = [  # (seconds after connecting, message); the phone's name goes out at 0.2 s
    (0.0, b"\x5b\x01\x01\x01" + FUNCTIONS),
    (0.0, bytes.fromhex("55 01 01 01 01 13")),
    (0.05, bytes.fromhex("55 01 01 01 04 06 07 08 13")),
    (0.2, None),
    (1.5, b"\x55\x01\x01\x01" + FUNCTIONS),
    (10.0, b"\x55\x01\x01\x01" + FUNCTIONS),
]
LINK_GONE = b"\x55\x10"
LINK_2D0 = [(0.0, "000018"), (0.06, "000158"), (0.2, "000258"), (0.23, None)]  # None = connected

CALL_2D0 = {
    "dialling": "3422584200000000",
    "ringing": "3422584600000000",
    "connected": "3422584300000000",
    "ended": "3422584100000000",
}
# The audio handover around a call. Recorded with Bluetooth audio playing (DB), used for all.
CALL_START = [
    (0.00, 0x1D5, "2610000000000000"),
    (0.02, 0x1E8, "000000400000"),
    (0.04, 0x1D5, "0610000000000000"),
    (0.04, 0x1E6, "240610CE00"),
    (0.04, 0x1E8, "000000000000"),
    (0.06, 0x1E6, "800CE46100"),
    (0.06, 0x1E7, "02000020"),
    (0.09, 0x1E6, "800CE6DB00"),
    (0.17, 0x1D2, "0060"),
    (0.17, 0x1E7, "00000000"),
    (0.23, 0x1D2, "0000"),
]
CALL_END = [
    (0.00, 0x1D5, "4610000000000000"),
    (0.02, 0x1D2, "0060"),
    (0.02, 0x1E8, "000000800000"),
    (0.05, 0x1D5, "0610000000000000"),
    (0.05, 0x1D2, "0000"),
    (0.07, 0x1E6, "280610CE00"),
    (0.07, 0x1E8, "000000000000"),
    (0.10, 0x1E6, "800CE4DB00"),
    (0.10, 0x1E7, "00000040"),
    (0.13, 0x1E6, "800CE26100"),
    (0.20, 0x1D2, "0040"),
    (0.20, 0x1E7, "00000000"),
    (0.22, 0x1D2, "0000"),
    (0.25, 0x1E6, "800CE8DB00"),
]

# --- voice control: source 44. The cluster draws "Please speak" itself ----------------------

VOICE_START = [  # {old} = 1E6 code of the muted source
    (0.00, 0x1D5, "2440000000000000"),
    (0.05, 0x1D5, "0440000000000000"),
    (0.05, 0x1E6, "240440CE00"),
    (0.07, 0x1E6, "800CE44400"),
    (0.09, 0x1E7, "01000010"),
    (0.12, 0x1E6, "800CE6{old}00"),
    (0.19, 0x1E7, "00000000"),
    (0.40, 0x1E6, "800CE84400"),
]
VOICE_END = [
    (0.00, 0x1D5, "4440000000000000"),
    (0.05, 0x1D5, "0440000000000000"),
    (0.05, 0x1E6, "280440CE00"),
    (0.08, 0x1E6, "800CE4{old}00"),
    (0.11, 0x1E6, "800CE24400"),
    (0.11, 0x1E7, "{why}"),
    (0.13, 0x1E7, "00000000"),
    (0.27, 0x1E6, "800CE8{old}00"),
]
VOICE_ENDED, VOICE_REFUSED = "03000080", "00000070"  # {why}
VOICE_2D1 = {None: 0x05, "on": 0x09, "refused": 0x11}  # 2D1 b3
VOICE_TIMEOUT = 25.0  # the car's silent sessions ended after 10-25 s

# --- unplugging the iPod or USB stick -------------------------------------------------------

UNPLUG_2E5 = {
    "none": [(0.00, "2424000001000000")],
    "ipod": [
        (0.00, "242C000101000000"),
        (0.045, "2424000701000000"),
        (0.085, "2424000101000000"),
    ],
    "usb": [
        (0.00, "2C24000111000000"),
        (0.03, "2424007101000000"),
        (0.07, "2424001101000000"),
    ],
}
UNPLUG_MUTE = {"ipod": ("0800", "0C00"), "usb": ("4000", "6000")}
UNPLUG_RELEASE = [  # {code} = BT_MODULE_CODE, {src} = 1E6 code, {m0} {m1} = UNPLUG_MUTE
    (0.00, 0x1D2, "{m0}"),
    (0.045, 0x1D2, "0000"),
    (0.085, 0x1D5, "4{digit}B0000000000000"),
    (0.11, 0x1D2, "{m1}"),
    (0.11, 0x1D5, "0{digit}B0000000000000"),
    (0.135, 0x1E6, "28{code}B0CE00"),
    (0.135, 0x1D2, "0000"),
    (0.165, 0x1E6, "800CE40700"),
    (0.20, 0x1E6, "800CE2{src}00"),
    (0.20, 0x1E7, "03000080"),
    (0.22, 0x1E7, "00000000"),
    (0.34, 0x1E6, "800CE80700"),
]
