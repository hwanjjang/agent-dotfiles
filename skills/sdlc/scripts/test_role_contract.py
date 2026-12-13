"""Role contract (2026-12-13): a separately routed builder, never the coordinator, finishes a PR build."""
import copy
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import sdlc_state as s
from test_paired_review import fixture
from test_route_assignment import routed_fixture

COORDINATOR = 'coordinator-context'
BUILDER = 'builder-context'
MODEL = 'codex/gpt-6.2-sol'
OTHER_OPENAI_MODEL = 'codex/gpt-6.3-astra'
SUMMARY = 'Separate the coordinator from the builder'
ROUTING_REFERENCE = Path(s.__file__).parent.parent / 'references/assignment-routing.md'
_names = itertools.count(1)


def jev_response(count, confidence=.9):
    """Synthetic Jev answer that picks the first candidate; low confidence abstains."""
    probabilities = {f'c{i}': 0.0 for i in range(count)}
    probabilities.update(c0=.9, unknown=.1)
    return dict(model='jev-1.14.0', answers=dict(pick=dict(
        type='choice', choice='c0', confidence=confidence, probabilities=probabilities)))


def build_assignment(task_id, plan_iteration, unit=None, split=False, candidates=None, revision=None):
    task = dict(kind='build', task_id=unit or task_id,
                revision=revision if revision is not None else f'{task_id}@plan-{plan_iteration}',
                summary=SUMMARY, checks=['A coordinator-authored build fails the gate'], scope='task',
                readiness=dict(outcome='PASS', inputs='spec revision 3', ownership='validator and its tests',
                               failure_check='coordinator author exits 2', verification='run the role contract tests',
                               dependencies=[], unresolved=[], split=split),
                candidates=candidates or [dict(model=MODEL, effort=e, capabilities='Can run the SDLC suites')
                                          for e in ('medium', 'high')])
    if split:
        task['readiness'].update(parent='org/repo#1', child=unit, linked=True)
    return task


def write_route(root, task, confidence=.9):
    """Create a build route record offline, as the router would after a live call."""
    import route_assignment as router
    root = Path(root)
    path = root / f'route-build-{next(_names)}.json'
    with patch.object(router.router, 'send', return_value=jev_response(len(task['candidates']), confidence)):
        router.route(task, path)
    return dict(kind='jev-route', path=path.name, sha256=s.digest(path))


def build_route(root, task_id, plan_iteration, *, unit=None, split=False, candidates=None, revision=None,
                confidence=.9):
    return write_route(root, build_assignment(task_id, plan_iteration, unit, split, candidates, revision), confidence)


def role_parts(root, task_id, plan_iteration, coordinator=COORDINATOR, **route_args):
    """Return the coordinator part and the author route reference a marked build receipt needs."""
    return dict(context_id=coordinator), build_route(root, task_id, plan_iteration, **route_args)


def add_build_route(root, task, receipt, coordinator=COORDINATOR):
    """Shared fixture helper: bind a build receipt on a marked task to an offline route.

    The route recommends exactly the receipt author's model and effort and names the
    task's latest completed plan iteration. Unmarked states are left untouched.
    """
    state = s.load(root, task)
    if 'role_contract' not in state:
        return receipt
    author = receipt['author']
    plan = state['stages']['plan']['history'][-1]['iteration']
    candidates = [dict(model=author['model'], effort=author['effort'], capabilities='Fixture builder')]
    coordinator_part, route = role_parts(root, task, plan, coordinator, candidates=candidates)
    receipt['coordinator'] = coordinator_part
    author['route'] = route
    return receipt


class RoleContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    # Fixture driver -------------------------------------------------------

    def ref(self, name, value, kind=None):
        path = self.root / name
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        return dict(kind=kind or name, path=name, sha256=s.digest(path))

    def receipt(self, task, stage, outputs=(), decision='PROCEED', **fields):
        state = s.load(self.root, task)
        n = state['stages'][stage]['iterations_started']
        supplied = {r['kind'] for r in outputs}
        own = [self.ref(f'{task}-{kind}-{n}-{next(_names)}.txt', b'Fixture stage evidence', kind)
               for kind in s.OUTPUTS[stage] if kind not in supplied]
        return dict(iteration=n, decision=decision, reason='Fixture evidence assessed',
                    authority_source='test fixture only', candidate='candidate', next_action='Next stage',
                    inputs=s.required_inputs(state, stage), outputs=[*own, *outputs],
                    assessment=dict(assessor='coordinator', summary='Fixture checked', criteria=['AC1'])) | fields

    def complete(self, task, stage):
        s.begin(self.root, task, stage, f'Run {stage}')
        fields, outputs = {}, []
        if stage == 'plan':
            outputs.append(self.ref(f'{task}-scenarios-{next(_names)}.json', dict(scenarios=[dict(
                id='S1', user='Coordinator', goal='Record a routed build', prerequisites='Plan complete',
                steps=['Finish the build'], expected='Gate decides', failure='Wrong author accepted',
                criteria=['AC1'])]), 'user-scenarios'))
            fields['design_review'] = dict(status='skipped', skip_reason='Fixture with all triggers false',
                                           skip_criteria_checked={k: False for k in s.DESIGN_REVIEW_SKIP_CRITERIA})
        s.finish(self.root, task, stage, self.receipt(task, stage, outputs, **fields))

    def new_task(self, task='task', endpoint='main', kind='behavior', plan_runs=1):
        s.initialize(self.root, task, 'implementation', kind, endpoint, ['AC1'])
        s.skip(self.root, task, 'design', 'No structural change')
        for stage in ('triage', 'intent', 'investigation', 'spec', 'plan'):
            self.complete(task, stage)
        for _ in range(plan_runs - 1):
            self.complete(task, 'plan')
        self.complete(task, 'test-design')

    def reenter_plan(self, task='task'):
        self.complete(task, 'plan')
        self.complete(task, 'test-design')

    def author(self, route=None, context=BUILDER, model=MODEL, effort='medium', **extra):
        value = dict(provider='openai', account='builder', context_id=context, model=model, effort=effort, **extra)
        if route is not None:
            value['route'] = route
        return value

    def build(self, task='task', author=None, coordinator=COORDINATOR, candidate='candidate', decision='PROCEED',
              change=None):
        change = change or self.ref(f'{task}-{candidate}-{next(_names)}.diff', b'+change', 'change-record')
        fields = dict(author=author, candidate=candidate)
        if coordinator is not None:
            fields['coordinator'] = dict(context_id=coordinator)
        return self.receipt(task, 'build', [change], decision=decision, **fields)

    def finish_build(self, receipt, task='task'):
        return s.finish(self.root, task, 'build', receipt)

    def rejects(self, receipt, pattern=None, task='task', cause=None):
        with self.assertRaises(s.GateError) as caught:
            self.finish_build(receipt, task)
        if pattern:
            self.assertRegex(str(caught.exception), pattern)
        if cause:
            self.assertRegex(f'{type(caught.exception.__cause__).__name__}: {caught.exception.__cause__}', cause)
        self.assertEqual(s.load(self.root, task)['stages']['build']['status'], 'running')
        return str(caught.exception)

    def cli(self, *args, task='task'):
        return subprocess.run([sys.executable, '-B', str(Path(s.__file__)), *args, '--root', str(self.root),
                               '--task', task], text=True, capture_output=True)

    def cli_finish_build(self, receipt, task='task'):
        path = self.root / f'{task}-cli-receipt-{next(_names)}.json'
        path.write_text(json.dumps(receipt))
        return self.cli('finish', '--stage', 'build', '--receipt', str(path), task=task)

    def started(self, task='task', **task_args):
        self.new_task(task, **task_args)
        s.begin(self.root, task, 'build', 'Build the plan')

    def unmark(self, task='task'):
        state = s.load(self.root, task)
        state.pop('role_contract', None)
        s.atomic_json(s.state_path(self.root, task), state)

    # Marker, load, compatibility -----------------------------------------

    def test_init_records_marker_on_pr_endpoints(self):
        for endpoint in ('pr', 'pre-merge', 'main'):
            state = s.initialize(self.root, f'ep-{endpoint}', 'implementation', 'behavior', endpoint, ['AC1'])
            self.assertEqual(state.get('role_contract'), '2026-12-13')
            self.assertEqual(s.load(self.root, f'ep-{endpoint}').get('role_contract'), '2026-12-13')
        result = self.cli('init', '--mode', 'implementation', '--change-kind', 'behavior', '--endpoint', 'pr',
                          '--criteria', 'AC1', task='cli-task')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['result'].get('role_contract'), '2026-12-13')

    def test_no_marker_on_local_and_non_implementation_routes(self):
        for i, mode in enumerate(('implementation', 'review-only', 'plan-only')):
            state = s.initialize(self.root, f'local-{i}', mode, 'behavior', 'local', ['AC1'])
            self.assertNotIn('role_contract', state)

    def test_load_rejects_unknown_marker_value(self):
        s.initialize(self.root, 'task', 'implementation', 'behavior', 'pr', ['AC1'])
        path = s.state_path(self.root, 'task')
        original = json.loads(path.read_text())
        for bad in ('2026-12-12', '', 1, 'x'):
            with self.subTest(value=bad):
                s.atomic_json(path, dict(original, role_contract=bad))
                with self.assertRaisesRegex(s.GateError, 'role contract'):
                    s.load(self.root, 'task')
        # An explicit null reads as absent, as for the neighbouring markers.
        s.atomic_json(path, dict(original, role_contract=None))
        s.load(self.root, 'task')

    def test_load_requires_paired_policy_with_marker(self):
        s.initialize(self.root, 'task', 'implementation', 'behavior', 'pr', ['AC1'])
        state = s.load(self.root, 'task')
        state.pop('reviewer_policy')
        state['events'][0].pop('reviewer_policy')
        s.atomic_json(s.state_path(self.root, 'task'), state)
        with self.assertRaisesRegex(s.GateError, 'role contract'):
            s.load(self.root, 'task')

    def test_upgrade_review_workflow_does_not_add_marker(self):
        s.initialize(self.root, 'task', 'implementation', 'behavior', 'pr', ['AC1'])
        state = s.load(self.root, 'task')
        for key in ('review_workflow', 'reviewer_policy', 'design_review_gate', 'role_contract'):
            state.pop(key, None)
        state['events'][0].pop('reviewer_policy')
        state['stages']['independent-verification'].update(applicable=True, status='pending', reason='')
        s.atomic_json(s.state_path(self.root, 'task'), state)
        upgraded = s.upgrade_review_workflow(self.root, 'task', 'Fixture workflow adoption')
        self.assertEqual(upgraded.get('review_workflow'), '2026-10-01')
        self.assertNotIn('role_contract', upgraded)
        self.assertNotIn('role_contract', s.load(self.root, 'task'))

    def test_unmarked_state_accepts_previous_receipt(self):
        self.started()
        self.unmark()
        previous = self.build(author=self.author(context=COORDINATOR), coordinator=None)
        self.assertEqual(self.finish_build(previous)['status'], 'complete')
        self.started('cli-old')
        self.unmark('cli-old')
        result = self.cli_finish_build(self.build('cli-old', author=self.author(), coordinator=None), 'cli-old')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unmarked_state_keeps_existing_build_messages(self):
        self.started()
        self.unmark()
        author = self.author()
        author.pop('account')
        with self.assertRaisesRegex(s.GateError, '^Missing author identity$'):
            self.finish_build(self.build(author=author, coordinator=None))
        receipt = self.build(author=self.author(), coordinator=None)
        receipt['outputs'].append(self.ref('second.diff', b'+other', 'change-record'))
        with self.assertRaisesRegex(s.GateError, '^Supply one complete change-record for review$'):
            self.finish_build(receipt)

    # Failure table --------------------------------------------------------

    def test_distinct_builder_with_matching_route_accepted(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        self.assertEqual(self.finish_build(self.build(author=self.author(route)))['status'], 'complete')
        self.started('cli-new')
        route = build_route(self.root, 'cli-new', 1)
        result = self.cli_finish_build(self.build('cli-new', author=self.author(route)), 'cli-new')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_author_equals_coordinator_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        self.rejects(self.build(author=self.author(route, context=COORDINATOR)), 'coordinator')
        result = self.cli_finish_build(self.build(author=self.author(route, context=COORDINATOR)))
        self.assertEqual(result.returncode, 2)
        self.assertRegex(json.loads(result.stderr)['error'], 'coordinator')
        self.assertEqual(s.load(self.root, 'task')['stages']['build']['status'], 'running')
        # A lawful receipt still finishes the same running attempt.
        self.assertEqual(self.finish_build(self.build(author=self.author(route)))['status'], 'complete')

    def test_author_equals_coordinator_after_trimming(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        self.rejects(self.build(author=self.author(route, context=f' {COORDINATOR} ')), 'coordinator')
        self.rejects(self.build(author=self.author(route), coordinator=f'{BUILDER}\n'), 'coordinator')

    def test_contributor_equals_coordinator_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        author = self.author(route, contributing_contexts=['helper-context', COORDINATOR],
                             contributing_providers=['openai', 'openai'])
        self.rejects(self.build(author=author), 'coordinator')

    def test_padded_contributor_equals_coordinator_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        author = self.author(route, contributing_contexts=['helper-context', f' {COORDINATOR}\n'],
                             contributing_providers=['openai', 'openai'])
        self.rejects(self.build(author=author), '^The coordinator context cannot author or contribute to the build$')

    def test_missing_coordinator_context_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        base = self.build(author=self.author(route))
        for label, value in [('absent', ...), ('not-object', 'coordinator-context'), ('no-id', {}),
                             ('empty', {'context_id': ''}), ('blank', {'context_id': '  '}),
                             ('non-string', {'context_id': 7})]:
            with self.subTest(case=label):
                receipt = copy.deepcopy(base)
                if value is ...:
                    receipt.pop('coordinator')
                else:
                    receipt['coordinator'] = value
                self.rejects(receipt, 'coordinator context')

    def test_route_reference_rejections(self):
        import route_assignment as router
        self.started()
        good = build_route(self.root, 'task', 1)
        record = json.loads((self.root / good['path']).read_text())

        def variant(name, data):
            return self.ref(name, data if isinstance(data, bytes) else router.router.encode(data), 'jev-route')

        edited = copy.deepcopy(record)
        edited['task']['summary'] = 'Edited after routing'
        changed = copy.deepcopy(record)
        changed['recommendation']['effort'] = 'high'
        review_task = dict(kind='review', task_id='candidate', revision='task@plan-1', summary=SUMMARY,
                           checks=['Review the change'], scope='task', author='openai', provider='anthropic',
                           candidates=[dict(model='claude/claude-sonnet-5-5', effort='medium',
                                            capabilities='Can review the diff')])
        missing, invalid = '^Missing build route evidence$', '^Invalid build route evidence$'
        cases = {
            'missing': (None, missing, None),
            'wrong-kind': (dict(good, kind='route'), missing, None),
            'outside-root': (dict(good, path='../route.json'), invalid, 'Path escapes repository'),
            'missing-file': (dict(good, path='absent-route.json'), invalid, 'Missing/empty artifact'),
            'digest-mismatch': (dict(good, sha256='0' * 64), invalid, 'Stale artifact'),
            'stale-record': (variant('stale-route.json', edited), invalid, 'Stale route'),
            'changed-decision': (variant('changed-route.json', changed), invalid, 'Changed decision'),
            'unparsable': (variant('broken-route.json', b'{"version": 1'), invalid, 'JSONDecodeError'),
            'review-route': (write_route(self.root, review_task), '^Build route evidence is not a build assignment$', None),
        }
        for label, (ref, pattern, cause) in cases.items():
            with self.subTest(case=label):
                self.rejects(self.build(author=self.author(ref)), pattern, cause=cause)

    def test_review_route_recommending_the_builder_pair_rejected(self):
        # Matches revision, model and effort, so only the build-kind check rejects it.
        self.started()
        review_task = dict(kind='review', task_id='candidate', revision='task@plan-1', summary=SUMMARY,
                           checks=['Review the change'], scope='task', author='anthropic', provider='openai',
                           candidates=[dict(model=MODEL, effort='medium', capabilities='Can review the diff')])
        route = write_route(self.root, review_task)
        self.assertEqual(json.loads((self.root / route['path']).read_text())['recommendation'],
                         dict(model=MODEL, effort='medium'))
        self.rejects(self.build(author=self.author(route)), '^Build route evidence is not a build assignment$')

    def test_valid_route_outside_the_root_rejected(self):
        # A correctly hashed, otherwise valid build route in a sibling directory: only containment rejects it.
        self.started()
        sibling = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(sibling.cleanup)
        outside = build_route(sibling.name, 'task', 1)
        route = dict(outside, path=f'../{Path(sibling.name).name}/{outside["path"]}')
        self.rejects(self.build(author=self.author(route)), '^Invalid build route evidence$',
                     cause='^GateError: Path escapes repository$')

    def test_looping_route_path_rejected(self):
        self.started()
        (self.root / 'loop-route.json').symlink_to('loop-route.json')
        route = dict(kind='jev-route', path='loop-route.json', sha256='0' * 64)
        receipt = self.build(author=self.author(route))
        # The chained cause depends on the interpreter (Path.resolve raises RuntimeError on 3.11,
        # 3.14 returns the path and the artifact check fails), so assert the public behavior only.
        self.rejects(copy.deepcopy(receipt), '^Invalid build route evidence$')
        result = self.cli_finish_build(receipt)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(json.loads(result.stderr), {'event': 'finish', 'error': 'Invalid build route evidence'})
        self.assertNotIn(str(self.root.resolve()), result.stderr)
        self.assertEqual(s.load(self.root, 'task')['stages']['build']['status'], 'running')

    def test_route_for_other_task_rejected(self):
        self.started()
        self.rejects(self.build(author=self.author(build_route(self.root, 'other-task', 1))), 'route')

    def test_route_for_earlier_plan_iteration_rejected(self):
        self.started(plan_runs=2)
        self.rejects(self.build(author=self.author(build_route(self.root, 'task', 1))), 'route')
        self.assertEqual(self.finish_build(self.build(author=self.author(build_route(self.root, 'task', 2))))
                         ['status'], 'complete')

    def test_route_revision_malformed_rejected(self):
        self.started()
        for revision in ('task', 'task@plan-', 'task@plan-01', 'task@plan-1 ', 'Task@plan-1'):
            with self.subTest(revision=revision):
                route = build_route(self.root, 'task', 1, revision=revision)
                self.rejects(self.build(author=self.author(route)), 'route')

    def test_split_unit_route_accepted(self):
        self.started()
        other = build_route(self.root, 'other-task', 1, unit='org/repo#2', split=True)
        self.rejects(self.build(author=self.author(other)), 'route')
        split = build_route(self.root, 'task', 1, unit='org/repo#2', split=True)
        record = json.loads((self.root / split['path']).read_text())
        self.assertEqual(record['task']['task_id'], 'org/repo#2')
        self.assertEqual(self.finish_build(self.build(author=self.author(split)))['status'], 'complete')

    def test_marked_nonproceed_build_without_route_accepted(self):
        for decision in ('BLOCKED', 'NEEDS_HUMAN'):
            with self.subTest(decision=decision):
                task = decision.lower().replace('_', '-')
                self.started(task)
                receipt = self.build(task, author=self.author(context=COORDINATOR), coordinator=None,
                                     decision=decision)
                self.assertEqual(self.finish_build(receipt, task)['status'], 'blocked')

    def test_route_model_or_effort_mismatch_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        for label, author in [('effort', self.author(route, effort='high')),
                              ('model', self.author(route, model=OTHER_OPENAI_MODEL))]:
            with self.subTest(case=label):
                self.rejects(self.build(author=author), 'model or effort')

    def test_route_without_recommendation_rejected(self):
        self.started()
        route = build_route(self.root, 'task', 1, confidence=.1)
        record = json.loads((self.root / route['path']).read_text())
        self.assertIsNone(record['recommendation'])
        self.rejects(self.build(author=self.author(route)), '^Build route has no recommendation$')

    def test_abstaining_route_reports_its_own_failure_through_cli(self):
        self.started()
        route = build_route(self.root, 'task', 1, confidence=.1)
        result = self.cli_finish_build(self.build(author=self.author(route)))
        self.assertEqual(result.returncode, 2, result.stderr)
        error = json.loads(result.stderr)['error']
        self.assertEqual(error, 'Build route has no recommendation')
        self.assertNotIn('model or effort', error)
        self.assertEqual(s.load(self.root, 'task')['stages']['build']['status'], 'running')

    def test_failure_messages_do_not_print_route_contents(self):
        import route_assignment as router
        self.started()
        good = build_route(self.root, 'task', 1)
        record = json.loads((self.root / good['path']).read_text())
        edited = copy.deepcopy(record)
        edited['task']['summary'] = 'Edited after routing'
        stale = self.ref('stale-route.json', router.router.encode(edited), 'jev-route')
        other = build_route(self.root, 'other-task', 1)
        forbidden = [SUMMARY, 'Edited after routing', 'coordinator-authored build fails', 'task@plan-1',
                     'other-task@plan-1', MODEL, 'spec revision 3']
        for label, author in [('stale', self.author(stale)), ('other-task', self.author(other)),
                              ('mismatch', self.author(good, effort='high'))]:
            with self.subTest(case=label):
                message = self.rejects(self.build(author=author))
                for text in forbidden:
                    self.assertNotIn(text, message)

    # Scenarios ------------------------------------------------------------

    def test_correction_reuses_route_on_unchanged_plan(self):
        self.started()
        route = build_route(self.root, 'task', 1)
        self.finish_build(self.build(author=self.author(route)))
        s.begin(self.root, 'task', 'build', 'Apply the selected review findings')
        for label, author in [('model', self.author(route, model=OTHER_OPENAI_MODEL)),
                              ('effort', self.author(route, effort='high')),
                              ('coordinator', self.author(route, context=COORDINATOR))]:
            with self.subTest(case=label):
                self.rejects(self.build(author=author, candidate='fixed'))
        renewed = self.finish_build(self.build(author=self.author(route), candidate='fixed'))
        self.assertEqual((renewed['status'], renewed['iterations_started']), ('complete', 2))

    def test_review_author_must_carry_route(self):
        build_fixture, pair = routed_fixture(self.root)
        change = next(r for r in build_fixture['outputs'] if r['kind'] == 'change-record')
        self.started(kind='non-executable')
        author = self.author(build_route(self.root, 'task', 1))
        self.finish_build(self.build(author=author, change=change))
        s.begin(self.root, 'task', 'self-verification', 'Check the candidate')
        log = self.ref('content-check.txt', b'Checked', 'execution-log')
        results = dict(candidate='candidate', scenarios=[], not_applicable_reason='Fixture',
                       runs=[dict(id='doc1', phase='document', candidate='candidate', command='check',
                                  environment='temp', observed='ok', evidence=log['path'], exit_code=0,
                                  status='passed')])
        docs = dict(checked=True, summary='No product change', new_feature=False, ux_ui_changed=False,
                    updates=[], manual=None)
        s.finish(self.root, 'task', 'self-verification', self.receipt('task', 'self-verification', [
            log, self.ref('results.json', results, 'test-results'), self.ref('docs.json', docs, 'documentation')]))
        s.begin(self.root, 'task', 'pr-review', 'Review the candidate')
        without_route = copy.deepcopy(pair)
        without_route['author'] = {k: v for k, v in author.items() if k != 'route'}
        with self.assertRaisesRegex(s.GateError, '^Review policy or author differs from build$'):
            s.finish(self.root, 'task', 'pr-review', self.receipt('task', 'pr-review', review=without_route))
        pair['author'] = copy.deepcopy(author)
        done = s.finish(self.root, 'task', 'pr-review', self.receipt('task', 'pr-review', review=pair))
        self.assertEqual(done['status'], 'complete')

    def test_plan_reentry_invalidates_earlier_route(self):
        self.started()
        earlier = build_route(self.root, 'task', 1)
        self.finish_build(self.build(author=self.author(earlier)))
        self.reenter_plan()
        state = s.load(self.root, 'task')
        self.assertEqual(state['stages']['plan']['iterations_started'], 2)
        s.begin(self.root, 'task', 'build', 'Build the changed plan')
        self.rejects(self.build(author=self.author(earlier)), 'route')
        fresh = build_route(self.root, 'task', 2)
        self.assertEqual(self.finish_build(self.build(author=self.author(fresh)))['status'], 'complete')

    def test_shared_helper_binds_existing_style_receipt(self):
        self.started()
        receipt = add_build_route(self.root, 'task', self.build(author=self.author(effort='high'), coordinator=None))
        self.assertEqual(receipt['coordinator'], dict(context_id=COORDINATOR))
        self.assertEqual(self.finish_build(receipt)['status'], 'complete')
        self.started('old')
        self.unmark('old')
        previous = self.build('old', author=self.author(), coordinator=None)
        self.assertEqual(add_build_route(self.root, 'old', copy.deepcopy(previous)), previous)

    def test_routing_reference_build_example_passes_gate(self):
        import route_assignment as router
        text = ROUTING_REFERENCE.read_text()
        section = text[text.index('## Input'):]
        example = json.loads(re.search(r'```json\n(.*?)\n```', section, re.S).group(1))
        self.assertEqual(example['kind'], 'build')
        match = re.fullmatch(r'([a-z0-9][a-z0-9_-]{0,95})@plan-([1-9][0-9]*)', example['revision'])
        self.assertIsNotNone(match, 'The build example must name <SDLC task ID>@plan-<n>')
        task, iteration = match.group(1), int(match.group(2))
        router.prepare(example)
        route = write_route(self.root, example)
        pair = router.replay(json.loads((self.root / route['path']).read_text()))
        self.assertEqual(pair, {k: example['candidates'][0][k] for k in ('model', 'effort')})
        self.new_task(task, plan_runs=iteration)
        s.begin(self.root, task, 'build', 'Build the documented example')
        author = self.author(route, model=pair['model'], effort=pair['effort'])
        self.assertEqual(self.finish_build(self.build(task, author=author), task)['status'], 'complete')
        self.reenter_plan(task)
        s.begin(self.root, task, 'build', 'Build after the plan changed')
        self.rejects(self.build(task, author=author), 'route', task)


if __name__ == '__main__':
    unittest.main()
