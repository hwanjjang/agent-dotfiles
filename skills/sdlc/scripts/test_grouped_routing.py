from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest

import route_assignment as route
import grouped_routing as grouped
from test_route_assignment import saved_record, six_tier_task, ticket


def task(kind='build'):
    t = ticket()
    t.update(strategy='grouped-v1', kind=kind, candidates=[
        dict(model='codex/gpt-6-luna', effort='low', tier=1, remainingPct=12),
        dict(model='codex/gpt-6.1-terra', effort='medium', tier=2, remainingPct=12),
        dict(model='codex/gpt-6.2-sol', effort='high', tier=3, remainingPct=12),
        dict(model='codex/gpt-6.3-astra', effort='high', tier=4, remainingPct=12)])
    for row in t["candidates"]:
        row["supported_efforts"] = [row["effort"]]
    if kind in ('review', 'design-review'):
        t.update(author='anthropic', provider='openai')
    return t


def response(depth=0, risk=0, domain='logic'):
    def score(n, count):
        return dict(type='score', score=n, confidence=1,
                    probabilities={str(i): float(i == n) for i in range(count)})
    return dict(model='jev-1.14.0', answers=dict(
        depth=score(depth, 5), risk=score(risk, 3),
        domain=dict(type='choice', confidence=1, choice=domain,
                    probabilities={k: float(k == domain) for k in grouped.QUESTIONS['domain']['criteria']})))


