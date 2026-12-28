"""The Convers+ character set: one byte per character.

It covers the cluster's menu languages: English, German, Italian, French, Spanish, Turkish, Russian,
Dutch, Polish, Swedish and Portuguese.

Based on beeline09's table (drive2.ru, part 4). 20-7E is ASCII except 5E 60 7B 7C 7D 7E, and A0-FF
is Latin-1 except for the letters listed below. Inferred from the order of the letters and not
checked one by one: 07, 15, 18, A1 and C0-CA.
"""

import unicodedata

TABLE = {}


def _put(first, letters):
    for k, c in enumerate(letters):
        if c != " ":
            TABLE[c] = first + k


_put(0x20, "".join(map(chr, range(0x20, 0x7F))))
for _c in "^`{|}~":
    del TABLE[_c]  # other letters sit there; 7E is drawn as a space
_put(0xA1, "".join(map(chr, range(0xA1, 0x100))))
for _b in (
    0xA2,
    0xA3,
    0xA4,
    0xA5,
    0xA6,
    0xA7,
    0xA8,
    0xA9,
    0xAA,
    0xAC,
    0xAD,
    0xAE,
    0xAF,
    0xB1,
    0xB2,
    0xB3,
    0xB4,
    0xB5,
    0xB6,
    0xB8,
    0xB9,
    0xBA,
    0xBC,
    0xBD,
    0xBE,
    0xD7,
    0xF7,
    0xFF,
):
    del TABLE[chr(_b)]  # replaced by the letters below
TABLE[" "] = 0x20
_put(0x01, "ÿĂăĄąĆćČč")
_put(0x0B, "Ďď")
_put(0x0E, "đĘęĚěĞğİıĹĺĽľŁłŃńŇ")
TABLE |= {"ň": 0x5E, "Ŕ": 0x60, "ŕ": 0x7B, "Ř": 0x7C, "ř": 0x7D, "Đ": 0xD0}
_put(0x7F, "ŚśŞşŢţŤťŮůźżБГДЖИКЛПУФЦЧШЩЭЮЯбвгдж")
_put(0xA2, "зийкŠлšмн«птфц°чшщŽъы·žьэ»ŒœŸ¿")
TABLE |= {
    "ю": 0xD7,
    "я": 0xF7,
    "ё": 0xEB,
    "Ё": 0xCB,
    "Ș": 0x81,
    "ș": 0x82,
    "Ț": 0x83,
    "ț": 0x84,
    "Ǧ": 0x13,
    "ǧ": 0x14,
}
# Russian letters without their own code: the Latin twin, the digit 3 for the capital Z, or the
# small letter.
for _r, _l in zip("аеорсухАВЕЗМНОРСТХЙЪЫЬіІїЇєЄґҐ", "aeopcyxABE3MHOPCTXйъыьiIïÏeEгГ", strict=True):
    TABLE[_r] = TABLE[_l]
OTHER = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u2032": "'",
    "`": "'",
    "\u00b4": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "~": "-",
    "\u2026": "...",
    "{": "(",
    "}": ")",
    "|": "/",
    "\u20ac": "EUR",
    "\u2022": "·",
    "\u00d7": "x",
    "\u00a9": "(c)",
    "\u00ae": "(r)",
    "\u2122": "TM",
    "\u1e9e": "SS",
}


def cluster_text(text):
    """The text with each character replaced by the one that has the cluster's code in Latin-1.

    Letters the cluster doesn't have lose their accent or become '?'. Emoji and control characters
    become a space.
    """
    out = []
    # Tidy the spaces first: Python takes some of the cluster's letter codes for white space.
    for c in " ".join(unicodedata.normalize("NFC", text or "").split()):
        if c in TABLE:
            out.append(chr(TABLE[c]))
            continue
        base = OTHER.get(c) or "".join(
            b for b in unicodedata.normalize("NFKD", c) if not unicodedata.combining(b)
        )
        if base and all(b in TABLE for b in base):
            out.append("".join(chr(TABLE[b]) for b in base))
        else:
            out.append("?" if c.isalnum() else " ")
    text = "".join(out).strip(" ")
    while "  " in text:
        text = text.replace("  ", " ")
    return text


def encode(text):
    """The text as the bytes to send."""
    return cluster_text(text).encode("latin-1")
