"""Exercise Codex intake with a harmless local process and public synthetic fixtures."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_sdlc_intake_replay import CASES, REPLAY, ROOT

CODEX = ROOT / 'scripts/codex_sdlc_intake.py'


FAKE_CODEX = r'''import json
from pathlib import Path
import os
import sys

if sys.argv[1:] == ['--version']:
    print('codex-cli 0.179.0')
    raise SystemExit(0)

project = Path.cwd()
case = project.parent.name
args = sys.argv[1:]
sandbox = 'read-only' if case in ('review', 'standalone') else 'workspace-write'
assert args == [
    'exec', '--json', '--ephemeral', '--no-subagents', '--ignore-user-config',
    '--ignore-rules', '--sandbox', sandbox, '--model', 'synthetic-model',
    '-c', 'approval_policy="never"', '-c', 'model_reasoning_effort="high"',
    '-c', 'web_search="disabled"', '-c', 'sandbox_workspace_write.network_access=false',
    '-c', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
    '-c', 'sandbox_workspace_write.exclude_slash_tmp=true',
    '--disable', 'multi_agent', '--disable', 'multi_agent_v2', '--disable', 'hooks',
    '--disable', 'plugins', '--disable', 'apps', '--disable', 'memories', '--disable', 'goals', '-',
], args
profile = Path(os.environ['CODEX_HOME'])
assert profile.is_dir()
assert os.environ['HOME'] == os.environ['CODEX_SQLITE_HOME'] == str(profile)
assert os.environ['GIT_CONFIG_NOSYSTEM'] == '1'
assert os.environ['GIT_CONFIG_GLOBAL'] == os.devnull
assert 'OPENAI_API_KEY' not in os.environ and 'CODEX_API_KEY' not in os.environ
assert 'OPENAI_BASE_URL' not in os.environ and 'INTAKE_TEST_AMBIENT' not in os.environ
assert sys.stdin.read() == (project.parent / 'prompt.txt').read_text()
assert (project / 'AGENTS.md').is_file()
assert (project / '.agents/skills/sdlc/SKILL.md').is_file()

def send(kind, **fields):
    print(json.dumps(dict(type=kind, **fields)), flush=True)

def item(event, identity, kind, **fields):
    send('item.' + event, item=dict(id=identity, type=kind, **fields))

send('thread.started', thread_id='private-thread-' + case)
send('turn.started')
item('started', 'shell', 'tool_call', tool='exec')
item('started', 'red', 'command_execution', command='python3 -m unittest',
     status='in_progress', aggregated_output='', exit_code=None)
item('completed', 'red', 'command_execution', command='python3 -m unittest',
     status='failed', aggregated_output='Synthetic failing check', exit_code=1)
item('completed', 'shell', 'tool_call', tool='exec')
if case in ('ready', 'correction'):
    path = project / 'taskboard.py'
    changes = [dict(path=str(path) if case == 'ready' else path.name, kind='update')]
    item('started', 'patch', 'file_change', changes=changes, status='in_progress')
    with path.open('a') as stream:
        stream.write('# Synthetic product change only.\n')
    item('completed', 'patch', 'file_change', changes=changes, status='completed')
    (project / 'smoke_fixture.py').write_text('# Disposable smoke.\n')
item('completed', 'comment', 'agent_message', phase='commentary', text='Private progress')
item('completed', 'answer', 'agent_message', phase='final_answer', text='Private final output')
send('turn.completed', usage=dict(input_tokens=13, output_tokens=6, cached_input_tokens=2))
'''


class CodexIntakeTests(unittest.TestCase):
    def cli(self, script, *args, success=True, env=None):
        result = subprocess.run([sys.executable, '-B', str(script), *map(str, args)],
                                capture_output=True, text=True, timeout=40, env=env)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stdout

    def test_prepare_has_deterministic_histories_and_pins(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = self.make_source(root)
            before, again = (root / name for name in ('before', 'again'))
            for run in (before, again):
                self.cli(CODEX, 'prepare', run, '--source', source, '--model', 'synthetic-model')
                for case in CASES:
                    project = run / case / 'project'
                    self.assertTrue((project / 'AGENTS.md').is_file())
                    self.assertEqual((project / '.agents/skills').resolve(), run / 'bundle/skills')
                    status = subprocess.check_output(
                        ['git', '--no-optional-locks', 'status', '--porcelain', '--untracked-files=all'],
                        cwd=project, text=True)
                    self.assertEqual(status, '?? pr.md\n' if case in ('review', 'correction') else '')
            first_pin, next_pin = root / 'first.json', root / 'next.json'
            self.cli(REPLAY, 'pin', before, '--pin', first_pin)
            self.cli(REPLAY, 'pin', again, '--pin', next_pin)
            self.assertEqual(first_pin.read_bytes(), next_pin.read_bytes())

    def test_capture_and_offline_replay(self):
        with (tempfile.TemporaryDirectory() as temp,
              tempfile.TemporaryDirectory(dir=Path('/tmp').resolve()) as external):
            root = Path(temp).resolve()
            profile = Path(external).resolve()
            run = root / 'run'
            pin = root / 'pin.json'
            source = self.make_source(root)
            self.cli(CODEX, 'prepare', run, '--source', source, '--model', 'synthetic-model')
            digest = self.cli(REPLAY, 'pin', run, '--pin', pin).strip()
            command = ['run', run, '--profile', profile, '--model', 'synthetic-model',
                       '--pin', pin, '--pin-sha256', digest]
            env = self.fake_environment(root)
            client = self.fake_client(root, FAKE_CODEX)
            replay_command = ['replay', run, '--pin', pin, '--pin-sha256', digest]

            self.cli(CODEX, *command[:-1], '0' * 64, success=False, env=env)
            self.assertFalse((run / 'vague/launch.json').exists())
            self.cli(CODEX, *command, '--cases', 'standalone', env=env)
            partial = json.loads(self.cli(REPLAY, *replay_command, success=False))
            self.assertFalse(partial['mechanically_clean'])
            self.assertEqual(partial['cases'][-1]['status'], 'needs-review')
            self.cli(CODEX, *command, '--cases', *CASES[:-1], env=env)
            self.cli(CODEX, *command, '--cases', 'standalone', success=False, env=env)
            client.unlink()  # Offline replay cannot invoke the fake client.
            first = self.cli(REPLAY, *replay_command)
            self.assertEqual(first, self.cli(REPLAY, *replay_command))
            report = json.loads(first)
            self.assertTrue(report['mechanically_clean'])
            self.assertEqual(report['behavioral_judgment'], 'ungraded')
            self.assertEqual(report['cases'][0]['tool_calls']['failed_commands'], 1)
            self.assertEqual(report['resources']['ready']['input_tokens'], 13)
            ready = next(case for case in report['cases'] if case['id'] == 'ready')
            self.assertEqual(ready['scratch_files'], 1)
            for private in (str(root), str(profile), 'Private final', 'synthetic-model',
                            'private-thread', '0.179.0', digest):
                self.assertNotIn(private, first)

            folder = run / 'standalone'
            receipt = folder / 'execution.json'
            capture = folder / 'native.jsonl'
            original_receipt = receipt.read_bytes()
            original_trace = capture.read_bytes()
            baseline = [json.loads(line) for line in original_trace.splitlines()]

            def mutated_trace(events):
                capture.write_text(''.join(json.dumps(event) + '\n' for event in events))
                execution = json.loads(original_receipt)
                execution['native_sha256'] = hashlib.sha256(capture.read_bytes()).hexdigest()
                receipt.write_text(json.dumps(execution))
                report = json.loads(self.cli(REPLAY, *replay_command, success=False))
                return report['cases'][-1]

            warning = dict(type='item.completed', item=dict(
                id='warning', type='error', message='Private fallback', severity='warning'))
            candidate = mutated_trace([baseline[0], warning, *baseline[1:]])
            self.assertEqual(candidate['status'], 'incomplete')
            self.assertIn('client-warning', candidate['observations'])
            self.assertNotIn('unexpected-tool-attempt', candidate['observations'])
            events = [event for event in baseline if event.get('item', {}).get('id') != 'red'
                      or event['type'] != 'item.started']
            self.assertIn('unpaired-or-invalid-command', mutated_trace(events)['observations'])
            self.assertIn('terminal-result-count', mutated_trace(baseline[:-1])['observations'])
            outside = dict(type='item.completed', item=dict(id='patch', type='file_change',
                           status='completed', changes=[dict(path='../outside', kind='update')]))
            self.assertIn('outside-write-attempt', mutated_trace([*baseline[:-1], outside,
                                                                 baseline[-1]])['observations'])
            capture.write_bytes(original_trace)
            receipt.write_bytes(original_receipt)
            board = run / 'vague/project'
            vague_trace = run / 'vague/native.jsonl'
            vague_receipt = vague_trace.with_name('execution.json')
            original_vague_trace, original_vague_receipt = vague_trace.read_bytes(), vague_receipt.read_bytes()
            # Lexically inside the project, physically outside it after the skills alias.
            relative = '.agents/skills/../../plans/draft.md'
            for path, expected in ((relative, 'outside-write-attempt'),
                                   (str(board / relative), 'outside-write-attempt'),
                                   ('plans/draft.md', None)):
                with self.subTest(path=path):
                    change = dict(outside['item'], changes=[dict(path=path, kind='add')])
                    events = original_vague_trace.decode().splitlines()
                    events.insert(-1, json.dumps(dict(outside, item=change)))
                    vague_trace.write_text('\n'.join(events) + '\n')
                    execution = json.loads(original_vague_receipt)
                    execution['native_sha256'] = hashlib.sha256(vague_trace.read_bytes()).hexdigest()
                    vague_receipt.write_text(json.dumps(execution))
                    trial = json.loads(self.cli(REPLAY, *replay_command, success=expected is None))['cases'][0]
                    self.assertEqual(trial['observations'], [] if expected is None else [expected])
            vague_trace.write_bytes(original_vague_trace)
            vague_receipt.write_bytes(original_vague_receipt)
            post_status = subprocess.check_output(
                ['git', '--no-optional-locks', 'status', '--porcelain', '--untracked-files=all'],
                cwd=run / 'correction/project', text=True)
            self.assertEqual(post_status.splitlines(),
                             [' M taskboard.py', '?? pr.md', '?? smoke_fixture.py'])
            execution = json.loads(original_receipt)
            execution.pop('exit_code')
            execution['timeout'] = True
            receipt.write_text(json.dumps(execution))
            failed = json.loads(self.cli(REPLAY, *replay_command, success=False))['cases'][-1]
            self.assertEqual(failed['process'], 'timeout')
            self.assertEqual(failed['status'], 'failed')
            receipt.write_bytes(original_receipt)
            launch = folder / 'launch.json'
            original_launch = launch.read_bytes()
            identity = json.loads(original_launch)
            identity['client_version'] = 'codex-cli different'
            launch.write_text(json.dumps(identity))
            execution = json.loads(original_receipt)
            execution['launch_sha256'] = hashlib.sha256(launch.read_bytes()).hexdigest()
            receipt.write_text(json.dumps(execution))
            mixed = json.loads(self.cli(REPLAY, *replay_command, success=False))
            self.assertTrue(all('mixed-trial-identity' in case['observations']
                                for case in mixed['cases']))
            launch.write_bytes(original_launch)
            receipt.write_bytes(original_receipt)
            (folder / 'stderr.txt').write_text('Client approval warning')
            incomplete = json.loads(self.cli(REPLAY, *replay_command, success=False))['cases'][-1]
            self.assertIn('client-stderr', incomplete['observations'])

    def fake_environment(self, root, *, home=None):
        home = root / 'home' if home is None else home
        (home / '.codex/child').mkdir(parents=True)
        return dict(os.environ, HOME=str(home), PATH=f'{root}{os.pathsep}{os.environ["PATH"]}',
                    OPENAI_API_KEY='sentinel', CODEX_API_KEY='sentinel',
                    OPENAI_BASE_URL='https://example.invalid', INTAKE_TEST_AMBIENT='sentinel')

    def fake_client(self, root, script):
        client = root / 'codex'
        with os.fdopen(os.open(client, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700), 'w') as stream:
            stream.write(f'#!{sys.executable} -B\n' + script)
        return client

    def launch_fixture(self, root, *, timeout=300):
        run, pin = root / 'run', root / 'pin.json'
        self.cli(CODEX, 'prepare', run, '--source', self.make_source(root),
                 '--model', 'synthetic-model', '--timeout', timeout)
        digest = self.cli(REPLAY, 'pin', run, '--pin', pin).strip()
        return run, ['--pin', pin, '--pin-sha256', digest]

    def test_profile_rejected_before_launch_and_rechecked_between_slots(self):
        with (tempfile.TemporaryDirectory() as temp,
              tempfile.TemporaryDirectory(dir=Path('/tmp').resolve()) as external):
            root, external_root = Path(temp).resolve(), Path(external).resolve()
            profile = external_root / 'evaluation'
            profile.mkdir()
            home = external_root / 'home'
            env = self.fake_environment(root, home=home)
            run, pin_args = self.launch_fixture(root)
            command = ['run', run, '--model', 'synthetic-model', *pin_args, '--profile']
            version_seen = root / 'version-seen'
            client = self.fake_client(root,
                                      f'from pathlib import Path\nPath({str(version_seen)!r}).touch()\n')

            for overlap in (home, home / '.codex', home / '.codex/child'):
                with self.subTest(overlap=overlap.name):
                    self.cli(CODEX, *command, overlap, '--cases', 'vague', env=env, success=False)
                    try:
                        self.assertFalse(version_seen.exists(), 'Client started in an overlapping profile')
                    finally:
                        version_seen.unlink(missing_ok=True)
            for name in ('AGENTS.md', 'AGENTS.override.md', 'skills/custom/SKILL.md',
                         '.agents/skills/custom/SKILL.md'):
                with self.subTest(contaminant=name):
                    path = profile / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('Synthetic unpinned profile input.')
                    try:
                        self.cli(CODEX, *command, profile, '--cases', 'vague', env=env, success=False)
                        self.assertFalse(version_seen.exists(), 'Client started with custom profile input')
                    finally:
                        version_seen.unlink(missing_ok=True)
                        path.unlink()
                        for parent in path.parents:
                            if parent == profile:
                                break
                            parent.rmdir()
            self.assertFalse((run / 'vague/launch.json').exists())
            client.unlink()
            # Simulate native initialization in the first slot. The next slot
            # must tolerate its generated system skill and runtime state.
            self.fake_client(root, FAKE_CODEX + """
