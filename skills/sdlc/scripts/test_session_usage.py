import json
from shutil import copytree
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import session_usage as meter
else:
    import session_usage as meter


def codex_event(kind, **payload):
    return dict(type=kind, payload=payload)


def codex_count(total, last=1):
    def usage(scale):
        return dict(input_tokens=10*scale, cached_input_tokens=6*scale, output_tokens=4*scale,
                    total_tokens=14*scale, reasoning_output_tokens=3*scale, cache_write_input_tokens=0)

    return codex_event('event_msg', type='token_count', info=dict(
        total_token_usage=usage(total), last_token_usage=usage(last),
        last_usage_includes_reasoning=True))


class SessionTests(unittest.TestCase):
    def test_claude_repeated_fragments_and_cache(self):
        usage = dict(input_tokens=1, output_tokens=5, cache_read_input_tokens=4,
                     cache_creation_input_tokens=3, cache_creation=dict(
                         ephemeral_5m_input_tokens=1, ephemeral_1h_input_tokens=2))
        msg = dict(id='message', model='m', usage=usage, stop_reason='end_turn')
        event = dict(type='assistant', sessionId='s', requestId='r', message=msg)
        self.assertEqual(meter.claude([event, event], 's', 'm'),
                         [dict(uncached=1, output=5, read=4, write_short=1, write_long=2)])
        changed = dict(event, message=dict(msg, usage=dict(usage, output_tokens=6)))
        for events in ([event, changed], [dict(event, sessionId='other')],
                       [dict(event, requestId=None)]):
            with self.assertRaises(ValueError):
                meter.claude(events, 's', 'm')
        usage['cache_creation_input_tokens'] = 4
        with self.assertRaises(ValueError):
            meter.claude([event], 's', 'm')

    def test_codex_cumulative_snapshots_and_reasoning(self):
        start = [codex_event('session_meta', id='s'), codex_event('event_msg', type='task_started'),
                 codex_event('turn_context', model='m')]
        end = [codex_event('event_msg', type='task_complete')]
        repeated_counts = [codex_count(1), codex_count(1), codex_count(2)]
        self.assertEqual(meter.codex(start + repeated_counts + end, 's', 'm'),
                         [dict(uncached=4, read=6, output=4, write_short=0, write_long=0)] * 2)
        for seq in ([codex_count(2)], [codex_count(1), codex_count(3)],
                    [codex_count(1), codex_count(0)],
                    [codex_count(1), codex_event('turn_context', model='other')]):
            with self.assertRaises(ValueError):
                meter.codex(start + seq + end, 's', 'm')
        with self.assertRaises(ValueError):
            meter.codex(start + [codex_count(1)], 's', 'm')

    def test_codex_slice_reconciles_after_prior_abort_and_rejects_invalid_turns(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            log, before, after = (root / name for name in ('codex.jsonl', 'before.json', 'after.json'))
            for path in (before, after):
                path.touch(mode=0o600)
            model = 'codex/gpt-6.2-sol'
            source = dict(session_id='s', path=str(log))

            def turn(identity, total, *, name='gpt-6.2-sol', ending='task_complete', effort='high'):
                count = codex_count(total)
                return [codex_event('event_msg', type='task_started', turn_id=identity),
                        codex_event('turn_context', model=name, turn_id=identity, effort=effort),
                        count, count, codex_event('event_msg', type=ending, turn_id=identity)]

            prefix = [codex_event('session_meta', id='s'),
                      *turn('old', 1, name='gpt-earlier', ending='turn_aborted')]
            initial = ''.join(json.dumps(event) + '\n' for event in prefix)
            log.write_text(initial)
            start = meter.capture_checkpoint(model, source)
            before.write_text(json.dumps(start))
            pair = dict(before=str(before), after=str(after))
            valid = turn('current', 2)
            log.write_text(initial + ''.join(json.dumps(event) + '\n' for event in valid))
            after.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            requests, _ = meter.collect_slice(model, 'high', pair)
            self.assertEqual(requests, [dict(uncached=4, read=6, output=4, write_short=0, write_long=0)])
            for label, events in {
                'abort': turn('current', 2, ending='turn_aborted') + turn('later', 3),
                'reset': turn('current', 2) + turn('later', 1),
                'missing end': valid[:-1],
                'wrong model': turn('current', 2, name='gpt-earlier'),
                'wrong effort': turn('current', 2, effort='low'),
            }.items():
                with self.subTest(case=label):
                    data = (initial + ''.join(json.dumps(event) + '\n' for event in events)).encode()
                    log.write_bytes(data)
                    # Give the verifier a matching byte proof so it must inspect the turn records.
                    after.write_text(json.dumps(dict(start, anchor=[len(data), meter.prefix_proof(data, len(data))])))
                    with self.assertRaises(ValueError):
                        meter.collect_slice(model, 'high', pair)

    def test_antigravity_requires_verified_thoughts(self):
        name = 'gemini-4-neon'
        row = dict(sessionId='s', modelsUsed=[name], inputTokens=5, cacheReadTokens=3,
                   outputTokens=2, cacheCreationTokens=0, totalTokens=16, totalCost=0)
        report = dict(sessions=[row])
        self.assertEqual(meter.antigravity(report, 's', name, 6)[0]['output'], 8)
        for thoughts in (0, -1, None):
            with self.assertRaises(ValueError):
                meter.antigravity(report, 's', name, thoughts)
        with self.assertRaises(ValueError):
            meter.antigravity(dict(sessions=[row, row]), 's', name, 6)

    def test_checkpoint_cli_dispatches_selected_gemini_source(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            report = root / 'selected.json'
            source = root / 'source.json'
            model = 'gemini-4-neon'
            row = dict(sessionId='synthetic', modelsUsed=[model], inputTokens=5,
                       cacheReadTokens=3, outputTokens=2, cacheCreationTokens=0,
                       totalTokens=16)
            report.write_text(json.dumps(dict(sessions=[row])))
            source.touch(mode=0o600)
            source.write_text(json.dumps(dict(session_id='synthetic', path=str(report),
                                              reasoning_tokens=6)))
            run = [sys.executable, '-B', meter.__file__, 'checkpoint',
                   f'--model=antigravity/{model}', f'--session-source={source}']
            result = subprocess.run(run, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            checkpoint = json.loads(result.stdout)
            self.assertEqual(checkpoint['anchor'][0], 16)
            self.assertNotIn(str(report), result.stdout)
            report.write_text(json.dumps(dict(sessions=[])))
            result = subprocess.run(run, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, '')
            self.assertNotIn(str(source), result.stderr)

    def test_checkpoint_snapshot_accepts_positional_source_after_separator(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            snapshot = root / 'checkpoint'
            example = Path(__file__).resolve().parents[1] / 'references/execution-report-example/snapshot'
            copytree(example, snapshot)
            rows, _ = meter.execution_report.load(snapshot)
            row = next(r for r in rows['execution'].values() if r['model'] == 'antigravity/gemini-4-neon')
            provider = root / 'provider.json'
            provider.write_text(json.dumps(dict(sessions=[dict(
                sessionId='s', modelsUsed=['gemini-4-neon'], inputTokens=5, cacheReadTokens=3,
                outputTokens=2, cacheCreationTokens=0, totalTokens=16)])))
            (root / '--model').write_text(json.dumps({row['id']: dict(
                session_id='s', path=str(provider), reasoning_tokens=6)}))
            result = subprocess.run([sys.executable, '-B', meter.__file__, 'checkpoint', '--', '--model'],
                                    cwd=root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['attempts'][row['id']][0]['output'], 8)

    def test_claude_slice_rejects_interruption_and_malformed_turns(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            log = root / 'claude.jsonl'
            model = 'claude/claude-sonnet-5-5'
            source = dict(session_id='synthetic', path=str(log))
            before = root / 'before.json'
            after = root / 'after.json'
            for path in (before, after):
                path.touch(mode=0o600)
            usage = dict(input_tokens=5, output_tokens=2, cache_read_input_tokens=3,
                         cache_creation_input_tokens=0, cache_creation=dict(
                             ephemeral_5m_input_tokens=0, ephemeral_1h_input_tokens=0))

            def assistant(number, ending='end_turn'):
                return dict(type='assistant', sessionId='synthetic', requestId=f'r{number}',
                            message=dict(id=f'm{number}', model='claude-sonnet-5-5',
                                         stop_reason=ending, usage=usage))

            def user(content):
                return dict(type='user', sessionId='synthetic', message=dict(content=content))

            def write(*events):
                log.write_text(''.join(json.dumps(event) + '\n' for event in events))

            prior = assistant(0)
            write(prior)
            before.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            pair = dict(before=str(before), after=str(after))
            for bad in (
                user('[Request interrupted by user]'),
                user([dict(type='text', text='[Request interrupted by user for tool use]')]),
                dict(type='assistant', isApiErrorMessage=True),
                dict(type='result', subtype='error_during_execution', terminal_reason='aborted_tools'),
                user([dict(type='text', text=None)]),
                assistant(2, ending=None),
                assistant(2, ending='tool_use'),
            ):
                with self.subTest(event=bad):
                    write(prior, assistant(1), bad, assistant(3))
                    data = log.read_bytes()
                    row = json.loads(before.read_text())
                    row['anchor'] = [len(data), meter.prefix_proof(data, len(data))]
                    after.write_text(json.dumps(row))
                    with self.assertRaises(ValueError):
                        meter.collect_slice(model, 'high', pair)
            tool_request = assistant(2, ending='tool_use')
            tool_request['message']['content'] = [dict(type='tool_use', id='tool-1', name='Read', input={})]
            write(prior, tool_request, tool_request,
                  user([dict(type='tool_result', tool_use_id='tool-1', content='ok')]), assistant(3))
            after.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            requests, _ = meter.collect_slice(model, 'high', pair)
            self.assertEqual(requests, [dict(uncached=5, read=3, output=2,
                                             write_short=0, write_long=0)] * 2)
            write(prior, tool_request, user('[Request interrupted by user for tool use]'), assistant(3))
            after.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            with self.assertRaises(ValueError):
                meter.collect_slice(model, 'high', pair)

            write(prior, assistant(1), dict(type='user', sessionId='synthetic',
                                           message=dict(content='[Request interrupted by user]')))
            before.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            with log.open('a') as stream:
                stream.write(json.dumps(assistant(4)) + '\n')
            after.write_text(json.dumps(meter.capture_checkpoint(model, source)))
            requests, _ = meter.collect_slice(model, 'high', pair)
            self.assertEqual(requests, [dict(uncached=5, read=3, output=2,
                                             write_short=0, write_long=0)])

    def test_binding_and_unknown_overhead(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'private-source-sentinel.json'
            name = 'gemini-4-neon'
            session_id = 'private-session-sentinel'
            data = dict(sessionId=session_id, modelsUsed=[name], inputTokens=1, cacheReadTokens=0,
                        outputTokens=2, cacheCreationTokens=0, totalTokens=3)
            path.write_text(json.dumps(dict(sessions=[data])))
            source = dict(session_id=session_id, path=str(path), reasoning_tokens=0)
            records = dict.fromkeys('ab', dict(model='antigravity/' + name))
            result = meter.convert(records, {'a': source})
            self.assertEqual(result['overhead_usd'], {})
            self.assertEqual(list(result['attempts']), ['a'])
            self.assertNotIn(str(path), json.dumps(result))
            self.assertNotIn(session_id, json.dumps(result))
            for bad in ({'a': source, 'b': source}, {'c': source}, {'a': dict(source, session_id='t')}):
                with self.assertRaises(ValueError):
                    meter.convert(records, bad)
