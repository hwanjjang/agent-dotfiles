import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import session_usage as meter
else:
    import session_usage as meter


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
        def event(kind, **payload):
            return dict(type=kind, payload=payload)

        def count(n, last=1):
            def usage(x):
                return dict(input_tokens=10*x, cached_input_tokens=6*x, output_tokens=4*x,
                            total_tokens=14*x, reasoning_output_tokens=3*x, cache_write_input_tokens=0)
            return event('event_msg', type='token_count', info=dict(
                total_token_usage=usage(n), last_token_usage=usage(last),
                last_usage_includes_reasoning=True))
        start = [event('session_meta', id='s'), event('event_msg', type='task_started'),                 event('turn_context', model='m')]
        end = [event('event_msg', type='task_complete')]
        self.assertEqual(meter.codex(start + [count(1), count(1), count(2)] + end, 's', 'm'),
                         [dict(uncached=4, read=6, output=4, write_short=0, write_long=0)] * 2)
        for seq in ([count(2)], [count(1), count(3)], [count(1), count(0)],
                    [count(1), event('turn_context', model='other')]):
            with self.assertRaises(ValueError):
                meter.codex(start + seq + end, 's', 'm')
        with self.assertRaises(ValueError):
            meter.codex(start + [count(1)], 's', 'm')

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
