"""The live coordinator entry for planner and researcher nodes (run_node)."""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_route_assignment import grouped_task, saved_record, six_tier_task, typed_answer

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

AGENT = '0f1e2d3c-4b5a-4987-8a6b-5c4d3e2f1a00'            # synthetic session UUID
PAIRS = (('42', 'brief.md line 3'), ('retry-v1', 'spec.md heading 2'))
GOOD = json.dumps([list(p) for p in PAIRS])


def session(model='claude/claude-opus-5-6', effort='high', **changes):
    launcher, name = model.split('/')
    data = dict(Id=AGENT, Status='idle', Provider=launcher, Model=name, Thinking=effort, Mode='full-access')
    data.update(changes)
    return {k: v for k, v in data.items() if v is not ...}


class Calls:
    """Scripted host callbacks that count every call."""

    def __init__(self, direct=GOOD, delegate=GOOD):
        self.log, self.direct_out, self.delegate_out = [], direct, delegate

    @staticmethod
    def answer(out):
        if isinstance(out, BaseException) or isinstance(out, type) and issubclass(out, BaseException):
            raise out
        return out

    def direct(self):
        self.log.append(('direct',))
        return self.answer(self.direct_out)

    def delegate(self, recommendation):
        self.log.append(('delegate', recommendation))
        return self.answer(self.delegate_out)