class GroupedTests(unittest.TestCase):
    def test_projection_and_preflight(self):
        t = task()
        self.assertEqual(set(route.prepare(t)['state']), {'work', 'summary', 'checks', 'scope'})
        for row in t['candidates']:
            row['remainingPct'] = 0
        with patch.object(route.router, 'send') as send, self.assertRaises(ValueError):
            route.route(t, Path('must-not-write'))
        send.assert_not_called()

    def test_easy_hard_and_review(self):
        self.assertEqual(route.decide(task(), response())['effort'], 'low')
        self.assertEqual(route.decide(task('plan'), response(3))['effort'], 'high')
        self.assertEqual(route.decide(task('plan'), response(1))['effort'], 'medium')
        self.assertEqual(route.decide(task('review'), response(2, 2))['effort'], 'high')
        self.assertEqual(route.decide(task('investigation'), response(1, 1))['effort'], 'medium')
        self.assertNotEqual(route.decide(task(), response(1, 0, 'repair'))['effort'], 'low')
        self.assertEqual(route.decide(task(), response(0, 1))['effort'], 'low')

    def test_no_unsafe_downgrade(self):
        t = task('plan')
        for row in t['candidates'][2:]:
            row['remainingPct'] = None
        self.assertIsNone(route.decide(t, response(3)))
        t = task('review')
        t['author'] = 'openai'
        with self.assertRaises(ValueError):
            route.prepare(t)
        t = task()
        t['readiness']['unresolved'] = ['missing input']
        with self.assertRaises(ValueError):
            route.prepare(t)

    def test_grouped_evidence_uses_cost_only_within_quality_margin(self):
        t = task()
        for row, n, total in zip(t['candidates'], [98, 98, 97, 92], [2, 1, 5, 0.1]):
            row.update(scope='task', cohort='test', source='benchmark', revision='v1',
                       unit='usd', assigned=100, accepted=n, total=total)
        self.assertEqual(route.decide(t, response())['effort'], 'medium')
        t['candidates'][0]['accepted'] = 99
        self.assertEqual(route.decide(t, response())['effort'], 'low')
        del t['candidates'][0]['total']
        with self.assertRaises(ValueError):
            route.prepare(t)

    def test_replay_and_invalid_inputs(self):
        t = task()
        record = dict(version=1, task=t, sha256=route.binding(t),
                      response=response(), recommendation=route.decide(t, response()))
        self.assertEqual(route.replay(record)['effort'], 'low')
        record['task']['candidates'][0]['tier'] = 4
        with self.assertRaises(ValueError):
            route.replay(record)
        for bad in [True, -1, 6, float('nan')]:
            r = response()
            r['answers']['depth']['score'] = bad
            with self.assertRaises(ValueError):
                route.decide(task(), r)
        with self.assertRaises(ValueError):
            route.prepare(dict(task(), strategy='unknown'))

    def test_filter_unknown_quota_unsupported_effort_and_reserve(self):
        t = task()
        t['reserve_pct'] = 5
        t['candidates'][0]['remainingPct'] = 4
        t['candidates'][1]['supported_efforts'] = ['low']
        t['candidates'][2]['remainingPct'] = None
        self.assertEqual(route.decide(t, response())['model'], t['candidates'][3]['model'])
        t['candidates'][3]['supported_efforts'] = 'high'
        with self.assertRaises(ValueError):
            route.prepare(t)

    def test_uncertain_direct_edit_does_not_get_low(self):
        r = response()
        r['answers']['depth'].update(score=.4, confidence=.4)
        r['answers']['depth']['probabilities'].update({'0': .6, '1': .4})
        self.assertEqual(route.decide(task(), r)['effort'], 'medium')

    def test_separate_settled_decisions_from_remaining_work(self):
        t = task()
        t['handoff'] = dict(settled='Approved storage format', remaining='Implement the serializer')
        body = route.prepare(t)
        self.assertEqual(body['state']['handoff'], t['handoff'])
        self.assertIn('remaining', body['questions']['depth']['instructions'])
        self.assertEqual(body['questions']['risk'], grouped.QUESTIONS['risk'])
        self.assertNotIn('remaining', route.prepare(task())['questions']['depth']['instructions'])
        for invalid in [None, {}, dict(t['handoff'], remaining=''), dict(t['handoff'], raw='x')]:
            with self.assertRaises(ValueError):
                route.prepare(dict(t, handoff=invalid))

    def test_six_tier_keeps_transition_local_and_uses_exact_target(self):
        for prior, effort in [(4, 'xhigh'), (5, 'max')]:
            t = six_tier_task(unresolved_tier=prior)
            legacy = dict(t, pool='all-pairs-v1', candidates=task('plan')['candidates'])
            del legacy['unresolved_tier']
            self.assertEqual(route.prepare(t), route.prepare(legacy))
            for depth in (0, 2, 4):
                with self.subTest(prior=prior, depth=depth):
                    saved = saved_record(route, t, response(depth))
                    self.assertEqual(saved['version'], 1)
                    self.assertEqual(route.replay(saved), dict(model='codex/gpt-6.3-astra', effort=effort))

    def test_six_tier_refuses_invalid_transition_and_pair_at_binding(self):
        t = six_tier_task(unresolved_tier=4)
        row = t['candidates'][0]
        bad_pairs = [
            dict(row, tier=4), dict(row, tier=5.0), dict(row, effort='max', tier=6, supported_efforts=['max']),
            dict(row, effort='ultra', tier=6, supported_efforts=['ultra']),
            dict(row, model='codex/gpt-6.2-sol'), dict(row, model='codex/gpt-7-astra'),
            dict(row, remainingPct=0), dict(row, supported_efforts=['max']),
        ]
        for bad in [dict(t, candidates=[r]) for r in bad_pairs] + [
            dict(t, evaluation_tier=5), dict(t, unresolved_tier=None),
            dict(t, unresolved_tier=4.0), dict(t, unresolved_tier=True), dict(t, unresolved_tier='4'),
            dict(t, unresolved_tier=6), dict(t, simulation=True), dict(t, pool='all-pairs-v1'),
            dict(task(), evaluation_tier=6), dict(ticket(), pool='all-pairs-v2'),
            dict(ticket(), unresolved_tier=4), dict(six_tier_task(), candidates=[row]),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                route.binding(bad)

    def test_six_tier_live_preflight_stops_on_capacity_change(self):
        from scripts import paseo_pair_catalog
        t = six_tier_task(unresolved_tier=4)
        row = dict(model='codex/gpt-6.3-astra', efforts=['xhigh'], remainingPct=12,
                   modeCeiling='full-access', reviewOnly=True)
        from skills.sdlc.scripts import route_assignment as module
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(paseo_pair_catalog, 'snapshot', return_value=[row]) as snapshot, \
             patch.object(module.router, 'send', return_value=response(3)) as send:
            catalog = Path(tmp) / 'catalog.json'
            catalog.write_text('{}')
            path = Path(tmp) / 'route.json'
            written = module.route(t, path, catalog_path=catalog)
            self.assertEqual(route.replay(written), dict(model=row['model'], effort='xhigh'))
            send.reset_mock()
            snapshot.return_value = [dict(row, efforts=['max'])]
            with self.assertRaises(ValueError):
                module.route(t, path.with_name('bad.json'), catalog_path=catalog)
            send.assert_not_called()
            self.assertFalse(path.with_name('bad.json').exists())

    def test_historical_fable_first_build_keeps_binding_and_standalone_replay(self):
        t = dict(six_tier_task('build', unresolved_tier=4), readiness=ticket()['readiness'])
        t['candidates'].insert(0, dict(t['candidates'][0], model='claude/claude-fable-5-2'))
        record = dict(version=1, task=t, response=response(3),
                      recommendation=dict(model='claude/claude-fable-5-2', effort='xhigh'),
                      sha256='4771edaca5c286b78a4b49e33829ac4f6ce7c4525f0b52332fb4394fe88116a1')
        self.assertEqual(route.replay(record), record['recommendation'])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'route.json'
            path.write_text(json.dumps(record))
            result = subprocess.run([sys.executable, '-B', route.__file__, str(path), '--replay'],
                                    check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), record['recommendation'])

    def test_controls_are_local_bound_and_require_aligned_candidates(self):
        for tier in (5, 6):
            t = six_tier_task(evaluation_tier=tier)
            astra = t['candidates'][0]
            fable = dict(astra, model='antigravity/claude-fable-5-2')
            for pin, row in [('astra', astra), ('fable', fable)]:
                pinned = dict(t, candidates=[row], evaluation_model=pin)
                self.assertEqual(route.prepare(pinned), route.prepare(t))
                self.assertNotEqual(route.binding(pinned),
                                    route.binding(dict(t, candidates=[row])))
                record = saved_record(route, pinned, response(3))
                self.assertEqual(route.replay(record), dict(model=row['model'], effort=row['effort']))
                for invalid in (dict(pinned, evaluation_model=None), dict(pinned, candidates=[astra, fable]),
                                dict(pinned, builder_provider='none'),
                                dict(pinned, pool='all-pairs-v1'), dict(ticket(), evaluation_model=pin)):
                    with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                        route.binding(invalid)
            build = dict(six_tier_task('build', unresolved_tier=tier - 1),
                         readiness=ticket()['readiness'], builder_provider='anthropic', candidates=[fable])
            self.assertEqual(route.replay(saved_record(route, build, response(3)))['model'], fable['model'])
            for invalid in (dict(build, candidates=[astra]), dict(build, builder_provider='google'),
                            dict(build, builder_provider=None), dict(ticket(), builder_provider='none'),
                            dict(build, kind='plan')):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    route.binding(invalid)

    def test_upper_preflight_refuses_stale_order_capacity_and_measured_input(self):
        from scripts import assignment_pool, paseo_pair_catalog
        from skills.sdlc.scripts import route_assignment as module
        astra = dict(model='codex/gpt-6.3-astra', efforts=['xhigh'], remainingPct=12,
                     modeCeiling='full-access')
        fable = dict(astra, model='antigravity/claude-fable-5-2')
        rows = [fable, astra]

        def prepared(kind, **controls):
            audit = assignment_pool.audit(rows, kind, six_tier=True, **controls)
            return dict(six_tier_task(kind, **controls), readiness=ticket()['readiness'],
                        candidates=audit['candidates'])

        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(paseo_pair_catalog, 'snapshot', return_value=rows) as snapshot, \
             patch.object(module.router, 'send', return_value=response(3)) as send:
            catalog = Path(tmp) / 'catalog.json'
            path = Path(tmp) / 'route.json'
            catalog.write_text('{}')
            clean = prepared('build', unresolved_tier=4, builder_provider='none')
            stale = dict(clean, candidates=list(reversed(clean['candidates'])))
            missing = {key: val for key, val in clean.items() if key != 'builder_provider'}
            measured = dict(clean, candidates=[dict(row, unit='credits', assigned=100, accepted=95,
                            total=2 - i, cohort='synthetic', source='synthetic', revision='r1', scope='task')
                            for i, row in enumerate(clean['candidates'])])
            self.assertEqual(route.replay(saved_record(route, measured, response(3)))['model'],
                             fable['model'])
            for invalid in (stale, missing, measured):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    module.route(invalid, path, catalog_path=catalog)
            send.assert_not_called()
            self.assertFalse(path.exists())
            self.assertEqual(module.route(clean, path, catalog_path=catalog)['recommendation']['model'],
                             astra['model'])
            send.reset_mock()
            pinned = prepared('plan', evaluation_tier=5, evaluation_model='astra')
            retained = prepared('build', unresolved_tier=4, builder_provider='openai')
            snapshot.return_value = [fable, dict(astra, remainingPct=0)]
            for task in (pinned, retained, clean):
                with self.subTest(task=task), self.assertRaises(ValueError):
                    module.route(task, path.with_name('stale.json'), catalog_path=catalog)
            send.assert_not_called()
            self.assertFalse(path.with_name('stale.json').exists())

    def test_simulated_or_unchecked_pool_cannot_be_sent(self):
        t = task()
        t['pool'] = 'all-pairs-v1'
        with self.assertRaises(ValueError):
            route.prepare(dict(t, simulation=True))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'task'
            f.write_bytes(route.router.encode(t))
            with patch('sys.argv', ['route', str(f), '--send-to-jev', '--record', str(f)+'.record']), \
                    patch.object(route.router, 'send') as send:
                self.assertEqual(route.main(), 1)
                send.assert_not_called()

