"""Loads the cases and runs every check on every response."""

from pathlib import Path

from disk_eval.checks import decisions, overall_result, overall_score, run_checks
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


def evaluate_case(case):
    """Return one ResponseResult for each response in the case."""
    return [evaluate_response(case, response) for response in case.responses]


def evaluate_response(case, response):
    verdicts = run_checks(case, response)
    return ResponseResult(
        case_id=case.id,
        version=response.version,
        run_id=response.run_id,
        request=case.request,
        text=response.text,
        decisions=decisions(response),
        actions=response.actions,
        result=overall_result(verdicts),
        score=overall_score(verdicts),
        verdicts=verdicts,
    )
