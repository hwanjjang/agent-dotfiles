import unittest

from scripts.paseo_builder_quota import select


def report(source, **windows):
    return {"sourceId": source, "report": {"status": "available", "windows": [
        {"id": name, "remainingPct": score} for name, score in windows.items()
    ]}}


class BuilderQuotaTest(unittest.TestCase):
    def test_scoped_windows_and_ties(self):
        reports = [
            report("claude", weekly=80, weekly_model_opus=60, weekly_model_fable=1),
            report("codex", weekly=60),
            report("antigravity", **{"gemini-weekly": 70, "gemini-5h": 60, "3p-5h": 1}),
        ]
        self.assertEqual(select(reports)["remainingPct"], dict(opus=60, sol=60, neon=60))
        for excluded, expected in [((), "opus"), (["opus"], "sol"), (["sol", "opus"], "neon")]:
            self.assertEqual(select(reports, excluded)["builder"], expected)

    def test_highest_score_and_missing_fallback(self):
        rows = [report("claude", weekly=80), report("codex", weekly=85)]
        self.assertEqual(select(rows)["builder"], "sol")
        self.assertEqual(select([report("codex", weekly=0)])["reason"], "Neon quota unknown")
        self.assertIsNone(select([report("antigravity", **{"gemini-weekly": 0})])["builder"])

    def test_ambiguous_accounts_and_unavailable_sources(self):
        accounts = [report("codex", weekly=90), report("codex", weekly=10)]
        self.assertIsNone(select(accounts)["remainingPct"]["sol"])
        accounts[0]["defaultEnabled"] = False
        self.assertEqual(select(accounts)["remainingPct"]["sol"], 10)
        accounts[1]["report"]["status"] = "unavailable"
        self.assertIsNone(select(accounts)["remainingPct"]["sol"])
