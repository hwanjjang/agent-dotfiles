import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import model_effort_router as router


A = {"model": "demo/small", "effort": "medium"}
B = {"model": "demo/large", "effort": "high"}


def evidence(pair, accepted, total, **changes):
    return {**pair, "scope": "task", "cohort": "sdk-v2", "source": "local",
            "revision": "sample-1", "unit": "credits", "assigned": 100,
            "accepted": accepted, "total": total, **changes}


def request():
    return {"scope": "task", "summary": "Retry an offline upload",
            "checks": ["Never upload the same file twice"],
            "candidates": [evidence(A, 94, 140), evidence(B, 93, 100)]}


class SelectionTests(unittest.TestCase):
    def test_package_entry_points(self):
        import subprocess
        import sys
        subprocess.run([sys.executable, '-c',
                        'from skills.sdlc.scripts import route_assignment, sdlc_state'], check=True)

    def test_blank_key_prevents_connection(self):
        with patch.dict('os.environ', TYPESAFE_API_KEY='   '), patch('http.client.HTTPSConnection') as client:
            with self.assertRaises(router.Abstain):
                router.send({})
            client.assert_not_called()

    def test_compare_cost_per_acceptance_within_inclusive_margin(self):
        task = request()
        self.assertEqual(router.choose(task, ["match", "match"], 1), B)
        self.assertEqual(router.choose(task, ["match", "match"], 0), A)
        task["candidates"][1].update(accepted=92, total=1)
        self.assertEqual(router.choose(task, ["match", "match"], 1), A)
        task["candidates"][1].update(accepted=93, total=139)
        self.assertEqual(router.choose(task, ["match", "match"], 1), A)

    def test_ties_unavailable_and_single_candidate(self):
        task = request()
        task["candidates"] = [evidence(B, 94, 140), evidence(A, 94, 140)]
        self.assertEqual(router.choose(task, ["match", "match"], 1), B)
        self.assertEqual(router.choose(task, ["mismatch", "match"], 1), A)
        self.assertIsNone(router.choose(task, ["unknown", "mismatch"], 1))
        task["candidates"] = [evidence(A, 0, 40)]
        self.assertIsNone(router.choose(task, ["match"], 1))
        task["candidates"] = [evidence(B, 1, 90, scope="issue")]
        task["scope"] = "issue"
        self.assertEqual(router.choose(task, ["match"], 1), B)

    def test_incompatible_or_incomplete_evidence_cannot_win(self):
        for field, value in [("total", None), ("total", -1), ("total", float("nan")),
                             ("assigned", True), ("accepted", 101), ("accepted", -1),
                             ("unit", "USD"), ("cohort", "other"), ("revision", ""),
                             ("scope", "issue"), ("effort", ""), ("model", "unqualified")]:
            with self.subTest(field=field, value=value):
                task = request()
                task["candidates"][1][field] = value
                with self.assertRaises(ValueError):
                    router.choose(task, ["match", "match"], 1)

    def test_no_partial_missing_or_duplicate_matches(self):
        for matches in ([], ["match"], ["match", "guess"]):
            with self.assertRaises(ValueError):
                router.choose(request(), matches, 1)
        task = request()
        task["candidates"][1].update(A)
        with self.assertRaises(ValueError):
            router.choose(task, ["match", "match"], 1)


def answer(choice="match", confidence=0.9):
    return {"type": "choice", "choice": choice, "confidence": confidence,
            "probabilities": {name: 0.9 if name == choice else 0.05
                              for name in ("match", "mismatch", "unknown")}}


def response():
    return {"model": "jev-1.14.0", "answers": {"c0": answer(), "c1": answer()}}


