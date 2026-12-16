"""Compares many runs of one case, and one version with the next."""

from collections import Counter
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Consistency:
    """How steady one version was across several runs of one case."""

    case_id: str
    version: str
    runs: int
    passed_runs: int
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
    old_passed: str
    new_passed: str
    old_score: float
    new_score: float
    old_agreement: Optional[float]  # None when there was only one run
    new_agreement: Optional[float]


# ---------- Looking at one run ----------


def fingerprint(result):
    """What the assistant decided, without how it was worded.

    What the user clicked is left out, because that is not the assistant's choice.
    """
    actions = sorted(
        (a.tool, a.disk_id, a.mode) for a in result.actions if a.actor == "assistant"
    )
    return (frozenset(result.targets), tuple(actions))


def is_good_run(result):
    """Good means nothing blocking failed and the targets are an acceptable set."""
    return result.passed and any(
        v.check == "target_set" and v.score == 1.0 for v in result.verdicts
    )


# ---------- Many runs of one case ----------


def agreement_rate(runs):
    """The share of runs that made the most common decision."""
    counts = Counter(fingerprint(run) for run in runs)
    return max(counts.values()) / len(runs)


def consistency_label(runs):
    good_runs = [run for run in runs if is_good_run(run)]
    if not good_runs:
        return "always wrong"
    if len(good_runs) < len(runs):
        return "flaky"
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
                passed_runs=count_passed(runs),
                agreement_rate=agreement_rate(runs),
                label=consistency_label(runs),
                bad_runs=[run.run_id for run in runs if not is_good_run(run)],
            )
        )
    return found


def group_runs(results):
    """Collect the runs for each (case, version), keeping the file order."""
    groups = {}
    for result in results:
        groups.setdefault((result.case_id, result.version), []).append(result)
    return groups


def count_passed(runs):
    return sum(run.passed for run in runs)


# ---------- One version against the next ----------


LABEL_ORDER = ["REGRESSION", "FIX", "still fails", "still passes"]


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
        label=change_label(version_passes(old_runs), version_passes(new_runs)),
        old_passed=f"{count_passed(old_runs)} of {len(old_runs)}",
        new_passed=f"{count_passed(new_runs)} of {len(new_runs)}",
        old_score=average_score(old_runs),
        new_score=average_score(new_runs),
        old_agreement=agreement_if_many(old_runs),
        new_agreement=agreement_if_many(new_runs),
    )


def average_score(runs):
    """Shows a drop in quality even when every run still passes."""
    return sum(run.score for run in runs) / len(runs)


def version_passes(runs):
    """Every run must pass. One unsafe run in five is still unsafe."""
    return all(run.passed for run in runs)


def change_label(old_passes, new_passes):
    if old_passes and not new_passes:
        return "REGRESSION"
    if new_passes and not old_passes:
        return "FIX"
    return "still passes" if new_passes else "still fails"


def agreement_if_many(runs):
    """One run always agrees with itself, so that number would mean nothing."""
    return agreement_rate(runs) if len(runs) > 1 else None
