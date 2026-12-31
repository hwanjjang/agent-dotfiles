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
assert args[0] == 'exec'
sandbox = 'read-only' if case in ('review', 'standalone') else 'workspace-write'
assert args[args.index('--sandbox') + 1] == sandbox
assert args[args.index('--model') + 1] == 'synthetic-model'
assert {'--ephemeral', '--ignore-user-config', '--json', 'approval_policy="never"',
        'model_reasoning_effort="high"', 'web_search="disabled"'} <= set(args)
assert Path(os.environ['CODEX_HOME']).is_dir()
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
            env = dict(os.environ, PATH=f'{root}{os.pathsep}{os.environ["PATH"]}')
            client = root / 'codex'
            with os.fdopen(os.open(client, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700), 'w') as stream:
                stream.write(f'#!{sys.executable} -B\n' + FAKE_CODEX)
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
