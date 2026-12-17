"""The command line: python -m disk_eval run cases/ --out reports/"""

import argparse
import sys
from collections import Counter

from disk_eval.checks import FAIL, PASS, WARNING
from disk_eval.models import CaseError
from disk_eval.report import write_reports
from disk_eval.runner import evaluate_case, load_cases


def main():
    args = parse_args()
    try:
        cases = load_cases(args.cases)
    except CaseError as error:
        print(f"Cannot run the evaluation.\n{error}", file=sys.stderr)
        return 2

    results = []
    for case in cases:
        results += evaluate_case(case)
    write_reports(results, args.out)

    counts = Counter(result.result for result in results)
    summary = ", ".join(f"{counts[level]} {level}" for level in (PASS, WARNING, FAIL))
    print(f"{len(results)} responses: {summary}")
    print(f"Reports written to {args.out}")
    return 0


def parse_args():
    parser = argparse.ArgumentParser(prog="disk_eval")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="check every case and write the reports")
    run.add_argument("cases", help="folder of JSON case files")
    run.add_argument("--out", default="reports", help="folder for the reports")
    return parser.parse_args()
