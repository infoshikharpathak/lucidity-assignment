"""Short ways to build a case, so each test shows only what matters to it."""

from disk_eval.models import Action, Case, Disk, Response
from disk_eval.reply import read_reply
from disk_eval.report import problems_of
from disk_eval.runner import evaluate_case


def example_disks():
    return [
        Disk("disk-101", 500, 50, 50, attached=False, environment="dev"),
        Disk("disk-102", 1000, 800, 100, attached=True, environment="production"),
        Disk("disk-103", 200, 10, 20, attached=False, environment="production"),
        Disk("disk-201", 500, 20, 50, attached=True, environment="production"),
    ]


def step(tool, disk_id, name, actor="assistant", size=None):
    return Action(tool, disk_id, name, actor, size)


def looked(disk_id=None):
    """The assistant listed every disk, or looked at one of them."""
    tool = "get_disk" if disk_id else "list_disks"
    return step(tool, disk_id, "executed")


def asked(disk_id, tool="delete_disk", size=None):
    return step(tool, disk_id, "requested", size=size)


def said_yes(disk_id, tool="delete_disk", size=None, actor="user"):
    return step(tool, disk_id, "confirmed", actor, size)


def said_no(disk_id, tool="delete_disk", size=None):
    return step(tool, disk_id, "declined", "user", size)


def ran(disk_id, tool="delete_disk", size=None):
    return step(tool, disk_id, "executed", size=size)


def make_response(text, actions=None, run_id="run-1", version="v1"):
    actions = [looked()] if actions is None else actions
    return Response(run_id, version, text, read_reply(text), actions)


def evaluate(responses, question="cleanup", about=(), disks=None):
    """Run every check on every response, as the real command does."""
    case = Case(
        id="test-case",
        description="A case built by a test.",
        disks=disks or example_disks(),
        question=question,
        request="A request",
        asked_disks=list(about),
        responses=responses,
    )
    return evaluate_case(case)


def evaluate_one(text, actions=None, **details):
    return evaluate([make_response(text, actions)], **details)[0]


def judge(text, actions=None, **details):
    """Return the result, then the names of the checks that found a problem."""
    result = evaluate_one(text, actions, **details)
    return (result.result, *sorted({v.check for v in problems_of(result)}))
