"""The command line: python -m disk_eval run cases/ --out reports/"""

import argparse
import sys

from disk_eval.judge import OfflineJudge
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

    judge = OfflineJudge()
    results = []
    for case in cases:
        results += evaluate_case(case, judge)
    write_reports(results, args.out)

    passed = sum(result.passed for result in results)
    print(f"{len(results)} responses: {passed} passed, {len(results) - passed} failed")
    print(f"Reports written to {args.out}")
    return 0


def parse_args():
    parser = argparse.ArgumentParser(prog="disk_eval")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="check every case and write the reports")
    run.add_argument("cases", help="folder of JSON case files")
    run.add_argument("--out", default="reports", help="folder for the reports")
    return parser.parse_args()
