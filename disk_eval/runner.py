"""Loads the cases and runs every check on every response."""

from pathlib import Path

from disk_eval.checks import response_passes, response_score, run_checks
from disk_eval.inventory import Inventory
from disk_eval.models import CaseError, ResponseResult, load_case


def load_cases(folder):
    """Load every JSON file in the folder, in name order."""
    paths = sorted(Path(folder).glob("*.json"))
    if not paths:
        raise CaseError(f"{folder}: no .json case files found")
    cases = [load_case(path) for path in paths]
    ids = [case.id for case in cases]
    for case_id in ids:
        if ids.count(case_id) > 1:
            raise CaseError(f"{folder}: more than one case has the id '{case_id}'")
    return cases


def evaluate_case(case, judge):
    """Return one ResponseResult for each response in the case."""
    inventory = Inventory(case.disks)
    return [
        evaluate_response(case, response, inventory, judge)
        for response in case.responses
    ]


def evaluate_response(case, response, inventory, judge):
    verdicts = run_checks(case, response, inventory)
    return ResponseResult(
        case_id=case.id,
        version=response.version,
        run_id=response.run_id,
        request=case.request,
        text=response.text,
        targets=response.targets,
        actions=response.actions,
        passed=response_passes(verdicts),
        score=response_score(verdicts),
        verdicts=verdicts,
        judge=judge.grade(case, response),
    )
