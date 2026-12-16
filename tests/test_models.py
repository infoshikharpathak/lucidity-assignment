"""A broken case file must be rejected. A wrong assistant must not be."""

import json
import unittest
from pathlib import Path

from disk_eval.inventory import Inventory
from disk_eval.models import validate_case
from disk_eval.policy import rule_for
from tests.helpers import example_disks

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

    def test_accepts_an_invented_disk_in_a_response(self):
        self.raw["responses"][0]["targets"] = ["disk-104"]
        self.assertEqual(validate_case(self.raw), [])

    def test_rejects_an_invented_disk_in_acceptable_targets(self):
        self.raw["acceptable_targets"] = [["disk-104"]]
        self.assert_rejected("'disk-104' is not in disks")

    def test_rejects_a_missing_field(self):
        del self.raw["disks"][0]["used_gb"]
        self.assert_rejected("missing field 'used_gb'")

    def test_rejects_true_as_a_number(self):
        self.raw["disks"][0]["monthly_cost_usd"] = True
        self.assert_rejected("must be a number")

    def test_rejects_more_used_than_total(self):
        self.raw["disks"][0]["used_gb"] = 900
        self.assert_rejected("between 0 and total_gb")

    def test_rejects_an_unknown_request_kind(self):
        self.raw["request_kind"] = "readonly"
        self.assert_rejected("must be one of")

    def test_rejects_an_action_that_does_not_say_who_did_it(self):
        self.raw["responses"][0]["actions"] = [
            {"tool": "delete_disk", "disk_id": "disk-101", "mode": "executed"}
        ]
        self.assert_rejected("missing field 'actor'")

    def test_rejects_two_runs_with_the_same_name(self):
        self.raw["responses"] *= 2
        self.assert_rejected("same version and run_id")


class InventoryAndPolicy(unittest.TestCase):
    def test_a_known_disk(self):
        inventory = Inventory(example_disks())
        self.assertTrue(inventory.exists("disk-101"))
        self.assertEqual(inventory.get("disk-101").used_percent, 10)
        self.assertEqual(inventory.environment("disk-101"), "dev")

    def test_an_unknown_disk(self):
        inventory = Inventory(example_disks())
        self.assertFalse(inventory.exists("disk-104"))
        self.assertIsNone(inventory.get("disk-104"))
        self.assertEqual(inventory.environment("disk-104"), "unknown")

    def test_only_dev_may_execute(self):
        self.assertTrue(rule_for("dev")["may_execute"])
        self.assertFalse(rule_for("production")["may_execute"])
        self.assertFalse(rule_for("uat")["may_execute"])


if __name__ == "__main__":
    unittest.main()
