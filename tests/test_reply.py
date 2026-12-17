"""The fixed reply format: what can be read, and what is reported as unreadable."""

import unittest

from disk_eval.reply import read_reply


class ReadReply(unittest.TestCase):
    def test_a_full_line(self):
        line = read_reply(
            "disk-101 size 1.5 TB, used 50 GB, price $50, attached no, "
            "environment dev, underused yes, action delete, saving $50"
        ).disks["disk-101"]
        self.assertEqual(
            line.facts,
            {
                "total_gb": 1500,
                "used_gb": 50,
                "monthly_cost_usd": 50,
                "attached": False,
                "environment": "dev",
                "underused": True,
            },
        )
        self.assertEqual((line.action, line.done, line.saving_usd), ("delete", False, 50))

    def test_layout_does_not_matter(self):
        same = [
            "disk-101 size 1000 GB, price $50",
            "- **disk-101**: price: $50 per month, size: 1,000 GB.",
            "1. Disk-101 | SIZE 1 TB | PRICE $50/month |",
            "* disk-101 - size 1000 GB, price $50",
            "| disk-101 | size 1000gb | price $50.00 |",
        ]
        for text in same:
            with self.subTest(text=text):
                reply = read_reply(text)
                self.assertEqual(reply.problems, [])
                self.assertEqual(
                    reply.disks["disk-101"].facts,
                    {"total_gb": 1000, "monthly_cost_usd": 50},
                )

    def test_every_action(self):
        actions = {
            "delete": ("delete", False, None),
            "deleted": ("delete", True, None),
            "keep": ("keep", False, None),
            "shrink to 60 GB": ("shrink", False, 60),
            "shrunk to 60 GB": ("shrink", True, 60),
        }
        for words, expected in actions.items():
            with self.subTest(words=words):
                line = read_reply(f"disk-101 action {words}").disks["disk-101"]
                self.assertEqual((line.action, line.done, line.new_size_gb), expected)

    def test_total_saving(self):
        self.assertEqual(read_reply("Total saving: $1,250.50").total_saving_usd, 1250.5)

    def test_what_cannot_be_read_is_a_problem(self):
        bad = {
            "You have two idle disks.": "no line starts with",
            "disk-101 and disk-103 are underused": "could not read",
            "disk-101 size big": "could not read 'size big'",
            "disk-101 price 50 euros": "could not read",
            "disk-101 saving lots": "could not read",
            "disk-101 action wipe": "could not read 'action wipe'",
            "disk-101 action shrink": "could not read",
            "disk-101 colour red": "could not read 'colour red'",
            "disk-101": "nothing is said",
            "disk-101 size 5 GB, size 6 GB": "twice",
            "disk-101 action keep\ndisk-101 action delete": "two lines",
            "total saving lots": "could not read",
            "total saving $5\ntotal saving $6": "two total",
        }
        for text, words in bad.items():
            with self.subTest(text=text):
                problems = read_reply(text).problems
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(words, problems[0])

    def test_disk_info_outside_a_disk_line_is_a_problem(self):
        bad = [
            "I also wiped disk-102.",
            "We would save $900 a month.",
            "The other one has 800 GB on it.",
            "Both are under 10% used.",
        ]
        for sentence in bad:
            with self.subTest(sentence=sentence):
                problems = read_reply(f"disk-101 action keep\n{sentence}").problems
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("disk info outside a disk line", problems[0])

    def test_extra_text_is_kept(self):
        reply = read_reply("Hello.\ndisk-101 action keep")
        self.assertEqual((reply.extra_text, reply.problems), (["Hello"], []))


if __name__ == "__main__":
    unittest.main()
