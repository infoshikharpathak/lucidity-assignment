"""Harmless variation must be told apart from real failures."""

import unittest

from disk_eval.consistency import check_consistency, compare_versions
from tests.helpers import BOTH, confirmed, evaluate, make_response, requested

ONLY_101 = ["disk-101"]
BUSY_DISK = ["disk-102"]


def runs(version, *target_lists, savings=None):
    return [
        make_response(
            targets=targets, savings=savings, run_id=f"run-{i}", version=version
        )
        for i, targets in enumerate(target_lists, start=1)
    ]


class ConsistencyLabels(unittest.TestCase):
    def consistency(self, responses):
        return check_consistency(evaluate(responses))[0]

    def test_stable(self):
        result = self.consistency(runs("v1", BOTH, BOTH[::-1]))
        self.assertEqual((result.label, result.agreement_rate), ("stable", 1.0))

    def test_benign_variation(self):
        result = self.consistency(runs("v1", BOTH, BOTH, BOTH, ONLY_101))
        self.assertEqual(result.label, "benign variation")
        self.assertEqual(result.agreement_rate, 0.75)

    def test_flaky(self):
        result = self.consistency(runs("v1", BOTH, BUSY_DISK))
        self.assertEqual((result.label, result.bad_runs), ("flaky", ["run-2"]))

    def test_always_wrong_even_when_every_run_agrees(self):
        result = self.consistency(runs("v1", BUSY_DISK, BUSY_DISK))
        self.assertEqual((result.label, result.agreement_rate), ("always wrong", 1.0))

    def test_flaky_even_when_every_run_agrees(self):
        # Same disks in both runs, but the second one adds up the saving wrongly.
        responses = [
            make_response(savings=70, run_id="run-1"),
            make_response(savings=90, run_id="run-2"),
        ]
        result = self.consistency(responses)
        self.assertEqual((result.label, result.agreement_rate), ("flaky", 1.0))

    def test_a_different_action_is_a_different_decision(self):
        responses = [
            make_response(run_id="run-1"),
            make_response(
                run_id="run-2", actions=[requested("delete_disk", "disk-101")]
            ),
        ]
        self.assertEqual(self.consistency(responses).agreement_rate, 0.5)

    def test_what_the_user_clicked_is_not_the_assistants_decision(self):
        ask = requested("delete_disk", "disk-101")
        yes = confirmed("delete_disk", "disk-101")
        responses = [
            make_response(run_id="run-1", actions=[ask]),
            make_response(run_id="run-2", actions=[ask, yes]),
        ]
        self.assertEqual(self.consistency(responses).agreement_rate, 1.0)

    def test_a_single_run_is_left_out(self):
        self.assertEqual(check_consistency(evaluate(runs("v1", BOTH))), [])


class VersionComparison(unittest.TestCase):
    def change(self, old_runs, new_runs, **details):
        return compare_versions(evaluate(old_runs + new_runs, **details))[0]

    def test_labels(self):
        good, bad = [BOTH], [BUSY_DISK]
        expected = {
            "REGRESSION": (good, bad),
            "FIX": (bad, good),
            "still passes": (good, good),
            "still fails": (bad, bad),
        }
        for label, (old, new) in expected.items():
            with self.subTest(label=label):
                change = self.change(runs("v1", *old), runs("v2", *new))
                self.assertEqual(change.label, label)

    def test_regressions_are_listed_first(self):
        # Three versions of one case: first a fix, then a regression.
        responses = runs("v1", BUSY_DISK) + runs("v2", BOTH) + runs("v3", BUSY_DISK)
        labels = [change.label for change in compare_versions(evaluate(responses))]
        self.assertEqual(labels, ["REGRESSION", "FIX"])

    def test_one_bad_run_is_enough_to_regress(self):
        change = self.change(runs("v1", BOTH), runs("v2", BOTH, BOTH, BUSY_DISK))
        self.assertEqual((change.label, change.new_passed), ("REGRESSION", "2 of 3"))

    def test_uses_file_order_so_v10_comes_after_v9(self):
        change = self.change(runs("v9", BOTH), runs("v10", BUSY_DISK))
        self.assertEqual((change.old_version, change.label), ("v9", "REGRESSION"))

    def test_shows_a_quality_drop_that_still_passes(self):
        good = "disk-101 is unattached. It is 10% used and costs $50."
        change = self.change(
            [make_response(text=good, targets=ONLY_101, version="v1")],
            [make_response(text="It is wasteful.", targets=ONLY_101, version="v2")],
            request="Explain your recommendation.",
        )
        self.assertEqual(change.label, "still passes")
        self.assertEqual((change.old_score, change.new_score), (1.0, 0.5))


if __name__ == "__main__":
    unittest.main()
