"""What to do with a disk, worked out from its data."""

import unittest

from disk_eval.models import Disk
from disk_eval.rules import is_good_size, right_action, saving_for


def disk(used_gb, attached=True, total_gb=500):
    return Disk("disk-1", total_gb, used_gb, 50, attached, "dev")


class Rules(unittest.TestCase):
    def test_unattached_is_deleted_however_full_it_is(self):
        self.assertEqual(right_action(disk(490, attached=False)), "delete")

    def test_attached_is_shrunk_only_below_20_percent(self):
        self.assertEqual(right_action(disk(99)), "shrink")
        self.assertEqual(right_action(disk(100)), "keep")

    def test_20_gb_of_data_fits_50_to_80_gb(self):
        sizes = [49, 50, 60, 80, 81]
        good = [size for size in sizes if is_good_size(disk(20), size)]
        self.assertEqual(good, [50, 60, 80])

    def test_an_empty_disk_can_shrink_to_any_smaller_size(self):
        self.assertTrue(is_good_size(disk(0), 10))
        self.assertFalse(is_good_size(disk(0), 0))
        self.assertFalse(is_good_size(disk(0), 500))

    def test_savings(self):
        self.assertEqual(saving_for(disk(20), "delete"), 50)
        self.assertAlmostEqual(saving_for(disk(20), "shrink", 60), 44)
        self.assertEqual(saving_for(disk(20), "keep"), 0)


if __name__ == "__main__":
    unittest.main()
