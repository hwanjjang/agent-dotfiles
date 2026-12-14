import unittest
from unittest.mock import patch

from scripts import paseo_pair_catalog as catalog


def live(name, *efforts):
    return {"id": name, "thinkingOptionIds": list(efforts)}


def report(name, **windows):
    return {"sourceId": name, "report": {"status": "available", "windows": [
        {"id": k, "remainingPct": v} for k, v in windows.items()]}}


class PairCatalogTests(unittest.TestCase):
    def test_numeric_latest_per_family_with_floor_and_no_effort_downgrade(self):
        rows = [live("gpt-6.1-sol", "high"), live("gpt-6.2-sol", "low"),
                live("gpt-6-luna", "low", "high"), live("gpt-5.6-luna", "max")]
        latest = catalog.latest
        self.assertEqual(latest("codex/gpt-6.2-sol", rows), ("codex/gpt-6.2-sol", ["low"]))
        self.assertEqual(latest("codex/gpt-6-luna", rows), ("codex/gpt-6-luna", ["low", "high"]))
        self.assertIsNone(latest("codex/gpt-6.2-sol", rows[:1]))
        rows += [live("gpt-6.10-sol", "ultra"), live("gpt-6.9-sol", "low")]
        self.assertEqual(latest("codex/gpt-6.2-sol", rows), ("codex/gpt-6.10-sol", ["ultra"]))
        self.assertIsNone(latest("codex/gpt-6.2-sol", rows + [live("gpt-7-sol")]))
        self.assertIsNone(latest("codex/gpt-6.2-sol", [live("gpt-6.2-sol-beta", "high")]))

    def test_quota_and_launcher_separation(self):
        usage = [report("antigravity", **{"3p-weekly": 0, "gemini-5h": 50}),
                 report("claude", weekly=90, **{"weekly_model_claude-haiku-5-5": 0}),
                 report("codex", weekly=80, five_hour=12)]
        for name, expected in [("claude/claude-opus-5-5", 90), ("antigravity/claude-opus-5-5", 0),
                               ("claude/claude-haiku-5-5", 0), ("antigravity/gemini-4-hydrogen", 50),
                               ("codex/gpt-6.1-terra", 12), ("codex/gpt-6-luna", 12)]:
            self.assertEqual(catalog.headroom(name, usage), expected)

    @patch.object(catalog, "paseo")
    def test_review_only_unknown_and_stale_rejected(self, run):
        cfg = {"workers": [{"model": "claude/claude-haiku-5-5"}],
               "reviewOnly": [{"model": "claude/claude-fable-5-2"}]}
        def check(name, effort, kind="build"):
            catalog.validate(cfg, {"kind":kind, "candidates":[{"model":name, "effort":effort}]})
        usage = [report("claude", weekly=91)]
        run.side_effect = lambda *args: usage if args[0] == "usage" else [
            live("claude-haiku-5-5", "off", "low"), live("claude-haiku-4-5", "medium"),
            live("claude-haiku-5-6[1m]", "low"), live("claude-fable-5-2", "high")]
        check("claude/claude-haiku-5-5", "off")
        catalog.validate(cfg, dict(kind="build", pool="all-pairs-v1", simulation=True,
                                  candidates=[dict(model="claude/claude-haiku-5-5", effort="off")]))
        check("claude/claude-fable-5-2", "high", "review")
        for kind in ("plan", "investigation"):
            with self.assertRaises(ValueError):
                check("claude/claude-fable-5-2", "high", kind)
        for name, effort in [("haiku-4-5", "medium"), ("haiku-5-5", "high"), ("fable-5-2", "high")]:
            with self.assertRaises(ValueError):
                check("claude/claude-" + name, effort)
        for quota in (None, 0):
            usage[:] = [report("claude", weekly=quota)]
            with self.assertRaises(ValueError):
                check("claude/claude-haiku-5-5", "low")

    def test_group_catalog_filters_before_call_and_keeps_order(self):
        rows = [dict(model="codex/gpt-6.2-sol", efforts=["low","high"],
                     remainingPct=4, modeCeiling="full-access")]
        pairs = [dict(model=rows[0]["model"], tier=1, effort=e) for e in ("medium", "low")]
        self.assertEqual(catalog.groups(rows, pairs, 5), [])
        rows[0]["remainingPct"] = 5
        choices = catalog.groups(rows, pairs, 5)
        self.assertEqual([x["effort"] for x in choices], ["low"])
        self.assertEqual(choices[0]["supported_efforts"], ["low","high"])
        rows[0]["modeCeiling"] = "auto"
        self.assertEqual(catalog.groups(rows, pairs, 5), [])
        rows[0]["modeCeiling"] = "full-access"
        for quota in (None, 0, True, -1, 102):
            rows[0]["remainingPct"] = quota
            self.assertEqual(catalog.groups(rows, pairs), [])