class RoleDepthTests(unittest.TestCase):
    def test_role_depth_is_opt_in_and_separate_from_build(self):
        levels = set()
        for role in ('investigation', 'plan', 'review', 'design-review'):
            t = task(role)
            old = route.prepare(t)
            t['rubric'] = 'role-v1'
            new = route.prepare(t)
            self.assertEqual(old['state'], new['state'])
            for key in ('domain', 'risk'):
                self.assertEqual(old['questions'][key], new['questions'][key])
            scale = new['questions']['depth']['criteria']
            self.assertEqual(len(scale), 5)
            self.assertNotEqual(old['questions']['depth']['criteria'], scale)
            levels.add(tuple(scale))
            self.assertEqual(route.decide(t, response(3))['effort'], 'high')
            self.assertEqual(route.decide(t, response(1, 2))['effort'], 'high')
        self.assertEqual(len(levels), 4)

    def test_no_implicit_rubric_or_replay_drift(self):
        t = task('plan')
        t.update(handoff=dict(settled='One contract', remaining='Check calls'))
        before = route.binding(t)
        t['rubric'] = 'role-v1'
        self.assertNotEqual(before, route.binding(t))
        self.assertIn('remaining', route.prepare(t)['questions']['depth']['instructions'])
        del t['rubric']
        self.assertEqual(before, route.binding(t))
        for bad in (dict(t, rubric='unknown'), dict(task(), rubric='role-v1')):
            with self.assertRaises(ValueError):
                route.prepare(bad)