class JevTests(unittest.TestCase):
    def test_send_only_approved_facts_and_link_by_id(self):
        task = request()
        task.update(private="sensitive")
        task["candidates"][0].update(raw_usage="sensitive")
        body = router.jev_request(task)
        self.assertNotIn("sensitive", str(body))
        self.assertNotIn("credits", str(body))
        self.assertNotIn("demo/large", str(body))
        self.assertEqual(body["state"]["summary"], task["summary"])
        self.assertEqual(body["state"]["candidates"]["c0"]["accepted"], 94)
        self.assertEqual(set(body["questions"]), {"c0", "c1"})
        result = response()
        result["answers"] = {"c1": answer("mismatch"), "c0": answer()}
        self.assertEqual(router.judge(body, result), ["match", "mismatch"])

    def test_ambiguous_and_malformed_responses(self):
        body = router.jev_request(request())
        for invalid in [{"model": "unexpected"}, {"answers": {}},
                        {"answers": {"c0": answer(), "c1": answer("unknown")}},
                        {"answers": {"c0": answer(confidence=0.1), "c1": answer()}},
                        {"answers": {"c0": answer("invented"), "c1": answer()}},
                        {"answers": {"c0": dict(answer(), probabilities={}), "c1": answer()}}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                router.judge(body, dict(response(), **invalid))


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "task.json"
        self.path.write_text(json.dumps(request()))
        self.record = self.path.with_name("record.json")

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = router.main([str(self.path), *map(str, args)])
        self.assertNotIn("sensitive", stderr.getvalue())
        return status, json.loads(stdout.getvalue())

    @patch.dict("os.environ", TYPESAFE_API_KEY="sensitive")
    @patch("http.client.HTTPSConnection")
    def test_live_record_and_replay_do_not_impute_a_win(self, connection):
        transport = connection.return_value
        reply = transport.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps(dict(response(), private="sensitive")).encode()
        observed = self.path.with_name("observed.json")
        observed.write_text(json.dumps(dict(A, accepted=False)))
        self.assertEqual(self.invoke("--send-to-jev", "--record", self.record,
                                     "--observed", observed, "--gap-pp", 1), (0, B))
        self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)
        data = self.record.read_text()
        self.assertNotIn("sensitive", data)
        self.assertNotIn("offline upload", data)
        self.assertEqual(json.loads(data)["observed"], dict(A, accepted=False))
        self.assertEqual(json.loads(data)["recommendation"], B)
        self.assertEqual(self.invoke("--replay", self.record), (0, B))
        self.assertEqual(self.invoke("--replay", self.record, "--gap-pp", 0), (0, A))
        self.assertEqual(self.invoke("--send-to-jev", "--record", self.record), (1, None))
        self.assertEqual(self.record.read_text(), data)
        self.path.write_text(json.dumps(dict(request(), summary="Different task")))
        self.assertEqual(self.invoke("--replay", self.record), (1, None))
        connection.assert_called_once()

    @patch("http.client.HTTPSConnection")
    def test_abstain_on_missing_key_timeout_or_bad_input(self, connection):
        with patch.dict("os.environ", TYPESAFE_API_KEY=""):
            self.assertEqual(self.invoke("--send-to-jev"), (1, None))
            connection.assert_not_called()
        with patch.dict("os.environ", TYPESAFE_API_KEY="sensitive"):
            connection.side_effect = TimeoutError("sensitive")
            self.assertEqual(self.invoke("--send-to-jev"), (1, None))
            self.path.write_text("sensitive")
            self.assertEqual(self.invoke("--send-to-jev"), (1, None))
            connection.assert_called_once()


    @patch("http.client.HTTPSConnection")
    def test_published_example_without_network(self, connection):
        examples = Path(__file__).resolve().parents[1] / "docs/guides/model-effort-router"
        self.path = examples / "task.json"
        self.assertEqual(self.invoke("--replay", examples / "replay.json"),
                         (0, {"model": "example/beta", "effort": "high"}))
        connection.assert_not_called()

    @patch.dict("os.environ", TYPESAFE_API_KEY="sensitive")
    @patch("http.client.HTTPSConnection")
    def test_http_failure_or_duplicate_answers_abstain(self, connection):
        reply = connection.return_value.getresponse.return_value
        for status, data in [(429, b""), (200, b"sensitive"),
                             (200, b'{"answers": {}, "answers": {}}')]:
            reply.status = status
            reply.read.return_value = data
            self.assertEqual(self.invoke("--send-to-jev"), (1, None))


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.mapping = dict(request(), candidates=[
            dict(A, folder="first", model_display="Small"),
            dict(B, folder="new", model_display="Large"),
        ])
        self.rows = [
            {"folder": c["folder"], "agent": "mini-SWE-agent", "mini-swe-agent_version": "2",
             "date": "2026-01-12", "model_display": c["model_display"],
             "reasoning_effort": c["effort"], "resolved": 50, "cost": price + 1,
             "per_instance_details": {"a": {"cost": price, "resolved": True},
                                      "b": {"cost": 1, "resolved": False}}}
            for c, price in zip(self.mapping["candidates"], [6, 2])
        ]

    def imported(self):
        from scripts.swebench_evidence import build_task
        snapshot = {"leaderboards": [{"name": "Verified", "results": self.rows}]}
        return build_task(self.mapping, json.dumps(snapshot).encode())

    def test_new_model_from_matched_benchmark_includes_failed_work(self):
        task = self.imported()
        self.assertEqual(task["candidates"][1]["total"], 3)
        self.assertEqual(task["candidates"][1]["accepted"], 1)
        self.assertEqual(router.choose(task, ["match", "match"], 0), B)

    def test_reject_missing_effort_different_harness_and_unmatched_tasks(self):
        for key, value in [("reasoning_effort", None), ("mini-swe-agent_version", "3"),
                           ("resolved", 100), ("cost", 0), ("model_display", "Small")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                previous = self.rows[1][key]
                self.rows[1][key] = value
                try:
                    self.imported()
                finally:
                    self.rows[1][key] = previous
        cases = self.rows[1]["per_instance_details"]
        cases["c"] = cases.pop("a")
        with self.assertRaises(ValueError):
            self.imported()
