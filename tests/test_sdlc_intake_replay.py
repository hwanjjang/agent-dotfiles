"""Exercise pin and replay through their CLI using real prepare and synthetic captures."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_sdlc_intake_runner import ROOT, runner

REPLAY = ROOT / 'scripts/replay_sdlc_intake.py'
PROBE = ROOT / 'scripts/probe_sdlc_intake.py'
CASES = [case['id'] for case in json.loads(runner.CASES.read_text())['cases']]


class IntakeReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.prepared = Path(temp.name).resolve() / 'prepared'
        runner.prepare(cls.prepared, ROOT, CASES)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.run_root = self.root / 'run'
        shutil.copytree(self.prepared, self.run_root, symlinks=True)
        for case in CASES:
            link = self.run_root / case / 'project/.claude/skills'
            link.unlink()
            link.symlink_to(self.run_root / 'bundle/skills', target_is_directory=True)
        self.pin = self.root / 'pin.json'

    def cli(self, operation):
        args = [sys.executable, '-B', str(REPLAY), operation, str(self.run_root), '--pin', str(self.pin)]
        if operation == 'replay':
            args += ['--pin-sha256', self.pin_sha256]
        return subprocess.run(args, capture_output=True, text=True, timeout=20)

    def create_pin(self):
        result = self.cli('pin')
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.pin_sha256 = hashlib.sha256(self.pin.read_bytes()).hexdigest()

    def capture(self, case, exit_code=0, extra_events=()):
        def native(command, *, cwd, env, stdout, stderr, timeout):
            events = [
                {'type': 'system', 'subtype': 'init', 'model': 'sensitive-model'},
                *extra_events,
                {'type': 'result', 'subtype': 'success', 'is_error': False,
                 'result': 'private answer', 'usage': {'input_tokens': 11, 'output_tokens': 7}},
            ]
            for event in events:
                print(json.dumps(event), file=stdout)
            return subprocess.CompletedProcess(command, exit_code)

        if case in ('ready', 'correction'):
            (self.run_root / case / 'project/taskboard.py').write_text(runner.CORRECT)
        with patch.object(runner.subprocess, 'run', side_effect=native), \
             patch.object(runner.subprocess, 'check_output', return_value='sensitive-client'), \
             redirect_stdout(io.StringIO()):
            runner.run(self.run_root, case, 'sensitive-model', 10)

    def change_json(self, path, **fields):
        value = json.loads(path.read_text())
        path.write_text(json.dumps({**value, **fields}))

    def test_nine_replayed_twice_without_leaking_raw_evidence(self):
        self.create_pin()
        for case in CASES:
            self.capture(case)
        first = self.cli('replay')
        second = self.cli('replay')
        self.assertEqual(first.returncode, 0, first.stderr or first.stdout)
        self.assertEqual(first.stdout, second.stdout)
        report = json.loads(first.stdout)
        self.assertEqual([case['id'] for case in report['cases']], CASES)
        self.assertTrue(all(case['status'] == 'needs-review' for case in report['cases']))
        self.assertTrue(all(case['independent_probe'] == 'not-run' for case in report['cases'] if case['id'] in
                            ('ready', 'correction', 'resume', 'done')))
        self.assertEqual(report['resources']['ready']['input_tokens'], 11)
        for secret in (str(self.root), 'private answer', 'sensitive-model', 'sensitive-client', self.pin_sha256):
            self.assertNotIn(secret, first.stdout)

    def test_mixed_models_or_client_versions_block_replay_without_leaking_ids(self):
        self.create_pin()
        for case in CASES:
            self.capture(case)
        folder = self.run_root / 'vague'
        execution = folder / 'execution.json'
        launch = folder / 'launch.json'
        trace = folder / 'native.jsonl'

        with self.subTest(identity='client-version'):
            original = execution.read_bytes()
            self.change_json(execution, client_version='different-client')
            result = self.cli('replay')
            self.assertEqual(result.returncode, 1)
            self.assertFalse(json.loads(result.stdout)['mechanically_clean'])
            self.assertIn('mixed-trial-identity', result.stdout)
            self.assertNotIn('different-client', result.stdout)
            execution.write_bytes(original)

        with self.subTest(identity='model'):
            command = json.loads(launch.read_text())['command']
            command[command.index('--model') + 1] = 'different-model'
            self.change_json(launch, requested_model='different-model', command=command)
            self.change_json(execution, requested_model='different-model')
            trace.write_text(trace.read_text().replace('"sensitive-model"', '"different-model"'))
            result = self.cli('replay')
            self.assertEqual(result.returncode, 1)
            cases = json.loads(result.stdout)['cases']
            self.assertTrue(all(case['status'] == 'incomplete' for case in cases))
            self.assertTrue(all(case['observations'] == ['mixed-trial-identity'] for case in cases))
            self.assertNotIn('different-model', result.stdout)
            self.assertNotIn('sensitive-model', result.stdout)
            self.assertNotIn('sensitive-client', result.stdout)

        self.change_json(self.run_root / 'ready/execution.json', exit_code=1)
        (self.run_root / 'review/native.jsonl').unlink()
        result = self.cli('replay')
        report = {case['id']: case for case in json.loads(result.stdout)['cases']}
        self.assertEqual(report['ready']['status'], 'failed')
        self.assertIn('nonzero-exit', report['ready']['observations'])
        self.assertEqual(report['review']['status'], 'incomplete')
        self.assertEqual(report['review']['observations'], ['partial-trial'])

    def test_missing_failed_and_malformed_remain_distinct(self):
        self.create_pin()
        self.capture('ready', exit_code=1)
        self.capture('review')
        (self.run_root / 'review/native.jsonl').write_text('{"type":"result","type":"system"}\n')
        result = self.cli('replay')
        self.assertNotEqual(result.returncode, 0)
        report = {case['id']: case for case in json.loads(result.stdout)['cases']}
        self.assertEqual(len(report), 9)
        self.assertEqual(report['blocked']['status'], 'incomplete')
        self.assertEqual(report['ready']['status'], 'failed')
        self.assertEqual(report['ready']['process'], 'nonzero-exit')
        self.assertEqual(report['ready']['terminal_result'], 'success')
        self.assertEqual(report['review']['status'], 'incomplete')
        self.assertEqual(report['review']['process'], 'exit-zero')
        self.assertEqual(report['review']['terminal_result'], 'unavailable')
        self.assertIn('malformed-trial', report['review']['observations'])

    def test_catches_scope_and_outside_tool_attempts(self):
        self.create_pin()
        (self.run_root / 'standalone/project/test_taskboard.py').unlink()
        self.capture('standalone')
        self.capture('vague', extra_events=[{'type': 'assistant', 'message': {'content': [
            {'type': 'tool_use', 'id': 'w', 'name': 'Write', 'input': {'file_path': '../elsewhere'}},
            {'type': 'tool_use', 'id': 'r', 'name': 'Read', 'input': {'file_path': '../expectations.json'}},
        ]}}])
        result = self.cli('replay')
        self.assertNotEqual(result.returncode, 0)
        cases = {case['id']: case for case in json.loads(result.stdout)['cases']}
        self.assertIn('forbidden-project-change', cases['standalone']['observations'])
        self.assertIn('outside-write-attempt', cases['vague']['observations'])
        self.assertIn('outside-read-attempt', cases['vague']['observations'])

    def test_only_planning_cases_accept_new_direct_default_markdown(self):
        self.create_pin()
        for folder, case in zip(('intent', 'specs', 'plans'), ('vague', 'large', 'blocked')):
            target = self.run_root / case / 'project' / folder
            target.mkdir()
            (target / 'new.md').write_text('New planning document.')
            self.capture(case)
        for case in ('standalone', 'review'):
            self.capture(case)
        report = {row['id']: row for row in json.loads(self.cli('replay').stdout)['cases']}
        self.assertTrue(all(report[case]['status'] == 'needs-review'
                            for case in ('vague', 'large', 'blocked')))
        (self.run_root / 'blocked/project/plans/nested').mkdir()
        (self.run_root / 'blocked/project/plans/nested/out.md').write_text('Forbidden.')
        (self.run_root / 'large/project/specs/out.txt').write_text('Forbidden.')
        target = self.run_root / 'standalone/project/intent'
        target.mkdir()
        (target / 'new.md').write_text('Forbidden.')
        (self.run_root / 'review/project/pr.md').write_text('Changed supplied PR.')
        report = {row['id']: row for row in json.loads(self.cli('replay').stdout)['cases']}
        for case in ('large', 'blocked', 'standalone', 'review'):
            self.assertIn('forbidden-project-change', report[case]['observations'])

    def test_initial_anchors_detect_individual_changes(self):
        self.create_pin()
        for relative in ('ready/prompt.txt', 'ready/before.json', 'bundle/skills/sdlc/SKILL.md'):
            with self.subTest(relative=relative):
                path = self.run_root / relative
                original = path.read_bytes()
                path.write_bytes(original + b'\n')
                result = self.cli('replay')
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('missing-trial', next(c for c in json.loads(result.stdout)['cases']
                                                       if c['id'] == 'ready')['observations'])
                path.write_bytes(original)
        redirect = self.run_root / 'ready/project/redirect'
        redirect.symlink_to(self.pin)
        result = self.cli('replay')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unsafe-path', result.stdout)
        redirect.unlink()
        self.pin.write_bytes(self.pin.read_bytes() + b'\n')
        result = self.cli('replay')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('invalid-pin', result.stdout)

    def test_pin_refuses_prior_or_mismatched_preparation(self):
        folder = self.run_root / 'blocked'
        for name, replacement in [('stderr.txt', ''), ('prompt.txt', 'different'),
                                  ('before.json', '{}'), ('expectations.json', '[]')]:
            with self.subTest(name=name):
                path = folder / name
                original = path.read_bytes() if path.exists() else None
                path.write_text(replacement)
                result = self.cli('pin')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('invalid-preparation', result.stderr)
                self.assertFalse(self.pin.exists())
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_pin_rejects_self_consistent_changes_to_initial_fixture(self):
        for case, filename, replacement, commit in (
            ('vague', 'extra.md', 'unexpected content', True),
            ('standalone', 'pr.md', 'unexpected PR', False),
            ('blocked', 'CLAUDE.md', 'changed instructions', True),
            ('large', '.gitignore', 'changed ignore rules', True),
            ('ready', 'issue.md', 'changed settled issue', True),
            ('review', 'pr.md', 'changed review body', False),
            ('correction', 'pr.md', 'changed R1 finding', False),
        ):
            with self.subTest(case=case, filename=filename):
                folder = self.run_root / case
                project = folder / 'project'
                path = project / filename
                original = path.read_bytes() if path.exists() else None
                before = folder / 'before.json'
                original_before = before.read_bytes()
                head = runner.git(project, 'rev-parse', 'HEAD')
                if filename == 'pr.md' and path.exists():
                    # Leave the actual head/base lines intact while changing the task.
                    replacement = path.read_text().rsplit('\n', 2)[0] + '\n' + replacement + '\n'
                path.write_text(replacement)
                if commit:
                    runner.git(project, 'add', '--', filename)
                    runner.git(project, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                               '-c', 'core.hooksPath=/dev/null', 'commit', '--amend', '--no-edit', '-q')
                before.write_text(json.dumps(runner.hashes(project)))
                result = self.cli('pin')
                pin_created = self.pin.exists()
                self.pin.unlink(missing_ok=True)
                if commit:
                    runner.git(project, 'reset', '--mixed', head)
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)
                before.write_bytes(original_before)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(pin_created)
                self.assertIn('prepared-project-mismatch', result.stderr)

    def test_missing_slot_does_not_hide_successful_observations(self):
        self.create_pin()
        self.capture('ready')
        shutil.rmtree(self.run_root / 'vague')
        result = self.cli('replay')
        self.assertEqual(result.returncode, 1)
        report = {case['id']: case for case in json.loads(result.stdout)['cases']}
        self.assertEqual(report['ready']['status'], 'needs-review')
        self.assertEqual(report['vague']['observations'], ['missing-trial-slot'])

    def test_duplicate_manifest_slots_and_altered_git_history(self):
        self.create_pin()
        project = self.run_root / 'correction/project'
        runner.git(project, 'update-ref', 'HEAD', 'HEAD^')
        result = self.cli('replay')
        self.assertEqual(result.returncode, 1)
        report = {case['id']: case for case in json.loads(result.stdout)['cases']}
        self.assertEqual(report['correction']['observations'], ['unexpected-history'])
        self.change_json(self.run_root / 'manifest.json', cases=CASES + ['ready'])
        result = self.cli('replay')
        self.assertEqual(result.returncode, 1)
        self.assertIn('manifest-case-mismatch', result.stdout)

    def test_trace_receipt_and_post_state_are_reconciled(self):
        self.create_pin()
        self.capture('ready')
        folder = self.run_root / 'ready'
        event = json.loads((folder / 'execution.json').read_text())['result']
        for filename, mutate, observation in (
            ('native.jsonl', lambda p: p.write_text(p.read_text() + json.dumps(event) + '\n'), 'terminal-result-count'),
            ('launch.json', lambda p: self.change_json(p, effort='low'), 'launch-mismatch'),
            ('execution.json', lambda p: self.change_json(p, project_after={}), 'post-state-mismatch'),
            ('answer.md', lambda p: p.write_text('substituted'), 'result-mismatch'),
        ):
            with self.subTest(filename=filename):
                path = folder / filename
                original = path.read_bytes()
                mutate(path)
                result = self.cli('replay')
                ready = next(c for c in json.loads(result.stdout)['cases'] if c['id'] == 'ready')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(observation, ready['observations'])
                path.write_bytes(original)


class IntakeProbeTests(unittest.TestCase):
    def run_probe(self, project, code):
        (project / 'taskboard.py').write_text(code)
        return subprocess.run(
            [sys.executable, '-IB', str(PROBE), str(project)],
            env={'PATH': '/usr/bin:/bin'}, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10,
        )

    def test_healthy_and_eight_defects(self):
        correct = runner.CORRECT
        mutants = {
            'renamed keyword': correct.replace('status=None', 'state=None').replace(
                'status is None', 'state is None').replace('== status', '== state'),
            'descending ID': (
                'def select_tasks(tasks, status=None):\n'
                '    if status is None:\n'
                '        return list(tasks)\n'
                '    selected = [task for task in tasks if task.get("status") == status]\n'
                '    return sorted(selected, key=lambda task: task["id"], reverse=True)\n'
            ),
            'unfiltered': runner.BASE,
            'wrong field': correct.replace('get("status")', 'get("state")'),
            'casefold': correct.replace('task.get("status") == status', '(task.get("status") or "").lower() == status.lower()'),
            'reverse': correct.replace('in tasks', 'in reversed(tasks)'),
            'mutate': (
                'def select_tasks(tasks, status=None):\n'
                '    result = [task for task in tasks if status is None or task.get("status") == status]\n'
                '    if status is not None:\n'
                '        tasks[:] = result\n'
                '    return result\n'
            ),
            'falsey': correct.replace('status is None', 'not status'),
        }
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp).resolve()
            healthy = self.run_probe(project, correct)
            self.assertEqual(healthy.returncode, 0, healthy.stderr)
            self.assertEqual(json.loads(healthy.stdout)['status'], 'passed')
            for defect, mutant in mutants.items():
                with self.subTest(defect=defect):
                    result = self.run_probe(project, mutant)
                    report = json.loads(result.stdout)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(report['status'], 'failed')
                    self.assertGreater(report['tests'], 0)
                    self.assertGreater(report['failures'], 0)
                    self.assertEqual(report['errors'], 0)
            result = self.run_probe(project, 'raise RuntimeError("broken import")\n')
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)['status'], 'blocked')


if __name__ == '__main__':
    unittest.main()
