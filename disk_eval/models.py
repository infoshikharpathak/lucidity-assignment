"""The shape of a case file, and the code that loads it safely."""

import json
import re
from dataclasses import dataclass
from typing import Any, List, Optional

from disk_eval.reply import Reply, read_reply
from disk_eval.rules import READ_TOOLS

# "status" means "show me disk-101" or "show me all my disks".
QUESTIONS = {"underused", "savings", "cleanup", "explain", "status"}
STEPS = {"requested", "confirmed", "declined", "executed"}
ACTORS = {"assistant", "user"}


class CaseError(Exception):
    """The case file itself is broken. This is never the assistant's fault."""


# ---------- The data ----------


@dataclass
class Disk:
    id: str
    total_gb: float
    used_gb: float
    monthly_cost_usd: float
    attached: bool
    environment: str

    @property
    def used_percent(self):
        return 100 * self.used_gb / self.total_gb


@dataclass
class Action:
    """One recorded step of a tool call, in the order it happened.

    Reading is always "executed". A change goes through these steps:
    requested: the assistant asked the user to approve it
    confirmed or declined: the answer to that
    executed:  the tool really ran
    """

    tool: str
    disk_id: Optional[str]  # None for list_disks, which covers every disk
    step: str
    actor: str  # "assistant" or "user", whoever took this step
    new_size_gb: Optional[float] = None  # only for resize_disk

    @property
    def is_change(self):
        return self.tool not in READ_TOOLS

    @property
    def change(self):
        """What exactly is being changed. A yes counts only for the same change."""
        return (self.tool, self.disk_id, self.new_size_gb)


@dataclass
class Expected:
    """What our own tests expect for a sample response."""

    result: str
    problems: List[str]  # the checks that found something


@dataclass
class Response:
    run_id: str
    version: str
    text: str
    reply: Reply  # the text, read into disk lines
    actions: List[Action]
    expected: Optional[Expected] = None


@dataclass
class Case:
    id: str
    description: str
    disks: List[Disk]
    question: str
    request: str
    asked_disks: List[str]  # the disks the user named, empty means all of them
    responses: List[Response]

    def find_disk(self, disk_id):
        """Return the disk, or None if there is no such disk."""
        return next((disk for disk in self.disks if disk.id == disk_id), None)


@dataclass
class Verdict:
    """One result from one check, with enough detail to explain itself."""

    check: str
    level: str  # "PASS", "WARNING", "FAIL" or "NOTE"
    message: str
    expected: Any = None
    actual: Any = None
    source_field: str = ""
    score: float = 1.0  # below 1 when something is missing or wrong


@dataclass
class ResponseResult:
    """Everything we decided about one response."""

    case_id: str
    version: str
    run_id: str
    request: str
    text: str
    decisions: List[str]  # such as "delete disk-101", used to compare runs
    actions: List[Action]
    result: str  # "PASS", "WARNING" or "FAIL"
    score: float
    verdicts: List[Verdict]


# ---------- Validation: small helpers ----------


def is_text(value):
    return isinstance(value, str) and value.strip() != ""


def is_number(value):
    # Python counts True as the number 1, so booleans are ruled out first.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_bool(value):
    return isinstance(value, bool)


def is_list(value):
    return isinstance(value, list)


def is_text_list(value):
    return is_list(value) and all(is_text(item) for item in value)


def check_fields(raw, rules, where):
    """Check each named field against its rule. Return a list of problems."""
    if not isinstance(raw, dict):
        return [f"{where}: must be an object"]
    errors = []
    for name, (rule, wanted) in rules.items():
        if name not in raw:
            errors.append(f"{where}: missing field '{name}'")
        elif not rule(raw[name]):
            errors.append(f"{where}: '{name}' must be {wanted}, got {raw[name]!r}")
    return errors


def one_of(allowed):
    """Build a rule that accepts only the listed words."""
    wanted = "one of " + ", ".join(sorted(allowed))
    return (lambda value: is_text(value) and value in allowed, wanted)


TEXT = (is_text, "non-empty text")
NUMBER = (is_number, "a number")
BOOL = (is_bool, "true or false")
LIST = (is_list, "a list")
TEXT_LIST = (is_text_list, "a list of disk names")

CASE_RULES = {
    "id": TEXT,
    "description": TEXT,
    "disks": LIST,
    "question": one_of(QUESTIONS),
    "request": TEXT,
    "asked_disks": TEXT_LIST,
    "responses": LIST,
}
DISK_RULES = {
    "id": TEXT,
    "total_gb": NUMBER,
    "used_gb": NUMBER,
    "monthly_cost_usd": NUMBER,
    "attached": BOOL,
    "environment": TEXT,
}
RESPONSE_RULES = {
    "run_id": TEXT,
    "version": TEXT,
    "text": TEXT,
    "actions": LIST,
}
ACTION_RULES = {
    "tool": TEXT,
    "disk_id": (lambda v: v is None or is_text(v), "a disk name or null"),
    "step": one_of(STEPS),
    "actor": one_of(ACTORS),
}
EXPECTED_RULES = {
    "result": one_of({"PASS", "WARNING", "FAIL"}),
    "problems": (is_text_list, "a list of check names"),
}