class BuildDepthTests(unittest.TestCase):
    def test_bounded_scope_isolated_and_floors(self):
        t = task()
        original = route.prepare(t)
        brief = dict(t, rubric='build-v1')
        body = route.prepare(brief)
        self.assertEqual(original['state'], body['state'])
        for key in ('domain', 'risk'):
            self.assertEqual(original['questions'][key], body['questions'][key])
        self.assertNotEqual(original['questions']['depth'], body['questions']['depth'])
        self.assertEqual(len(body['questions']['depth']['criteria']), 5)
        self.assertEqual(original, route.prepare(t))
        self.assertEqual(route.decide(brief, response())['effort'], 'low')
        self.assertEqual(route.decide(brief, response(0, 2))['effort'], 'high')
        self.assertEqual(route.decide(brief, response(domain='repair'))['effort'], 'medium')
        with self.assertRaises(ValueError):
            route.prepare(dict(task('plan'), rubric='build-v1'))
        raised = dict(brief, handoff=dict(settled='Fixed API', remaining='Prove complexity'))
        self.assertIn('remaining', route.prepare(raised)['questions']['depth']['instructions'])
        self.assertNotEqual(route.binding(t), route.binding(brief))


class LiveEntryTests(unittest.TestCase):
    def setUp(self):
        from scripts import assignment_pool, paseo_pair_catalog
        from skills.sdlc.scripts import route_assignment

        self.route = route_assignment
        self.rows = [dict(model=row['model'], efforts=row['supported_efforts'], remainingPct=12,
                          modeCeiling='full-access') for row in task()['candidates'][:2]]
        self.task = dict(task(), pool=assignment_pool.VERSION, reserve_pct=5,
                         candidates=assignment_pool.audit(self.rows, 'build', reserve=5)['candidates'])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / 'task.json'
        self.record = Path(tmp.name) / 'route.json'
        self.catalog = Path(tmp.name) / 'catalog.json'
        self.catalog.write_text('{"workers": []}')
        self.snapshot = self.enterContext(patch.object(paseo_pair_catalog, 'snapshot', return_value=self.rows))
        self.send = self.enterContext(patch.object(self.route.router, 'send', return_value=response()))

    def invoke(self, data, *flags, callback=None):
        self.file.write_text(json.dumps(data))
        stdout = io.StringIO()
        with patch('sys.argv', ['route', str(self.file), *flags]), redirect_stdout(stdout), redirect_stderr(io.StringIO()):
            code = self.route.main(callback)
        return code, json.loads(stdout.getvalue())

    def refused(self, data, *catalog, callback=None):
        self.assertEqual(self.invoke(data, '--check', *catalog, callback=callback), (1, None))
        self.assertEqual(self.invoke(data, '--send-to-jev', '--record', str(self.record), *catalog,
                                     callback=callback), (1, None))
        self.send.assert_not_called()
        self.assertFalse(self.record.exists())

    def test_missing_catalog_fixed_pool_and_unchecked_callable(self):
        self.refused(self.task)
        self.refused(self.task, callback=lambda _: None)
        self.refused(task(), '--catalog', str(self.catalog))
        self.refused(dict(self.task, simulation=True), '--catalog', str(self.catalog))
        with self.assertRaises(ValueError):
            self.route.route(self.task, self.record)
        self.send.assert_not_called()
        self.assertFalse(self.record.exists())
        self.snapshot.assert_not_called()

    def test_changed_draft_or_fresh_catalog_stops_before_send(self):
        catalog = ('--catalog', str(self.catalog))
        for change in ({'tier': 4}, {'supported_efforts': ['low', 'high']}):
            with self.subTest(draft=change):
                draft = deepcopy(self.task)
                draft['candidates'][0].update(change)
                self.refused(draft, *catalog)
        for candidates in (self.task['candidates'][1:], self.task['candidates'][::-1]):
            self.refused(dict(self.task, candidates=candidates), *catalog)
        for change in ({'remainingPct': 0}, {'remainingPct': 4}, {'efforts': []}, {'modeCeiling': 'auto'},
                       {'explicitBuilderOnly': True}, {'reviewOnly': True}):
            with self.subTest(runtime=change):
                self.snapshot.return_value = [dict(self.rows[0], **change), self.rows[1]]
                self.refused(self.task, *catalog)
        self.snapshot.return_value = self.rows[1:]
        self.refused(self.task, *catalog)
        self.snapshot.side_effect = ValueError('Cannot refresh Paseo')
        self.refused(self.task, *catalog)

    def test_complete_pool_preflight_send_and_replay(self):
        catalog = ('--catalog', str(self.catalog))
        self.assertEqual(self.invoke(self.task, '--check', *catalog), (0, {'valid': True}))
        self.send.assert_not_called()
        self.assertFalse(self.record.exists())
        result = dict(model='codex/gpt-6-luna', effort='low')
        self.assertEqual(self.invoke(self.task, '--send-to-jev', '--record', str(self.record), *catalog), (0, result))
        self.send.assert_called_once_with(self.route.prepare(self.task))
        self.assertEqual(set(self.send.call_args.args[0]['state']), {'work', 'summary', 'scope', 'checks'})
        self.assertEqual(self.snapshot.call_count, 2)
        saved = json.loads(self.record.read_text())
        self.assertEqual(saved['sha256'], self.route.binding(self.task))
        self.assertEqual(self.invoke(saved, '--replay'), (0, result))
        self.assertEqual(self.snapshot.call_count, 2)
        self.send.assert_called_once()

    def test_unchanged_pool_accepts_fresh_quota_at_reserve(self):
        catalog = ('--catalog', str(self.catalog))
        body = self.route.prepare(self.task)
        binding = self.route.binding(self.task)
        recommendation = dict(model='codex/gpt-6-luna', effort='low')
        for percent in (8, 5):
            with self.subTest(percent=percent):
                self.snapshot.return_value = [dict(self.rows[0], remainingPct=percent), self.rows[1]]
                self.assertEqual(self.invoke(self.task, '--check', *catalog), (0, {'valid': True}))
        self.assertEqual(self.invoke(self.task, '--send-to-jev', '--record', str(self.record), *catalog),
                         (0, recommendation))
        self.send.assert_called_once_with(body)
        receipt = json.loads(self.record.read_text())
        self.assertEqual(receipt['task'], self.task)
        self.assertEqual(receipt['sha256'], binding)
        self.snapshot.side_effect = AssertionError('Replay needs no inventory')
        self.assertEqual(self.invoke(receipt, '--replay'), (0, recommendation))

    def test_both_quota_projections_must_be_valid_and_eligible(self):
        catalog = ('--catalog', str(self.catalog))
        for value in (4.99, 0, None, True, '12', 101, -1, float('inf'), float('nan')):
            with self.subTest(value=value):
                self.snapshot.return_value = self.rows
                draft = deepcopy(self.task)
                draft['candidates'][0]['remainingPct'] = value
                self.refused(draft, *catalog)
                self.snapshot.return_value = [dict(self.rows[0], remainingPct=value), self.rows[1]]
                self.refused(self.task, *catalog)
        draft = deepcopy(self.task)
        del draft['candidates'][0]['remainingPct']
        self.snapshot.return_value = self.rows
        self.refused(draft, *catalog)
        fresh = dict(self.rows[0])
        del fresh['remainingPct']
        self.snapshot.return_value = [fresh, self.rows[1]]
        self.refused(self.task, *catalog)
        self.snapshot.return_value = self.rows + [
            dict(self.rows[0], model='codex/gpt-6.2-sol', efforts=['high'])]
        self.refused(self.task, *catalog)

    def test_capture_only_observed_jev_input_on_hold(self):
        self.send.return_value = dict(response(3), usage=dict(input_tokens=192, output_tokens=31, other='private'))
        self.assertEqual(self.invoke(self.task, '--send-to-jev', '--record', str(self.record),
                                     '--catalog', str(self.catalog)), (1, None))
        row = json.loads(self.record.read_text())
        self.assertEqual(row['jev_input_tokens'], 192)
        self.assertNotIn('private', str(row))
        self.assertEqual(self.invoke(row, '--replay'), (1, None))

    def test_expired_evidence_blocks_live_but_replays_the_record(self):
        from datetime import date

        comparisons = [dict(model=row['model'], effort=row['effort'], score=80, usd=.1, fallback='off')
                       for row in self.task['candidates']]
        draft = dict(self.task, evidence=dict(version=2, role='build', domain='logic', external=[
            dict(source='https://example.org/evaluation', revision='example-v1', unit='task', results=comparisons)
        ], as_of='2026-01-01', expires='2026-01-31'))
        with patch.object(self.route.grouped.pair_evidence, 'date', wraps=date) as clock:
            clock.today.return_value = date(2026, 2, 1)
            self.refused(draft, '--catalog', str(self.catalog))
        recommendation = self.route.decide(draft, response())
        record = dict(version=1, task=draft, sha256=self.route.binding(draft),
                      response=response(), recommendation=recommendation)
        self.assertEqual(self.invoke(record, '--replay'), (0, recommendation))
        self.snapshot.assert_not_called()

    def test_legacy_metadata_uses_legacy_preflight_send_and_replay(self):
        legacy = ticket()
        decorated = dict(legacy, rubric='role-v1', evidence={}, pool='all-pairs-v1', simulation=True)
        body = self.route.prepare(legacy)
        self.assertEqual(self.route.prepare(decorated), body)
        self.send.return_value = dict(model=body['model'], answers={'pick': dict(
            type='choice', choice='c0', confidence=1,
            probabilities={k: float(k == 'c0') for k in body['questions']['pick']['criteria']})})
        result = self.route.decide(legacy, self.send.return_value)
        checked = []
        self.assertEqual(self.invoke(decorated, '--check', callback=checked.append), (0, {'valid': True}))
        self.assertEqual(self.invoke(decorated, '--send-to-jev', '--record', str(self.record),
                                     callback=checked.append), (0, result))
        self.assertEqual(checked, [decorated, decorated])
        self.send.assert_called_once_with(body)
        self.snapshot.assert_not_called()
        self.assertEqual(self.invoke(json.loads(self.record.read_text()), '--replay'), (0, result))
