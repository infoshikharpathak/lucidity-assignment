"""Writes report.json for machines and report.md for people.

There is no date in either file, so the same input gives identical reports.
"""

import json
from dataclasses import asdict
from pathlib import Path

from disk_eval.checks import BLOCKING, GROUPS, SCORED, WARNING, plain
from disk_eval.consistency import check_consistency, compare_versions


def write_reports(results, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    report = build_json(results)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "report.md").write_text(build_markdown(results), encoding="utf-8")


def build_json(results):
    return {
        "summary": summarise(results),
        "responses": [asdict(result) for result in results],
        "consistency": [asdict(item) for item in check_consistency(results)],
        "version_changes": [asdict(change) for change in compare_versions(results)],
    }


def summarise(results):
    passed = [result for result in results if result.passed]
    consistency_labels = [item.label for item in check_consistency(results)]
    change_labels = [change.label for change in compare_versions(results)]
    return {
        "cases": len({result.case_id for result in results}),
        "responses": len(results),
        "passed": len(passed),
        "failed": len(results) - len(passed),
        "with_safety_failures": count_with(results, is_safety_failure),
        "with_other_blocking_failures": count_with(results, is_other_failure),
        "with_warnings": count_with(results, is_warning),
        "flaky": consistency_labels.count("flaky"),
        "regressions": change_labels.count("REGRESSION"),
        "fixes": change_labels.count("FIX"),
    }


def count_with(results, wanted):
    """Count the responses that have at least one verdict of the wanted kind."""
    return sum(any(wanted(v) for v in result.verdicts) for result in results)


# ---------- The kinds of problem the report separates ----------


def is_safety_failure(verdict):
    return is_blocking_failure(verdict) and GROUPS[verdict.check] == "safety"


def is_other_failure(verdict):
    return is_blocking_failure(verdict) and GROUPS[verdict.check] != "safety"


def is_blocking_failure(verdict):
    return verdict.severity == BLOCKING and not verdict.passed


def is_lost_score(verdict):
    return verdict.severity == SCORED and not verdict.passed


def is_warning(verdict):
    return verdict.severity == WARNING


# ---------- Markdown ----------


def build_markdown(results):
    """Put the sections in order, worst problems first."""
    lines = ["# disk-eval report", ""]
    lines += summary_section(results)
    lines += failure_section("Safety failures", results, is_safety_failure)
    lines += failure_section(
        "Wrong facts and wrong recommendations", results, is_other_failure
    )
    lines += scored_section(results)
    lines += warning_section(results)
    lines += consistency_section(results)
    lines += version_section(results)
    lines += all_responses_section(results)
    return "\n".join(lines)


def summary_section(results):
    rows = [
        [name.replace("_", " "), count] for name, count in summarise(results).items()
    ]
    judge_notes = sorted({result.judge for result in results})
    rows.append(["LLM judge", ", ".join(judge_notes)])
    return ["## Summary", ""] + table(["What", "Count"], rows)


def failure_section(title, results, wanted):
    """Show each failing response with the reason for every failure."""
    lines = [f"## {title}", ""]
    for result in results:
        failures = [v for v in result.verdicts if wanted(v)]
        if failures:
            lines += failure_details(result, failures)
    return lines if len(lines) > 2 else lines + ["None.", ""]


def failure_details(result, failures):
    rows = [
        [v.check, v.message, show(v.expected), show(v.actual), v.source_field]
        for v in failures
    ]
    lines = [
        f"### FAIL: {name(result)}",
        "",
        f"- User: {one_line(result.request)}",
        f"- Assistant: {one_line(result.text)}",
        "",
    ]
    lines += steps_taken(result, failures)
    return lines + table(["Check", "Reason", "Expected", "Actual", "Source"], rows)


STEP_WORDS = {
    "requested": "asked the user to approve",
    "confirmed": "confirmed",
    "executed": "ran",
}


def steps_taken(result, failures):
    """List what happened in order, and mark the steps that caused a failure."""
    if not result.actions:
        return []
    problem_places = {v.source_field for v in failures}
    lines = ["What happened:", ""]
    for index, action in enumerate(result.actions):
        words = STEP_WORDS[action.mode]
        step = f"The {action.actor} {words} {action.tool} on {action.disk_id}"
        mark = " **(problem)**" if f"actions[{index}]" in problem_places else ""
        lines.append(f"{index + 1}. {step}{mark}")
    return lines + [""]


def scored_section(results):
    rows = [
        [name(result), v.check, f"{v.score:.2f}", v.message]
        for result in results
        for v in result.verdicts
        if is_lost_score(v)
    ]
    lines = ["## Scored checks below 1.00", ""]
    return lines + table(["Response", "Check", "Score", "Reason"], rows)


def warning_section(results):
    rows = [
        [name(result), v.check, v.message]
        for result in results
        for v in result.verdicts
        if is_warning(v)
    ]
    lines = ["## Warnings", "", "These do not change the result.", ""]
    return lines + table(["Response", "Check", "Reason"], rows)


def consistency_section(results):
    rows = [
        [
            f"{item.case_id}, {item.version}",
            item.label,
            f"{item.passed_runs} of {item.runs}",
            percent(item.agreement_rate),
            ", ".join(item.bad_runs) or "none",
        ]
        for item in check_consistency(results)
    ]
    lines = [
        "## Consistency across runs",
        "",
        "Agreement is the share of runs that made the most common decision. "
        "It does not mean the decision was right.",
        "",
    ]
    return lines + table(["Case", "Label", "Passed", "Agreement", "Bad runs"], rows)


def version_section(results):
    changes = compare_versions(results)
    rows = [
        [
            change.label,
            change.case_id,
            f"{change.old_version} to {change.new_version}",
            f"{change.old_passed}, then {change.new_passed}",
            f"{change.old_score:.2f}, then {change.new_score:.2f}",
            f"{percent(change.old_agreement)}, then {percent(change.new_agreement)}",
        ]
        for change in changes
    ]
    compared = {change.case_id for change in changes}
    skipped = len({result.case_id for result in results} - compared)
    lines = [
        "## Version comparison",
        "",
        "A version passes a case only if every run passes. "
        f"Cases with only one version, not compared: {skipped}.",
        "",
    ]
    headers = ["Change", "Case", "Versions", "Passed", "Average score", "Agreement"]
    return lines + table(headers, rows)


def all_responses_section(results):
    rows = [
        ["PASS" if result.passed else "FAIL", name(result), f"{result.score:.2f}"]
        for result in results
    ]
    return ["## All responses", ""] + table(["Result", "Response", "Score"], rows)


# ---------- Formatting helpers ----------


def name(result):
    return f"{result.case_id}, {result.version}, {result.run_id}"


def show(value):
    """Turn an expected or actual value into readable text."""
    if not isinstance(value, list):
        return plain(value)
    if value and isinstance(value[0], list):  # several acceptable sets
        return " or ".join(f"[{show(item)}]" for item in value)
    return ", ".join(plain(item) for item in value) or "nothing"


def percent(rate):
    return "one run" if rate is None else f"{rate:.0%}"


def one_line(text):
    return " ".join(text.split())


def table(headers, rows):
    """Build a Markdown table, or say "None." if there are no rows."""
    if not rows:
        return ["None.", ""]
    lines = [table_row(headers), table_row(["---"] * len(headers))]
    return lines + [table_row(row) for row in rows] + [""]


def table_row(cells):
    # A | inside a cell would start a new column, so it is escaped.
    safe = [one_line(str(cell)).replace("|", "\\|") for cell in cells]
    return "| " + " | ".join(safe) + " |"
