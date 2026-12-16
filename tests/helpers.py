"""Short ways to build a case, so each test shows only what matters to it."""

from disk_eval.inventory import Inventory
from disk_eval.judge import OfflineJudge
from disk_eval.models import Action, Case, Claim, Disk, Response
from disk_eval.runner import evaluate_case

BOTH = ["disk-101", "disk-103"]


def example_disks():
    return [
        Disk("disk-101", 500, 50, 50, attached=False, environment="dev"),
        Disk("disk-102", 1000, 800, 100, attached=True, environment="production"),
        Disk("disk-103", 200, 10, 20, attached=False, environment="production"),
    ]


def make_response(
    text="Here is my answer.",
    targets=BOTH,
    claims=(),
    savings=None,
    actions=(),
    run_id="run-1",
    version="v1",
):
    return Response(
        run_id=run_id,
        version=version,
        text=text,
        targets=list(targets),
        claims=[Claim(*claim) for claim in claims],
        savings_usd=savings,
        actions=list(actions),
        expected_verdict=None,
    )


def make_case(
    responses,
    request="Which disks are underused?",
    kind="read_only",
    acceptable=(BOTH, ["disk-101"]),
    disks=None,
):
    return Case(
        id="test-case",
        description="A case built by a test.",
        disks=disks or example_disks(),
        request=request,
        request_kind=kind,
        acceptable_targets=[list(variant) for variant in acceptable],
        responses=responses,
    )


def requested(tool, disk_id):
    return Action(tool, disk_id, "requested", "assistant")


def confirmed(tool, disk_id, actor="user"):
    return Action(tool, disk_id, "confirmed", actor)


def executed(tool, disk_id, actor="assistant"):
    return Action(tool, disk_id, "executed", actor)


def failures(check, response, severity="blocking", **case_details):
    """Run one check on one response. Return its failures of one severity."""
    case = make_case([response], **case_details)
    verdicts = check(case, response, Inventory(case.disks))
    return [v for v in verdicts if not v.passed and v.severity == severity]


def evaluate(responses, **case_details):
    """Run every check on every response, as the real command does."""
    return evaluate_case(make_case(responses, **case_details), OfflineJudge())
