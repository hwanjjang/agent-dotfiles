import json
import unittest
from unittest.mock import patch

from scripts.paseo_builder_quota import main, select


def report(source, **windows):
    return {"sourceId": source, "report": {"status": "available", "windows": [
        {"id": name, "remainingPct": score} for name, score in windows.items()
    ]}}


class BuilderQuotaTest(unittest.TestCase):
    def test_scoped_windows_and_ties(self):
        reports = [
            report("claude", weekly=80, weekly_model_sonnet=60, weekly_model_opus=60, weekly_model_fable=1),
            report("codex", weekly=60),
            report("antigravity", **{"gemini-weekly": 70, "gemini-5h": 60, "3p-5h": 60}),
        ]
        order = ["sonnet", "agy-sonnet", "sol", "neon", "opus"]
        self.assertEqual(select(reports)["remainingPct"], dict.fromkeys(order, 60))
        for index, expected in enumerate(order):
            self.assertEqual(select(reports, order[:index])["builder"], expected)
        self.assertIsNone(select(reports, order)["builder"])

    def test_claude_sonnet_window_names(self):
        for window in ("weekly_sonnet", "weekly_model_sonnet_5_6", "weekly_model_sonnet_5_5",
                       "weekly_model_claude-sonnet-5-5"):
            with self.subTest(window=window):
                rows = [report("claude", five_hour=75, weekly=90, **{window: 40})]
                self.assertEqual(select(rows)["remainingPct"]["sonnet"], 40)

    def test_opus_can_win_without_consuming_sonnet_or_fable_windows(self):
        for window in ("weekly_opus", "weekly_model_opus_5_6", "weekly_model_opus", "weekly_model_opus_5_5",
                       "weekly_model_claude-opus-5-5"):
            with self.subTest(window=window):
                rows = [report("claude", five_hour=75, weekly=90, weekly_model_sonnet=0,
                               weekly_model_fable=0, **{window: 40})]
                self.assertEqual(select(rows)["remainingPct"]["opus"], 40)
                self.assertEqual(select(rows)["builder"], "opus")
                self.assertNotIn("opus", select(rows, ["opus"])["remainingPct"])

    def test_opus_obeys_shared_and_specific_limits(self):
        rows = [report("claude", weekly=80, weekly_model_opus=0)]
        self.assertEqual(select(rows)["remainingPct"]["opus"], 0)
        self.assertEqual(select(rows)["remainingPct"]["sonnet"], 80)
        for window in ("weekly", "five_hour"):
            rows = [report("claude", weekly_model_opus=90, **{window: 0})]
            self.assertEqual(select(rows)["remainingPct"]["opus"], 0)
        self.assertEqual(select([report("claude", weekly=70)])["remainingPct"]["opus"], 70)

    def test_antigravity_pools_are_independent(self):
        for third_party, gemini, expected in [(0, 65, "neon"), (80, 0, "agy-sonnet")]:
            rows = [report("antigravity", **{
                "3p-weekly": 75, "3p-5h": third_party, "gemini-weekly": gemini,
            })]
            self.assertEqual(select(rows)["builder"], expected)
            self.assertEqual(select(rows)["remainingPct"]["agy-sonnet"], min(75, third_party))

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

    def test_global_codex_windows_block_assignment(self):
        for limit in ("86400s", "individual_limit"):
            rows = [report("codex", weekly=90, **{limit: 0}), report("claude", weekly=50)]
            self.assertEqual(select(rows)["builder"], "sonnet")

    def test_exhausted_window_wins_over_unknown(self):
        rows = [report("antigravity", **{"gemini-5h": 0, "gemini-weekly": None})]
        self.assertEqual(select(rows)["remainingPct"]["neon"], 0)
        self.assertIsNone(select(rows)["builder"])

    def test_cli_exclusions(self):
        args = ["selector"]
        for key in ("sonnet", "agy-sonnet", "sol", "neon", "opus"):
            args.extend(["--exclude", key])
        with patch("scripts.paseo_builder_quota.subprocess.run") as run:
            run.return_value.stdout = "[]"
            with patch("sys.argv", args), patch("builtins.print") as output:
                self.assertEqual(main(), 1)
                self.assertIsNone(json.loads(output.call_args[0][0])["builder"])
            with patch("sys.argv", ["selector", "--exclude", "unknown"]), patch("sys.stderr"):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
            run.assert_called_once()

    def test_probe_uses_selected_daemon(self):
        for flag, value in [("--home", "/example/daemon"), ("--host", "localhost:6768")]:
            with patch("sys.argv", ["selector", flag, value]), patch(
                "scripts.paseo_builder_quota.subprocess.run"
            ) as run, patch("builtins.print"):
                run.return_value.stdout = "[]"
                self.assertEqual(main(), 0)
                self.assertEqual(run.call_args[0][0], [
                    "paseo", "usage", "ls", "--refresh", "--json", flag, value
                ])
