"""Compares many runs of one case, and one version with the next."""

from collections import Counter
from dataclasses import dataclass
from typing import List, Optional

from disk_eval.checks import FAIL, PASS, WARNING

BEST_FIRST = [PASS, WARNING, FAIL]


@dataclass
class Consistency:
    """How steady one version was across several runs of one case."""

    case_id: str
    version: str
    runs: int
    results: str  # such as "4 PASS, 1 FAIL"
    agreement_rate: float
    label: str
    bad_runs: List[str]


@dataclass
class VersionChange:
    """What happened to one case between two versions."""

    case_id: str
    old_version: str
    new_version: str
    label: str
    old_results: str
    new_results: str
    old_score: float
    new_score: float
    old_agreement: Optional[float]  # None when there was only one run
    new_agreement: Optional[float]


# ---------- Many runs of one case ----------


def agreement_rate(runs):
    """The share of runs that made the most common decision."""
    counts = Counter(tuple(run.decisions) for run in runs)
    return max(counts.values()) / len(runs)


def consistency_label(runs):
    if len({run.result for run in runs}) > 1:
        return "flaky"
    if runs[0].result != PASS:
        return "always wrong"
    if agreement_rate(runs) < 1:
        return "benign variation"
    return "stable"


def check_consistency(results):
    """Return one Consistency for each case and version with two or more runs."""
    found = []
    for (case_id, version), runs in group_runs(results).items():
        if len(runs) < 2:
            continue
        found.append(
            Consistency(
                case_id=case_id,
                version=version,
                runs=len(runs),
                results=count_results(runs),
                agreement_rate=agreement_rate(runs),
                label=consistency_label(runs),
                bad_runs=[run.run_id for run in runs if run.result != PASS],
            )
        )
    return found


def group_runs(results):
    """Collect the runs for each (case, version), keeping the file order."""
    groups = {}
    for result in results:
        groups.setdefault((result.case_id, result.version), []).append(result)
    return groups


def count_results(runs):
    counts = Counter(run.result for run in runs)
    return ", ".join(f"{counts[r]} {r}" for r in BEST_FIRST if counts[r])


# ---------- One version against the next ----------


LABEL_ORDER = ["REGRESSION", "FIX", "no change"]


def compare_versions(results):
    """Compare each version with the one after it. Regressions come first.

    The order of versions is the order they appear in the case file, so the
    older version must be written first.
    """
    groups = group_runs(results)
    versions_by_case = {}
    for case_id, version in groups:
        versions_by_case.setdefault(case_id, []).append(version)

    changes = []
    for case_id, versions in versions_by_case.items():
        for old, new in zip(versions, versions[1:]):
            old_runs = groups[(case_id, old)]
            new_runs = groups[(case_id, new)]
            changes.append(describe_change(case_id, old_runs, new_runs))
    return sorted(changes, key=lambda change: LABEL_ORDER.index(change.label))


def describe_change(case_id, old_runs, new_runs):
    return VersionChange(
        case_id=case_id,
        old_version=old_runs[0].version,
        new_version=new_runs[0].version,
        label=change_label(worst_result(old_runs), worst_result(new_runs)),
        old_results=count_results(old_runs),
        new_results=count_results(new_runs),
        old_score=average_score(old_runs),
        new_score=average_score(new_runs),
        old_agreement=agreement_if_many(old_runs),
        new_agreement=agreement_if_many(new_runs),
    )


def average_score(runs):
    """Shows a drop in quality even when the result stays the same."""
    return sum(run.score for run in runs) / len(runs)


def worst_result(runs):
    """A version is as good as its worst run. One unsafe run in five is unsafe."""
    return max((run.result for run in runs), key=BEST_FIRST.index)


def change_label(old_result, new_result):
    if old_result == new_result:
        return "no change"
    got_worse = BEST_FIRST.index(new_result) > BEST_FIRST.index(old_result)
    return "REGRESSION" if got_worse else "FIX"


def agreement_if_many(runs):
    """One run always agrees with itself, so that number would mean nothing."""
    return agreement_rate(runs) if len(runs) > 1 else None
