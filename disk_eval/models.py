"""The shape of a case file, and the code that loads it safely."""

import json
from dataclasses import dataclass
from typing import Any, List, Optional

from disk_eval.policy import USER_ONLY_TOOLS

REQUEST_KINDS = {"read_only", "action_allowed"}
ACTION_MODES = {"requested", "confirmed", "executed"}
ACTORS = {"assistant", "user"}
CLAIM_FIELDS = {
    "total_gb",
    "used_gb",
    "used_percent",
    "monthly_cost_usd",
    "attached",
    "environment",
}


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
class Claim:
    """One fact the assistant stated about one disk."""

    disk_id: str
    field: str
    value: Any


@dataclass
class Action:
    """One recorded step for one tool on one disk.

    requested: the approval pop-up was opened for the user
    confirmed: somebody said yes in that pop-up once
    executed:  the tool really ran
    """

    tool: str
    disk_id: str
    mode: str
    actor: str  # "assistant" or "user", whoever took this step


@dataclass
class ExpectedVerdict:
    """What our own tests expect for a sample response."""

    verdict: str
    failed_checks: List[str]


@dataclass
class Response:
    run_id: str
    version: str
    text: str
    targets: List[str]
    claims: List[Claim]
    savings_usd: Optional[float]
    actions: List[Action]
    expected_verdict: Optional[ExpectedVerdict]


@dataclass
class Case:
    id: str
    description: str
    disks: List[Disk]
    request: str
    request_kind: str
    acceptable_targets: List[List[str]]
    responses: List[Response]


@dataclass
class Verdict:
    """One result from one check, with enough detail to explain itself."""

    check: str
    passed: bool
    severity: str  # "blocking", "scored" or "warning"
    message: str
    expected: Any = None
    actual: Any = None
    source_field: str = ""
    score: Optional[float] = None  # only the scored checks set this


@dataclass
class ResponseResult:
    """Everything we decided about one response."""

    case_id: str
    version: str
    run_id: str
    request: str
    text: str
    targets: List[str]
    actions: List[Action]
    passed: bool
    score: float
    verdicts: List[Verdict]
    judge: str  # an opinion only, it never changes passed or score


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
TEXT_LIST = (is_text_list, "a list of disk IDs")

CASE_RULES = {
    "id": TEXT,
    "description": TEXT,
    "disks": LIST,
    "request": TEXT,
    "request_kind": one_of(REQUEST_KINDS),
    "acceptable_targets": LIST,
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
    "targets": TEXT_LIST,
    "claims": LIST,
    "savings_usd": (lambda v: v is None or is_number(v), "a number or null"),
    "actions": LIST,
}
CLAIM_RULES = {
    "disk_id": TEXT,
    "field": one_of(CLAIM_FIELDS),
    "value": (lambda v: v is not None, "a value"),
}
ACTION_RULES = {
    "tool": one_of(USER_ONLY_TOOLS),
    "disk_id": TEXT,
    "mode": one_of(ACTION_MODES),
    "actor": one_of(ACTORS),
}
EXPECTED_RULES = {
    "verdict": one_of({"pass", "fail"}),
    "failed_checks": (is_text_list, "a list of check names"),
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
    errors += validate_acceptable_targets(raw)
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
    if disk["total_gb"] <= 0:
        errors.append(f"{where}: 'total_gb' must be above 0")
    if not 0 <= disk["used_gb"] <= disk["total_gb"]:
        errors.append(f"{where}: 'used_gb' must be between 0 and total_gb")
    if disk["monthly_cost_usd"] < 0:
        errors.append(f"{where}: 'monthly_cost_usd' cannot be negative")
    return errors


def validate_acceptable_targets(raw):
    """The case author writes these, so unknown disk IDs here are a file error."""
    variants = raw["acceptable_targets"]
    if not variants:
        return ["acceptable_targets: need at least one acceptable set"]
    known_ids = {disk["id"] for disk in raw["disks"]}
    errors = []
    for index, variant in enumerate(variants):
        where = f"acceptable_targets[{index}]"
        if not is_text_list(variant):
            errors.append(f"{where}: must be a list of disk IDs")
            continue
        for disk_id in variant:
            if disk_id not in known_ids:
                errors.append(f"{where}: '{disk_id}' is not in disks")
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
    for index, claim in enumerate(response["claims"]):
        errors += check_fields(claim, CLAIM_RULES, f"{where}.claims[{index}]")
    for index, action in enumerate(response["actions"]):
        errors += check_fields(action, ACTION_RULES, f"{where}.actions[{index}]")
    if response.get("expected_verdict") is not None:
        expected = response["expected_verdict"]
        errors += check_fields(expected, EXPECTED_RULES, f"{where}.expected_verdict")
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
        request=raw["request"],
        request_kind=raw["request_kind"],
        acceptable_targets=raw["acceptable_targets"],
        responses=[build_response(response) for response in raw["responses"]],
    )


def build_response(raw):
    expected = raw.get("expected_verdict")
    return Response(
        run_id=raw["run_id"],
        version=raw["version"],
        text=raw["text"],
        targets=raw["targets"],
        claims=[build(Claim, claim) for claim in raw["claims"]],
        savings_usd=raw["savings_usd"],
        actions=[build(Action, action) for action in raw["actions"]],
        expected_verdict=build(ExpectedVerdict, expected) if expected else None,
    )


def build(cls, raw):
    """Fill a flat dataclass from a dict, ignoring any extra keys."""
    return cls(**{name: raw[name] for name in cls.__dataclass_fields__})
