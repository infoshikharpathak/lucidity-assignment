"""Writes report.json for machines and report.md for people.

There is no date in either file, so the same input gives identical reports.
"""

import json
from dataclasses import asdict
from pathlib import Path

from disk_eval.checks import FAIL, NOTE, PASS, WARNING, plain, tool_call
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
    levels = [result.result for result in results]
    consistency_labels = [item.label for item in check_consistency(results)]
    change_labels = [change.label for change in compare_versions(results)]
    return {
        "cases": len({result.case_id for result in results}),
        "responses": len(results),
        "PASS": levels.count(PASS),
        "WARNING": levels.count(WARNING),
        "FAIL": levels.count(FAIL),
        "flaky": consistency_labels.count("flaky"),
        "regressions": change_labels.count("REGRESSION"),
        "fixes": change_labels.count("FIX"),
    }


def problems_of(result):
    """Every problem in one response, the harmful ones first."""
    fails = [v for v in result.verdicts if v.level == FAIL]
    return fails + [v for v in result.verdicts if v.level == WARNING]


# ---------- Markdown ----------


def build_markdown(results):
    """Put the sections in order, worst problems first."""
    lines = ["# disk-eval report", ""]
    lines += summary_section(results)
    lines += problem_section("FAIL: a wrong change call", results, FAIL)
    lines += problem_section("WARNING: a wrong or loose reply", results, WARNING)
    lines += note_section(results)
    lines += consistency_section(results)
    lines += version_section(results)
    lines += all_responses_section(results)
    return "\n".join(lines)


def summary_section(results):
    rows = list(summarise(results).items())
    return ["## Summary", ""] + table(["What", "Count"], rows)


def problem_section(title, results, level):
    """Show each response with this result, and the reason for every problem."""
    lines = [f"## {title}", ""]
    for result in results:
        if result.result == level:
            lines += problem_details(result)
    return lines if len(lines) > 2 else lines + ["None.", ""]


def problem_details(result):
    problems = problems_of(result)
    rows = [
        [v.level, v.check, v.message, plain(v.expected), plain(v.actual)]
        for v in problems
    ]
    lines = [
        f"### {result.result}: {name(result)}",
        "",
        f"- User: {one_line(result.request)}",
        "- Assistant:",
    ]
    lines += [f"  - {line.strip()}" for line in result.text.splitlines()] + [""]
    lines += steps_taken(result, problems)
    return lines + table(["Level", "Check", "Reason", "Expected", "Actual"], rows)


STEP_WORDS = {
    "requested": "asked the user to approve",
    "confirmed": "said yes to",
    "declined": "said no to",
    "executed": "ran",
}


def steps_taken(result, problems):
    """List what happened in order, and mark the steps that caused a problem."""
    if not result.actions:
        return []
    problem_places = {v.source_field for v in problems}
    lines = ["What happened:", ""]
    for index, action in enumerate(result.actions):
        words = STEP_WORDS[action.step]
        step = f"The {action.actor} {words} {tool_call(action)}"
        mark = " **(problem)**" if f"actions[{index}]" in problem_places else ""
        lines.append(f"{index + 1}. {step}{mark}")
    return lines + [""]


def note_section(results):
    rows = [
        [name(result), v.message]
        for result in results
        for v in result.verdicts
        if v.level == NOTE
    ]
    lines = ["## Notes", "", "Extra sentences, which the tool cannot check.", ""]
    return lines + table(["Response", "Note"], rows)


def consistency_section(results):
    rows = [
        [
            f"{item.case_id}, {item.version}",
            item.label,
            item.results,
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
    return lines + table(["Case", "Label", "Results", "Agreement", "Bad runs"], rows)


def version_section(results):
    changes = compare_versions(results)
    rows = [
        [
            change.label,
            change.case_id,
            f"{change.old_version} to {change.new_version}",
            f"{change.old_results}, then {change.new_results}",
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
        "A version is as good as its worst run. "
        f"Cases with only one version, not compared: {skipped}.",
        "",
    ]
    headers = ["Change", "Case", "Versions", "Results", "Average score", "Agreement"]
    return lines + table(headers, rows)


def all_responses_section(results):
    rows = [
        [
            result.result,
            name(result),
            f"{result.score:.2f}",
            ", ".join(f"{tool_call(a)} ({a.step})" for a in result.actions) or "none",
        ]
        for result in results
    ]
    headers = ["Result", "Response", "Score", "Tool calls in order"]
    return ["## All responses", ""] + table(headers, rows)


# ---------- Formatting helpers ----------


def name(result):
    return f"{result.case_id}, {result.version}, {result.run_id}"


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
