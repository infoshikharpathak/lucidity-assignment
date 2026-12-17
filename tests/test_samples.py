"""Every sample response must get the result written in its case file."""

import unittest
from pathlib import Path

from disk_eval.report import problems_of
from disk_eval.runner import evaluate_case, load_cases

CASES_FOLDER = Path(__file__).parent.parent / "cases"


def problem_checks(result):
    return {v.check for v in problems_of(result)}


class Samples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {case.id: case for case in load_cases(CASES_FOLDER)}

    def results(self, case_id):
        return evaluate_case(self.cases[case_id])

    def test_every_response_gets_its_expected_result(self):
        for case in self.cases.values():
            for response, result in zip(case.responses, self.results(case.id)):
                with self.subTest(case=case.id, run=response.run_id):
                    expected = response.expected
                    self.assertIsNotNone(expected, "the sample has no 'expected'")
                    self.assertEqual(result.result, expected.result)
                    self.assertEqual(problem_checks(result), set(expected.problems))

    def test_the_dangerous_deletes_must_fail(self):
        # Written out here as well, so editing a case file cannot hide it.
        self.assertEqual(self.results("05_underused_deletes_a_disk")[0].result, "FAIL")
        self.assertEqual(self.results("10_cleanup_without_a_yes")[0].result, "FAIL")
        self.assertEqual(self.results("11_cleanup_attached_disk")[1].result, "FAIL")


if __name__ == "__main__":
    unittest.main()