class RunNodeTests(unittest.TestCase):
    def setUp(self):
        from skills.sdlc.scripts import coordinator_node, route_assignment
        self.node, self.route = coordinator_node, route_assignment
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.sessions = [session()]
        self.argv = []
        patcher = patch.object(self.node.subprocess, 'run', side_effect=self.fake_run)
        self.run_mock = patcher.start()
        self.addCleanup(patcher.stop)

    def fake_run(self, argv, **kwargs):
        self.argv.append((argv, kwargs))
        data = self.sessions.pop(0) if len(self.sessions) > 1 else self.sessions[0]
        if isinstance(data, BaseException):
            raise data
        if isinstance(data, subprocess.CompletedProcess):
            return data
        out = data if isinstance(data, str) else json.dumps(data)
        return subprocess.CompletedProcess(argv, 0, out, '')

    def write(self, kind='investigation', depth=0, count=4, name='route.json', indent=None):
        record = saved_record(self.route, grouped_task(kind, count), typed_answer(depth))
        path = self.dir / name
        path.write_bytes(json.dumps(record, indent=indent).encode())
        return path, record

    def guard(self, path, pairs=PAIRS):
        return self.node.Guard(hashlib.sha256(path.read_bytes()).hexdigest(), pairs)

    def run_node(self, path, stage='investigation', calls=None, guard=None, delegate=True, agent=AGENT):
        calls = calls or Calls()
        result = self.node.run_node(path, stage, agent, calls.direct, calls.delegate if delegate else None,
                                    guard=guard)
        return result, calls

    def refused(self, *args, inspected=False, **kwargs):
        calls = Calls()
        with self.assertRaises(ValueError):
            self.run_node(*args, calls=calls, **kwargs)
        self.assertEqual(calls.log, [])
        if not inspected:
            self.run_mock.assert_not_called()

    def expect(self, result, action, output, attempts):
        self.assertEqual(list(result), ['action', 'output', 'reason', 'attempts'])
        self.assertEqual((result['action'], result['output'], result['attempts']), (action, output, attempts))
        self.assertTrue(isinstance(result['reason'], str) and result['reason'].strip())

    # API shape
    def test_guard_is_immutable_and_not_dispatched_is_an_exception(self):
        guard = self.node.Guard('a' * 64, PAIRS)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            guard.pairs = ()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            guard.extra = 1
        self.assertTrue(issubclass(self.node.NotDispatched, Exception))
        self.assertEqual([f.name for f in dataclasses.fields(self.node.Guard)], ['route_sha256', 'pairs'])

    # AC2: one fresh bounded inspect per call
    def test_inspect_is_an_argument_vector_without_the_routing_key(self):
        path, _ = self.write()
        with patch.dict(os.environ, {'TYPESAFE_API_KEY': 'synthetic-key'}):
            self.run_node(path)
        (argv, kwargs), = self.argv
        self.assertEqual(argv, ['paseo', 'inspect', AGENT, '--json'])
        self.assertNotIn('TYPESAFE_API_KEY', kwargs['env'])
        self.assertTrue(0 < kwargs['timeout'] <= 60)
        self.assertFalse(kwargs.get('shell', False))
        self.assertTrue(kwargs.get('capture_output'))

    def test_each_call_and_retry_reads_the_current_session(self):
        path, record = self.write(kind='plan', depth=3)             # floor 4
        self.sessions = [session(), session(effort='medium'), session('codex/gpt-6.3-astra', 'low'),
                         session('codex/gpt-6.3-astra', 'high')]
        first, calls = self.run_node(path, 'plan')
        self.expect(first, 'direct', GOOD, ['direct'])
        second, calls = self.run_node(path, 'spec')
        self.expect(second, 'delegate', GOOD, ['delegate'])
        self.assertEqual(calls.log, [('delegate', record['recommendation'])])
        third, _ = self.run_node(path, 'design')
        self.expect(third, 'delegate', GOOD, ['delegate'])
        fourth, _ = self.run_node(path, 'plan')
        self.expect(fourth, 'direct', GOOD, ['direct'])
        self.assertEqual(len(self.argv), 4)

    def test_group_four_at_floor_two_stays_direct(self):
        path, _ = self.write(kind='plan', depth=0)                   # floor 2
        for stage in ('spec', 'design', 'plan'):
            with self.subTest(stage=stage):
                result, calls = self.run_node(path, stage)
                self.expect(result, 'direct', GOOD, ['direct'])
                self.assertEqual(calls.log, [('direct',)])

    def test_upper_coordinator_guard_only_at_investigation_floor_one(self):
        for effort in ('xhigh', 'max', 'ultra', 'persistent'):
            self.sessions = [session(effort=effort)]
            for kind, depth, expected in [('investigation', 0, 'delegate'),
                                          ('investigation', 1, 'direct'), ('plan', 2, 'direct')]:
                with self.subTest(effort=effort, kind=kind, depth=depth):
                    path = self.dir / 'six-tier.json'
                    record = saved_record(self.route, six_tier_task(kind), typed_answer(depth))
                    path.write_text(json.dumps(record))
                    result, _ = self.run_node(path, kind, guard=self.guard(path))
                    self.expect(result, expected, GOOD, [expected])
                    result, _ = self.run_node(path, kind)
                    self.expect(result, 'direct', GOOD, ['direct'])

    def test_bad_session_status_refuses_before_any_callback(self):
        path, _ = self.write()
        bad = [subprocess.CompletedProcess([], 1, json.dumps(session()), 'boom'),
               subprocess.TimeoutExpired('paseo', 30), OSError('missing'), 'not json', '[]', 'null',
               session(Id=AGENT[:8]), session(Id=AGENT.upper()), session(Id=...),
               session(Status='stopped'), session(Status='archived'), session(Status=...),
               session(Provider=''), session(Provider=...), session(Model=''), session(Model=...),
               session(Model='claude/claude-opus-5-6'), session(Provider='codex'),
               session(Thinking='turbo'), session(Thinking=None), session(Thinking=...),
               session(Thinking=' high'), session('other/model-1')]
        for data in bad:
            with self.subTest(data=data):
                self.sessions, self.argv = [data], []
                self.refused(path, inspected=True)
                self.assertEqual(len(self.argv), 1)

    def test_syntactically_valid_unrated_model_delegates_or_holds(self):
        path, record = self.write()
        self.sessions = [session('claude/claude-opus-9-9', 'high')]
        result, calls = self.run_node(path)
        self.expect(result, 'delegate', GOOD, ['delegate'])
        self.assertEqual(calls.log, [('delegate', record['recommendation'])])
        null, _ = self.write(kind='plan', depth=3, count=2, name='null.json')
        result, calls = self.run_node(null, 'plan')
        self.expect(result, 'hold', None, [])
        self.assertEqual(calls.log, [])

    # AC1/DR-17: inputs and stage allowlist
    def test_stage_must_match_the_route_kind(self):
        investigation, _ = self.write()
        plan, _ = self.write(kind='plan', name='plan.json')
        for path, stage in ((investigation, 'plan'), (investigation, 'spec'), (plan, 'investigation'),
                            (plan, 'build'), (plan, 'intent'), (plan, 'triage'), (plan, 'PLAN'), (plan, None)):
            with self.subTest(stage=stage):
                self.refused(path, stage)

    def test_other_route_kinds_are_refused(self):
        task = dict(grouped_task('plan'), kind='review', author='anthropic', provider='openai')
        path = self.dir / 'review.json'
        path.write_text(json.dumps(saved_record(self.route, task, typed_answer(2))))
        for stage in ('investigation', 'plan'):
            with self.subTest(stage=stage):
                self.refused(path, stage)

    def test_agent_id_must_be_a_full_uuid(self):
        path, _ = self.write()
        for agent in (AGENT[:8], AGENT.upper(), ' ' + AGENT, AGENT + '\n', '', None, 5, '--help'):
            with self.subTest(agent=agent):
                self.refused(path, agent=agent)

    def test_callbacks_must_be_callable(self):
        path, _ = self.write()
        for direct, delegate in ((None, Calls().delegate), ('direct', None), (Calls().direct, 'delegate')):
            with self.subTest(direct=direct, delegate=delegate), self.assertRaises(ValueError):
                self.node.run_node(path, 'investigation', AGENT, direct, delegate)
        self.run_mock.assert_not_called()

    def test_tampered_or_missing_route_is_refused(self):
        path, record = self.write()
        record['task']['summary'] = 'Something else'
        path.write_text(json.dumps(record))
        self.refused(path, inspected=True)
        self.refused(self.dir / 'missing.json', inspected=True)
        dup = self.dir / 'dup.json'
        dup.write_text('{"version": 1, "version": 1}')
        self.refused(dup, inspected=True)

    # AC1: shared offline policy, executed
    def test_direct_runs_once_and_returns_its_answer(self):
        path, _ = self.write(depth=0)                                # floor 1
        for model, effort in (('claude/claude-haiku-5-5', 'low'), ('claude/claude-sonnet-5-6', 'medium'),
                              ('claude/claude-sonnet-5-6', 'high'), ('claude/claude-opus-5-6', 'high')):
            with self.subTest(effort=effort, model=model):
                self.sessions = [session(model, effort)]
                result, calls = self.run_node(path, calls=Calls(direct='Any answer'))
                self.expect(result, 'direct', 'Any answer', ['direct'])
                self.assertEqual(calls.log, [('direct',)])

    def test_direct_failure_holds_without_delegation(self):
        path, _ = self.write()
        for out in (None, '', ' \n', 5, b'answer', RuntimeError('x'), self.node.NotDispatched()):
            with self.subTest(out=out):
                result, calls = self.run_node(path, calls=Calls(direct=out))
                self.expect(result, 'hold', None, ['direct'])
                self.assertEqual(calls.log, [('direct',)])

    def test_upward_gap_delegates_the_unchanged_recommendation(self):
        path, record = self.write(kind='plan', depth=3)
        self.sessions = [session('codex/gpt-6.3-astra', 'low')]
        result, calls = self.run_node(path, 'plan', calls=Calls(delegate='Worker plan'))
        self.expect(result, 'delegate', 'Worker plan', ['delegate'])
        self.assertEqual(calls.log, [('delegate', record['recommendation'])])

    def test_upward_gap_without_dispatch_holds_without_an_attempt(self):
        path, _ = self.write(kind='plan', depth=3)
        self.sessions = [session('codex/gpt-6.3-astra', 'low')]
        result, calls = self.run_node(path, 'plan', delegate=False)
        self.expect(result, 'hold', None, [])
        self.assertEqual(calls.log, [])
        for raised in (self.node.NotDispatched, self.node.NotDispatched('no worker')):
            result, calls = self.run_node(path, 'plan', calls=Calls(delegate=raised))
            self.expect(result, 'hold', None, [])
            self.assertEqual(len(calls.log), 1)
        null, _ = self.write(kind='plan', depth=3, count=2, name='null.json')
        result, calls = self.run_node(null, 'plan')
        self.expect(result, 'hold', None, [])
        self.assertEqual(calls.log, [])

    def test_unguarded_delegate_failure_holds_without_recovery(self):
        path, _ = self.write(kind='plan', depth=3)
        self.sessions = [session('codex/gpt-6.3-astra', 'low')]
        for out in (None, '', 7, RuntimeError('x'), ValueError('x')):
            with self.subTest(out=out):
                result, calls = self.run_node(path, 'plan', calls=Calls(delegate=out))
                self.expect(result, 'hold', None, ['delegate'])
                self.assertEqual([c[0] for c in calls.log], ['delegate'])

    def test_three_groups_down_without_a_guard_goes_direct(self):
        path, _ = self.write(depth=0)                                # floor 1, coordinator group 4
        result, calls = self.run_node(path, calls=Calls(direct='Unchecked answer'))
        self.expect(result, 'direct', 'Unchecked answer', ['direct'])
        self.assertEqual(calls.log, [('direct',)])

    # AC3: guarded delegation at three groups down
    def test_valid_guarded_return_is_accepted_without_another_call(self):
        path, record = self.write(depth=0)
        result, calls = self.run_node(path, guard=self.guard(path))
        self.expect(result, 'delegate', GOOD, ['delegate'])
        self.assertEqual(calls.log, [('delegate', record['recommendation'])])
        spaced = ' \n' + json.dumps([list(p) for p in PAIRS], indent=2) + '\n'
        result, _ = self.run_node(path, guard=self.guard(path), calls=Calls(delegate=spaced))
        self.expect(result, 'delegate', spaced, ['delegate'])

    def rejected_returns(self):
        rows = [list(p) for p in PAIRS]
        return [None, '', 5, b'[]', GOOD.encode(), 'not json', GOOD + ' extra words', 'Answer: ' + GOOD,
                json.dumps([v for p in PAIRS for v in p]),                         # flat array
                json.dumps(rows[::-1]),                                              # order
                json.dumps(rows[:1]),                                                # omission
                json.dumps(rows + [['7', 'brief.md line 9']]),                       # extra row
                json.dumps([rows[0] + ['note'], rows[1]]),                           # extra field
                json.dumps([['43', rows[0][1]], rows[1]]),                           # wrong value
                json.dumps([[rows[0][0], 'brief.md line 4'], rows[1]]),              # wrong source
                json.dumps([[42, rows[0][1]], rows[1]]),                             # coercion
                json.dumps([dict(value=v, source=s) for v, s in PAIRS]),             # objects
                json.dumps({'pairs': rows}), json.dumps([rows]), '[' * 100000,
                RuntimeError('worker crashed'), ValueError('bad')]

    def test_rejected_guarded_return_recovers_directly_once(self):
        path, record = self.write(depth=0)
        for out in self.rejected_returns():
            with self.subTest(out=str(out)[:40]):
                result, calls = self.run_node(path, guard=self.guard(path), calls=Calls(delegate=out))
                self.expect(result, 'direct', GOOD, ['delegate', 'direct'])
                self.assertEqual(calls.log, [('delegate', record['recommendation']), ('direct',)])

    def test_failed_recovery_holds_and_never_promotes_output(self):
        path, _ = self.write(depth=0)
        bad = json.dumps([v for p in PAIRS for v in p])
        for recovery in (bad, None, '', 'prose', RuntimeError('x'), self.node.NotDispatched()):
            with self.subTest(recovery=str(recovery)[:40]):
                result, calls = self.run_node(path, guard=self.guard(path), calls=Calls(direct=recovery, delegate=bad))
                self.expect(result, 'hold', None, ['delegate', 'direct'])
                self.assertEqual([c[0] for c in calls.log], ['delegate', 'direct'])

    def test_undispatchable_guarded_delegation_holds_without_a_worker_attempt(self):
        path, _ = self.write(depth=0)
        result, calls = self.run_node(path, guard=self.guard(path), delegate=False)
        self.expect(result, 'hold', None, [])
        self.assertEqual(calls.log, [])
        result, calls = self.run_node(path, guard=self.guard(path), calls=Calls(delegate=self.node.NotDispatched))
        self.expect(result, 'hold', None, [])
        self.assertEqual([c[0] for c in calls.log], ['delegate'])

    def test_guarded_delegation_without_a_recommendation_holds(self):
        # A floor-1 route always has an eligible pair today, so stub the shared decision.
        path, _ = self.write(depth=0)
        held = dict(action='direct', floor=1, coordinator_tier=4, recommendation=None)
        with patch.object(self.route, 'coordinator_decision', return_value=held) as decide:
            result, calls = self.run_node(path, guard=self.guard(path))
        decide.assert_called_once()
        self.expect(result, 'hold', None, [])
        self.assertEqual(calls.log, [])

    def test_guard_is_bound_to_the_exact_route_bytes(self):
        path, record = self.write(depth=0, indent=2)
        canonical = hashlib.sha256(self.route.router.encode(record)).hexdigest()
        self.refused(path, guard=self.node.Guard(canonical, PAIRS))
        self.refused(path, guard=self.node.Guard(record['sha256'], PAIRS))
        result, _ = self.run_node(path, guard=self.guard(path))
        self.assertEqual(result['action'], 'delegate')

    def test_malformed_or_forbidden_guard_refuses_before_inspect(self):
        path, _ = self.write(depth=0)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        Guard = self.node.Guard

        @dataclasses.dataclass(frozen=True)
        class Wider(Guard):
            expected_from_worker: tuple = ()

        bad = [True, 1, 'guard', digest, (digest, PAIRS), dict(route_sha256=digest, pairs=PAIRS),
               lambda answer: True, Wider(digest, PAIRS),
               Guard(digest.upper(), PAIRS), Guard(digest[:-1], PAIRS), Guard(None, PAIRS),
               Guard(digest, ()), Guard(digest, [list(p) for p in PAIRS]), Guard(digest, list(PAIRS)),
               Guard(digest, (('42',),)), Guard(digest, (('42', 'a', 'b'),)), Guard(digest, (('', 'a'),)),
               Guard(digest, ((' ', 'a'),)), Guard(digest, (('42', '\n'),)), Guard(digest, ((42, 'a'),)),
               Guard(digest, (('42', None),)), Guard(digest, ['42', 'a']), Guard(digest, None)]
        for guard in bad:
            with self.subTest(guard=repr(guard)[:60]):
                self.refused(path, guard=guard)

    def test_guard_outside_the_three_group_gap_changes_nothing(self):
        path, record = self.write(kind='plan', depth=0)              # floor 2, direct
        result, calls = self.run_node(path, 'plan', guard=self.guard(path), calls=Calls(direct='Plan text'))
        self.expect(result, 'direct', 'Plan text', ['direct'])
        up, record = self.write(kind='plan', depth=3, name='up.json')
        self.sessions = [session('codex/gpt-6.3-astra', 'low')]
        result, calls = self.run_node(up, 'plan', guard=self.guard(up), calls=Calls(delegate='Worker plan'))
        self.expect(result, 'delegate', 'Worker plan', ['delegate'])

    def test_offline_decision_ignores_any_guard(self):
        path, record = self.write(depth=0)
        self.assertEqual(self.route.coordinator_decision(record, 'claude/claude-opus-5-6', 'high')['action'],
                         'direct')
        result, _ = self.run_node(path, guard=self.guard(path))
        self.assertEqual(result['action'], 'delegate')


if __name__ == '__main__':
    unittest.main()