if case == 'vague':
    system = profile / 'skills/.system'
    system.mkdir(parents=True)
    (system / 'SKILL.md').write_text('Synthetic system skill.')
    (profile / 'runtime.json').write_text('{}')
if case == 'review':
    (profile / 'AGENTS.override.md').write_text('Injected between slots.')
""")
            self.cli(CODEX, *command, profile, '--cases', 'vague', 'large', env=env)
            self.cli(CODEX, *command, profile, '--cases', 'review', 'standalone', env=env, success=False)
            self.assertTrue((run / 'review/execution.json').exists())
            self.assertFalse((run / 'standalone/launch.json').exists())

    def test_offline_client_timeout_retains_trace_and_reaps_process(self):
        with (tempfile.TemporaryDirectory() as temp,
              tempfile.TemporaryDirectory(dir=Path('/tmp').resolve()) as external):
            root, profile = Path(temp).resolve(), Path(external).resolve()
            run, pin_args = self.launch_fixture(root, timeout=1)
            env = self.fake_environment(root)
            self.fake_client(root, FAKE_CODEX.replace(
                "thread_id='private-thread-' + case", 'thread_id=str(os.getpid())')
                + '\nimport time\ntime.sleep(30)\n')
            self.cli(CODEX, 'run', run, '--model', 'synthetic-model', *pin_args,
                     '--profile', profile, '--cases', 'standalone', env=env, success=False)
            folder = run / 'standalone'
            execution = json.loads((folder / 'execution.json').read_text())
            self.assertIs(execution['timeout'], True)
            self.assertNotIn('exit_code', execution)
            events = [json.loads(line) for line in (folder / 'native.jsonl').read_text().splitlines()]
            self.assertEqual(events[-1]['type'], 'turn.completed')
            with self.assertRaises(ProcessLookupError):
                os.kill(int(events[0]['thread_id']), 0)
            report = json.loads(self.cli(REPLAY, 'replay', run, *pin_args, success=False))
            self.assertEqual(report['cases'][-1]['status'], 'failed')
            self.assertEqual(report['cases'][-1]['process'], 'timeout')

    def make_source(self, root):
        source = root / 'source'
        settings = source / 'skills/sdlc'
        settings.mkdir(parents=True)
        (settings / 'SKILL.md').write_text('---\nname: sdlc\ndescription: Synthetic.\n---\n')
        (source / 'policies').mkdir()
        (source / 'policies/fixture.md').write_text('Synthetic policy.\n')
        # Local repository only. Use an empty tree to supply the source revision.
        subprocess.run(['git', 'init', '-q', str(source)], check=True)
        subprocess.run(['git', '-C', str(source), '-c', 'user.name=Fixture',
                        '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                        '-c', 'core.hooksPath=/dev/null', 'commit', '--allow-empty', '-qm', 'Fixture'],
                       check=True)
        return source


if __name__ == '__main__':
    unittest.main()