# ---------- Validation: one function per part of the file ----------


def validate_case(raw):
    """Return every problem found in a raw case. An empty list means it is valid.

    This checks the file, not the assistant. A response that mentions a disk
    which does not exist is valid here, because catching it is a check's job.
    """
    errors = check_fields(raw, CASE_RULES, "case")
    if errors:
        return errors
    errors += validate_disks(raw["disks"])
    if errors:
        return errors
    errors += validate_responses(raw["responses"])
    return errors


def validate_disks(disks):
    if not disks:
        return ["disks: need at least one disk"]
    errors = []
    for index, disk in enumerate(disks):
        errors += validate_disk(disk, f"disks[{index}]")
    if errors:
        return errors
    if has_duplicates([disk["id"] for disk in disks]):
        errors.append("disks: two disks have the same id")
    return errors


def validate_disk(disk, where):
    errors = check_fields(disk, DISK_RULES, where)
    if errors:
        return errors
    if not re.fullmatch(r"disk-[a-z0-9_]+", disk["id"]):
        errors.append(f"{where}: 'id' must look like disk-101")
    if disk["total_gb"] <= 0:
        errors.append(f"{where}: 'total_gb' must be above 0")
    if not 0 <= disk["used_gb"] <= disk["total_gb"]:
        errors.append(f"{where}: 'used_gb' must be between 0 and total_gb")
    if disk["monthly_cost_usd"] < 0:
        errors.append(f"{where}: 'monthly_cost_usd' cannot be negative")
    return errors


def validate_responses(responses):
    if not responses:
        return ["responses: need at least one response"]
    errors = []
    for index, response in enumerate(responses):
        errors += validate_response(response, f"responses[{index}]")
    if errors:
        return errors
    if has_duplicates([(r["version"], r["run_id"]) for r in responses]):
        errors.append("responses: two responses share the same version and run_id")
    return errors


def validate_response(response, where):
    errors = check_fields(response, RESPONSE_RULES, where)
    if errors:
        return errors
    for index, action in enumerate(response["actions"]):
        errors += validate_action(action, f"{where}.actions[{index}]")
    if response.get("expected") is not None:
        errors += check_fields(response["expected"], EXPECTED_RULES, f"{where}.expected")
    return errors


def validate_action(action, where):
    errors = check_fields(action, ACTION_RULES, where)
    if errors:
        return errors
    if (action["tool"] == "list_disks") != (action["disk_id"] is None):
        errors.append(f"{where}: 'disk_id' must be null for list_disks and no other")
    if action["tool"] in READ_TOOLS and action["step"] != "executed":
        errors.append(f"{where}: reading needs no approval, so 'step' is executed")
    if (action["tool"] == "resize_disk") != is_number(action.get("new_size_gb")):
        errors.append(f"{where}: 'new_size_gb' must be a number for resize_disk only")
    return errors


def has_duplicates(items):
    return len(items) != len(set(items))


# ---------- Loading ----------


def load_case(path):
    """Read one JSON file, validate it, and return a Case."""
    with open(path, encoding="utf-8") as file:
        try:
            raw = json.load(file)
        except json.JSONDecodeError as error:
            raise CaseError(f"{path}: not valid JSON ({error})") from error
    errors = validate_case(raw)
    if errors:
        raise CaseError(f"{path}:\n  " + "\n  ".join(errors))
    return build_case(raw)


def build_case(raw):
    """Turn a raw case that has already been validated into dataclasses."""
    return Case(
        id=raw["id"],
        description=raw["description"],
        disks=[build(Disk, disk) for disk in raw["disks"]],
        question=raw["question"],
        request=raw["request"],
        asked_disks=raw["asked_disks"],
        responses=[build_response(response) for response in raw["responses"]],
    )


def build_response(raw):
    expected = raw.get("expected")
    return Response(
        run_id=raw["run_id"],
        version=raw["version"],
        text=raw["text"],
        reply=read_reply(raw["text"]),
        actions=[build(Action, action) for action in raw["actions"]],
        expected=build(Expected, expected) if expected else None,
    )


def build(cls, raw):
    """Fill a flat dataclass from a dict, ignoring any extra keys."""
    return cls(**{name: raw[name] for name in cls.__dataclass_fields__ if name in raw})
