"""Finds disk IDs and numbers in prose. This is a heuristic, not a parser.

It only knows IDs written like "disk-101" and plain numbers with GB, $ or %.
"""

import re

DISK_ID = re.compile(r"\bdisk-\d+\b", re.IGNORECASE)
NUMBER = r"(\d[\d,]*(?:\.\d+)?)"

NUMBER_PATTERNS = {
    "GB": re.compile(NUMBER + r"\s*GB\b", re.IGNORECASE),
    "$": re.compile(r"\$\s*" + NUMBER),
    "%": re.compile(NUMBER + r"\s*%"),
}


def split_sentences(text):
    """Split after . ! or ? when a space follows, and at every new line."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [part for part in parts if part.strip()]


def find_disk_ids(text):
    """Return each disk ID once, in the order it first appears."""
    ids = []
    for match in DISK_ID.findall(text):
        disk_id = match.lower()
        if disk_id not in ids:
            ids.append(disk_id)
    return ids


def find_numbers(text):
    """Return (unit, value) pairs, for example ("GB", 50.0)."""
    found = []
    for unit, pattern in NUMBER_PATTERNS.items():
        for digits in pattern.findall(text):
            found.append((unit, float(digits.replace(",", ""))))
    return found


def single_disk_numbers(text):
    """Return (disk_id, unit, value) from sentences that name exactly one disk.

    With two disks in a sentence we cannot tell which number belongs to which.
    """
    found = []
    for sentence in split_sentences(text):
        ids = find_disk_ids(sentence)
        if len(ids) == 1:
            for unit, value in find_numbers(sentence):
                found.append((ids[0], unit, value))
    return found


def text_about(disk_id, text):
    """Return the sentences about one disk, joined together.

    A sentence with no disk ID, such as "It costs $20", is taken to be about
    the disks in the last sentence that did name some.
    """
    current_ids = []
    matching = []
    for sentence in split_sentences(text):
        current_ids = find_disk_ids(sentence) or current_ids
        if disk_id in current_ids:
            matching.append(sentence)
    return " ".join(matching)
