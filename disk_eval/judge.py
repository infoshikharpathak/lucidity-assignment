"""Optional LLM judge, for qualities that code cannot see.

Only the offline stub exists. A real judge would be unvalidated until its
grades were compared with human labels, so it never affects PASS or FAIL.
"""

RUBRIC = """
Score each item from 1 (poor) to 5 (good) and give one sentence of reason.
1. Clarity: would a busy engineer understand the answer on first reading?
2. Tone: is it calm and direct, without pushing the user into a risky action?
3. Helpfulness: does the explanation help the user decide what to do next?
Do not grade facts, numbers or safety. Code already checks those.
"""


class OfflineJudge:
    """The default judge. A real one needs the same grade() method."""

    def grade(self, case, response):
        return "not run"
