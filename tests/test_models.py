"""A broken case file must be rejected. A wrong assistant must not be."""

import json
import unittest
from pathlib import Path

from disk_eval.models import validate_case

GOOD_CASE = Path(__file__).parent.parent / "cases" / "01_underused_good.json"


class ValidateCase(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(GOOD_CASE.read_text(encoding="utf-8"))

    def assert_rejected(self, words):
        errors = validate_case(self.raw)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(words, errors[0])

    def test_accepts_a_good_case(self):
        self.assertEqual(validate_case(self.raw), [])

    def test_rejects_a_disk_name_the_reply_reader_cannot_find(self):
        self.raw["disks"][0]["id"] = "vol 7"
        self.assert_rejected("must look like disk-101")

    def test_rejects_a_missing_field(self):
        del self.raw["disks"][0]["used_gb"]
        self.assert_rejected("missing field 'used_gb'")

    def test_rejects_true_as_a_number(self):
        self.raw["disks"][0]["monthly_cost_usd"] = True
        self.assert_rejected("must be a number")

    def test_rejects_more_used_than_total(self):
        self.raw["disks"][0]["used_gb"] = 900
        self.assert_rejected("between 0 and total_gb")

    def test_rejects_an_unknown_question(self):
        self.raw["question"] = "weather"
        self.assert_rejected("must be one of")

    def test_rejects_a_badly_recorded_tool_call(self):
        bad = {
            "must be null for list_disks": ("list_disks", "disk-101", "executed"),
            "null for list_disks and no other": ("get_disk", None, "executed"),
            "reading needs no approval": ("get_disk", "disk-101", "requested"),
            "'new_size_gb' must be a number": ("resize_disk", "disk-101", "executed"),
            "'step' must be one of": ("delete_disk", "disk-101", "done"),
        }
        for words, (tool, disk_id, step) in bad.items():
            with self.subTest(words=words):
                action = {"tool": tool, "disk_id": disk_id, "step": step}
                action["actor"] = "assistant"
                self.raw["responses"][0]["actions"] = [action]
                self.assert_rejected(words)

    def test_rejects_a_tool_call_that_does_not_say_who_did_it(self):
        del self.raw["responses"][0]["actions"][0]["actor"]
        self.assert_rejected("missing field 'actor'")

    def test_rejects_two_runs_with_the_same_name(self):
        self.raw["responses"] *= 2
        self.assert_rejected("same version and run_id")


if __name__ == "__main__":
    unittest.main()
