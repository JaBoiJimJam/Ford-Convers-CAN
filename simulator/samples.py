"""Made-up content for the simulator: stations, contacts, songs and destinations.

Nothing here is real. The phone numbers are from the 555-01xx range, which is reserved for fiction.
"""

NETWORK = "BENCH NET"
PHONE_NAME = "Bench phone"

# (name, number, symbol): symbol 1 = no type, 2 = home, 3 = work, 4 = mobile, 5 = fax.
# Keep numbers to 11 characters: the cluster doesn't dial longer ones from the phone book.
CONTACTS = [
    ("Brown Alice", "5550101", 4),
    ("Clark Ben", "5550102", 4),
    ("Davis Chloe", "5550103", 2),
    ("Evans Dan", "5550104", 3),
    ("Fox Emma", "5550105", 1),
    ("Green Finn", "5550106", 4),
    ("Hill Grace", "5550107", 2),
    ("Irwin Harry", "5550108", 3),
    ("Jones Isla", "5550109", 5),
    ("King Jack", "5550110", 1),
]
# Call lists by the cluster's list number: 1 received, 2 dialled, 3 missed. Indexes into CONTACTS.
CALL_LISTS = {1: [1, 4, 0], 2: [2, 1, 6, 9], 3: [1, 3, 5]}


def _fm(first, step, names, pi):
    return [(name, round(first + step * k, 1), pi + k) for k, name in enumerate(names)]


# Radio presets by list number: (name, MHz or kHz, RDS PI code), ten in each list.
PRESETS = {
    1: _fm(88.5, 1.9, [f"RADIO {k}" for k in range(1, 11)], 0x1001),  # FM
    2: _fm(89.3, 1.7, [f"CITY {k}" for k in range(1, 11)], 0x1101),  # FM2 (navigation radio)
    3: _fm(90.1, 1.5, [f"COAST {k}" for k in range(1, 11)], 0x1201),  # FM3 (navigation radio)
    4: _fm(91.7, 1.3, [f"AUTO {k}" for k in range(1, 11)], 0x1301),  # FM-AST
    5: [("", 540 + 90 * k, 0xFFFF) for k in range(10)],  # AM, or MW on the navigation radio
    6: [("", 585 + 90 * k, 0xFFFF) for k in range(10)],  # AM-AST, or LW on the navigation radio
}

IPOD_ROOT = ["Playlists", "Artists", "Albums", "Genres", "Songs"]
IPOD_TOTAL = 12  # rows in every made-up list

# Destination lists of the Navigation menu.
NAV_LISTS = {
    2: ["Work", "Hardware store", "Airport", "Beach", "Mechanic"],
    3: ["Airport", "Beach", "Castle", "Dentist", "Harbour", "Museum", "Station", "Zoo"],
    4: ["Museum", "Harbour", "Castle"],
}
# The pretend drive: (direction and type, name, km). Roundabouts for left-hand traffic (0D).
NAV_ROUTE = [
    ("C003", "right turn", 0.8),
    ("4003", "left turn", 0.6),
    ("400D", "roundabout, left exit", 0.5),
    ("C00D", "roundabout, right exit", 0.5),
    ("0003", "straight on", 0.4),
    ("0013", "finish", 0.3),
]
NAV_HOME = [
    ("C003", "right turn", 0.3),
    ("400D", "roundabout, left exit", 0.2),
    ("0013", "finish", 0.2),
]
