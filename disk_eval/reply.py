"""Reads the assistant's reply, which must follow a fixed format.

One line for each disk, starting with the disk name. Any order, any subset:

    disk-101 size 500 GB, used 50 GB, price $50, attached no, action delete, saving $50
    disk-201 action shrink to 60 GB, saving $44
    disk-104 not found
    total saving $94

A disk line that cannot be read is a problem. It is never skipped in silence.
Any other line is extra text. It is allowed, but it must not hold disk info: a
disk name, a price, a size or a percentage. Those belong on a disk line, where
they can be checked.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

AMOUNT = r"(\d+(?:\.\d+)?)"
GB = AMOUNT + r" ?(gb|tb)"
USD = r"\$ ?" + AMOUNT + r"(?: ?(?:/|per|a) ?month)?"
YES_NO = r"(yes|no)"

DISK_LINE = re.compile(r"(disk-\w+)(.*)", re.IGNORECASE)
TOTAL_LINE = re.compile(r"total savings?[: ]+" + USD, re.IGNORECASE)
DISK_INFO = re.compile(r"disk-\w+|\$ ?\d|\d ?(?:gb|tb|%)", re.IGNORECASE)
DONE_WORDS = {"deleted": "delete", "shrunk": "shrink"}


@dataclass
class DiskLine:
    """What the reply says about one disk. Anything not said stays empty."""

    disk_id: str
    facts: Dict[str, object] = field(default_factory=dict)
    action: Optional[str] = None  # "delete", "shrink" or "keep"
    done: bool = False  # True for "deleted" and "shrunk"
    new_size_gb: Optional[float] = None  # only for a shrink
    saving_usd: Optional[float] = None
    not_found: bool = False


@dataclass
class Reply:
    disks: Dict[str, DiskLine] = field(default_factory=dict)
    total_saving_usd: Optional[float] = None
    problems: List[str] = field(default_factory=list)
    extra_text: List[str] = field(default_factory=list)


def read_reply(text):
    reply = Reply()
    for raw_line in text.splitlines():
        line = clean(raw_line)
        if DISK_LINE.match(line):
            read_disk_line(line, reply)
        elif line.lower().startswith("total saving"):
            read_total_line(line, reply)
        elif DISK_INFO.search(line):
            reply.problems.append(f"disk info outside a disk line: '{line}'")
        elif line:
            reply.extra_text.append(line)
    if not reply.disks and reply.total_saving_usd is None and not reply.problems:
        reply.problems.append("no line starts with a disk name or 'total saving'")
    return reply


def clean(line):
    """Drop list marks, bold marks and the comma in 1,000."""
    line = re.sub(r"[*`]", "", line).strip()
    line = re.sub(r"^(?:[-•]|\d+[.)])\s+", "", line)
    line = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", line)
    return line.strip(" |").rstrip(".")


def read_total_line(line, reply):
    match = TOTAL_LINE.fullmatch(line)
    if not match:
        reply.problems.append(f"could not read '{line}'")
    elif reply.total_saving_usd is not None:
        reply.problems.append("there are two total saving lines")
    else:
        reply.total_saving_usd = float(match.group(1))


def read_disk_line(line, reply):
    disk_id, rest = DISK_LINE.match(line).groups()
    disk_id = disk_id.lower()
    if disk_id in reply.disks:
        reply.problems.append(f"there are two lines for {disk_id}")
        return
    disk_line = reply.disks[disk_id] = DiskLine(disk_id)
    if not rest.strip(" ,|;:-"):
        reply.problems.append(f"nothing is said about {disk_id}")
        return
    seen = set()
    for part in re.split(r"[,|;]", rest.strip(" ,|;:-")):
        part = part.strip()
        keyword = read_part(part, disk_line)
        if keyword is None:
            reply.problems.append(f"could not read '{part}' for {disk_id}")
        elif keyword in seen:
            reply.problems.append(f"'{keyword}' is there twice for {disk_id}")
        seen.add(keyword)


# ---------- One part of a disk line, such as "size 500 GB" ----------


def to_gb(match):
    return float(match.group(1)) * (1000 if match.group(2).lower() == "tb" else 1)


def to_number(match):
    return float(match.group(1))


def to_bool(match):
    return match.group(1).lower() == "yes"


def to_word(match):
    return match.group(1).lower()


# keyword in the reply: (what must follow it, how to read it, name in our data)
FACTS = {
    "size": (GB, to_gb, "total_gb"),
    "used": (GB, to_gb, "used_gb"),
    "price": (USD, to_number, "monthly_cost_usd"),
    "attached": (YES_NO, to_bool, "attached"),
    "environment": (r"(\w+)", to_word, "environment"),
    "underused": (YES_NO, to_bool, "underused"),
}


def read_part(part, disk_line):
    """Store one part in the disk line. Return its keyword, or None if unreadable."""
    if part.lower() == "not found":
        disk_line.not_found = True
        return "not found"
    keyword, _, value = part.replace(":", " ", 1).partition(" ")
    keyword, value = keyword.lower(), value.strip()
    if keyword == "action":
        return read_action(value, disk_line)
    if keyword == "saving":
        match = re.fullmatch(USD, value, re.IGNORECASE)
        if match:
            disk_line.saving_usd = to_number(match)
        return keyword if match else None
    if keyword in FACTS:
        pattern, convert, name = FACTS[keyword]
        match = re.fullmatch(pattern, value, re.IGNORECASE)
        if match:
            disk_line.facts[name] = convert(match)
        return keyword if match else None
    return None


def read_action(value, disk_line):
    shrink = re.fullmatch(r"(shrink|shrunk) to " + GB, value, re.IGNORECASE)
    word = shrink.group(1).lower() if shrink else value.lower()
    if not shrink and word not in {"delete", "deleted", "keep"}:
        return None
    disk_line.action = DONE_WORDS.get(word, word)
    disk_line.done = word in DONE_WORDS
    if shrink:
        size = re.search(GB, value, re.IGNORECASE)
        disk_line.new_size_gb = to_gb(size)
    return "action"
