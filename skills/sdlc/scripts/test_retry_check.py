"""Issue 138: the per-task iteration limit, the retry check marker, the gate and its facts.

Test groups follow the plan of issue 138: T1 (new-task limit), T2 (recorded limits),
T6 (answers at begin), T7 and T8 (facts), T9 (pending re-examination), T10 (order of
checks), T11 (unreadable records) and T12 (marker scope). All data is synthetic.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import route_assignment as router
import sdlc_state as s
from test_paired_review import legacy_state

SUMMARY = 'Narrow the reference sentence; no code change.'
CHOICES = ('continue', 'reexamine', 'human', 'unknown')
AT = '2026-12-13T00:00:00+00:00'
SENTINEL = '/sentinel/private-location-7f3a'


def canonical(receipt):
    return hashlib.sha256(json.dumps(receipt, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def jev(choice, confidence=.9):
    rest = [k for k in CHOICES if k != choice]
    share = round((1 - confidence) / len(rest), 6)
    probabilities = {k: share for k in rest}
    probabilities[choice] = round(1 - share * len(rest), 6)
    return dict(model='jev-1.14.0', answers=dict(decide=dict(
        type='choice', choice=choice, confidence=confidence, probabilities=probabilities)))


def scenarios():
    return dict(scenarios=[dict(id='S1', user='Reader', goal='Read fixture', prerequisites='Fixture available',
                                steps=['Open fixture'], expected='Text visible', failure='Missing text reported',
                                criteria=['AC1'])])


SKIPPED_DESIGN_REVIEW = dict(
    status='skipped', skip_reason='Synthetic fixture without a design stage; every trigger is false',
    skip_criteria_checked={k: False for k in s.DESIGN_REVIEW_SKIP_CRITERIA})


class GateCase(unittest.TestCase):
    """Drive real tasks through the state helper with synthetic, offline evidence."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.files = 0

    # --- fixtures -------------------------------------------------------------------------
    def init(self, task='task', endpoint='pr', mode='implementation', kind='non-executable'):
        return s.initialize(self.root, task, mode, kind, endpoint, ['AC1'])

    def ref(self, kind, content=None, name=None):
        self.files += 1
        name = name or f'files/{self.files}-{kind}.txt'
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            content = f'Synthetic {kind} content {self.files}'
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return dict(kind=kind, path=name, sha256=s.digest(path))

    def current(self, stage, task='task'):
        return s.load(self.root, task)['stages'][stage]['iterations_started']

    def begin(self, stage, task='task', resolution=None, retry=None):
        kwargs = {}
        if resolution is not None:
            kwargs['resolution'] = resolution
        if retry is not None:
            kwargs['retry_decision'] = retry
        return s.begin(self.root, task, stage, f'Synthetic {stage} attempt', **kwargs)

    def block(self, stage, decision='BLOCKED', task='task', **fields):
        receipt = dict(iteration=self.current(stage, task), decision=decision, reason='Synthetic failure',
                       authority_source='test fixture', candidate='candidate', next_action='Decide', **fields)
        s.finish(self.root, task, stage, receipt)
        return receipt

    def default_outputs(self, stage):
        refs = [self.ref(kind) for kind in s.OUTPUTS[stage]]
        if stage == 'plan':
            refs.append(self.ref('user-scenarios', json.dumps(scenarios())))
        return refs

    def proceed(self, stage, task='task', outputs=None, **fields):
        state = s.load(self.root, task)
        if stage == 'plan':
            fields.setdefault('design_review', SKIPPED_DESIGN_REVIEW)
        receipt = dict(iteration=state['stages'][stage]['iterations_started'], decision='PROCEED',
                       reason='Synthetic evidence assessed', authority_source='test fixture',
                       candidate='candidate', next_action='Continue', inputs=s.required_inputs(state, stage),
                       outputs=self.default_outputs(stage) if outputs is None else outputs,
                       assessment=dict(assessor='test', summary='Synthetic check', criteria=['AC1']), **fields)
        s.finish(self.root, task, stage, receipt)
        return receipt

    def complete(self, *stages, task='task'):
        for stage in stages:
            self.begin(stage, task)
            self.proceed(stage, task)

    def failed_task(self, task='task', stage='spec', decision='BLOCKED', **fields):
        """A marker task whose stages before `stage` succeeded and whose `stage` attempt failed."""
        self.init(task)
        for prior in ('triage', 'intent', 'investigation', 'spec', 'design'):
            if prior == stage:
                break
            self.complete(prior, task=task)
        self.begin(stage, task)
        return self.block(stage, decision, task, **fields)

    def record(self, choice='continue', task='task', facts=None, confidence=.9):
        """Write a retry-decision route record with a stubbed send; return its relative path."""
        if facts is None:
            facts = s.retry_facts(s.load(self.root, task))
        self.files += 1
        relative = f'decisions/{self.files}-{choice}.json'
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(router.router, 'send', return_value=jev(choice, confidence)) as send:
            router.route(dict(kind='retry-decision', summary=SUMMARY, facts=facts), path)
            send.assert_called_once()
        return relative

    def build_record(self):
        """A valid route record of another kind (build), for the wrong-kind check."""
        from test_route_assignment import ticket, response
        self.files += 1
        relative = f'decisions/{self.files}-build.json'
        with patch.object(router.router, 'send', return_value=response()):
            router.route(ticket(), self.root / relative)
        return relative

    def raw(self, task='task'):
        return s.state_path(self.root, task).read_bytes()

    def refused(self, pattern, stage, task='task', **kwargs):
        before = self.raw(task)
        with self.assertRaisesRegex(s.GateError, pattern) as caught:
            self.begin(stage, task, **kwargs)
        self.assertEqual(self.raw(task), before, 'A refused begin must not write the state')
        return str(caught.exception)

    def cli(self, command, *args, task='task'):
        return subprocess.run([sys.executable, str(Path(s.__file__)), command, '--root', str(self.root),
                               '--task', task, *map(str, args)], text=True, capture_output=True)

    def last_event(self, task='task'):
        return s.load(self.root, task)['events'][-1]


class NewTaskLimitTests(GateCase):
    """T1 (AC1): new tasks record limit 5; the sixth attempt is refused."""

    def assert_no_ordinal(self, message):
        self.assertIsNone(re.search(r'\d+(st|nd|rd|th)\b', message), message)

    def test_new_task_records_five_and_refuses_the_sixth_attempt(self):
        state = self.init(endpoint='local', kind='behavior')
        self.assertEqual({r['iteration_limit'] for r in state['stages'].values()}, {5})
        for attempt in range(1, 6):
            self.begin('triage')
            self.block('triage')
        triage = s.load(self.root, 'task')['stages']['triage']
        self.assertEqual(triage['reason'], 'iteration-limit-reached')
        self.assertEqual(triage['iterations_started'], 5)
        message = self.refused('^iteration-limit-reached', 'triage')
        self.assert_no_ordinal(message)
        result = self.cli('begin', '--stage', 'triage', '--objective', 'Sixth attempt')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        error = json.loads(result.stderr)['error']
        self.assertTrue(error.startswith('iteration-limit-reached'), error)
        self.assert_no_ordinal(error)

    def test_marker_task_refuses_the_sixth_attempt_although_a_valid_answer_is_presented(self):
        self.init()
        self.begin('triage')
        self.block('triage')
        for attempt in range(2, 6):
            self.begin('triage', resolution='Maintainer decided to retry (synthetic)')
            self.block('triage')
        self.refused('^iteration-limit-reached', 'triage')
        self.refused('^iteration-limit-reached', 'triage', resolution='Maintainer decided to retry (synthetic)')
        answer = self.record('continue')
        facts = s.retry_facts(s.load(self.root, 'task'))
        self.assertEqual((facts['iterations_used'], facts['iteration_limit']), (5, 5))
        self.refused('^iteration-limit-reached', 'triage', retry=answer)
        self.refused('^iteration-limit-reached', 'triage', retry=answer, resolution='Synthetic decision')


class RecordedLimitTests(GateCase):
    """T2 (AC2): a state records one limit, 5 or 10; tasks under limit 10 keep it."""

    def rewrite(self, task='task', **changes):
        state = s.load(self.root, task) if not changes.pop('raw', False) else json.loads(self.raw(task))
        for key, value in changes.items():
            if key == 'limit':
                for record in state['stages'].values():
                    record['iteration_limit'] = value
            elif value is None:
                state.pop(key, None)
            else:
                state[key] = value
        s.atomic_json(s.state_path(self.root, task), state)
        return state

    def test_load_accepts_one_recorded_limit_of_five_or_ten(self):
        for limit in (5, 10):
            with self.subTest(limit=limit):
                task = f'limit-{limit}'
                self.init(task, endpoint='local')
                self.rewrite(task, limit=limit)
                loaded = s.load(self.root, task)
                self.assertEqual({r['iteration_limit'] for r in loaded['stages'].values()}, {limit})

    def test_load_refuses_other_or_mixed_limits(self):
        self.init('other', endpoint='local')
        self.rewrite('other', limit=7)
        self.init('mixed', endpoint='local')
        state = json.loads(self.raw('mixed'))
        for record in state['stages'].values():
            record['iteration_limit'] = 10
        state['stages']['triage']['iteration_limit'] = 5
        s.atomic_json(s.state_path(self.root, 'mixed'), state)
        self.init('over', endpoint='local')
        state = json.loads(self.raw('over'))
        for record in state['stages'].values():
            record['iteration_limit'] = 5
        state['stages']['triage'].update(iterations_started=6, status='blocked', history=[
            dict(iteration=i, receipt=dict(decision='BLOCKED')) for i in range(1, 7)])
        s.atomic_json(s.state_path(self.root, 'over'), state)
        for task in ('other', 'mixed', 'over'):
            with self.subTest(task=task), self.assertRaisesRegex(s.GateError, 'Invalid iteration counter/limit'):
                s.load(self.root, task)

    def test_marker_task_with_limit_ten_is_refused(self):
        self.init('marked')
        state = json.loads(self.raw('marked'))
        self.assertEqual(state.get('retry_check'), '2026-12-13')
        for record in state['stages'].values():
            record['iteration_limit'] = 10
        s.atomic_json(s.state_path(self.root, 'marked'), state)
        with self.assertRaises(s.GateError):
            s.load(self.root, 'marked')

    def test_legacy_task_keeps_ten_attempts(self):
        self.init(endpoint='local')
        self.rewrite(limit=10)
        for attempt in range(1, 6):
            self.begin('triage')
            self.block('triage')
        self.assertEqual(s.load(self.root, 'task')['stages']['triage']['reason'], 'Synthetic failure')
        result = self.cli('begin', '--stage', 'triage', '--objective', 'Sixth attempt of a legacy task')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.proceed('triage')
        self.assertTrue(s.validate(self.root, 'task', stage='triage')['valid'])
        for attempt in range(7, 11):
            self.begin('triage')
            self.block('triage')
        triage = s.load(self.root, 'task')['stages']['triage']
        self.assertEqual((triage['iterations_started'], triage['reason']), (10, 'iteration-limit-reached'))
        self.refused('^iteration-limit-reached', 'triage')
        self.assertEqual({r['iteration_limit'] for r in s.load(self.root, 'task')['stages'].values()}, {10})

    def test_workflow_upgrade_keeps_the_recorded_limit(self):
        self.init()
        state = legacy_state(json.loads(self.raw()))
        for key in ('review_workflow', 'design_review_gate', 'retry_check'):
            state.pop(key, None)
        for record in state['stages'].values():
            record['iteration_limit'] = 10
        state['stages']['independent-verification'].update(applicable=True, status='pending', reason='')
        s.atomic_json(s.state_path(self.root, 'task'), state)
        upgraded = s.upgrade_review_workflow(self.root, 'task', 'Synthetic maintainer instruction')
        self.assertEqual({r['iteration_limit'] for r in upgraded['stages'].values()}, {10})


class AnswerGateTests(GateCase):
    """T6 (AC4): every row of the answer table of spec R5 at begin."""

    def test_failed_attempt_records_the_open_failure(self):
        receipt = self.failed_task()
        state = s.load(self.root, 'task')
        stored = state['stages']['spec']['history'][-1]['receipt']
        self.assertEqual(stored, receipt)
        self.assertEqual(state['open_failure'], dict(stage='spec', iteration=1, decision='BLOCKED',
                                                     receipt_sha256=canonical(stored)))
        self.failed_task('human', decision='NEEDS_HUMAN')
        self.assertEqual(s.load(self.root, 'human')['open_failure']['decision'], 'NEEDS_HUMAN')

    def test_nothing_presented_is_refused_for_every_stage(self):
        self.failed_task()
        for stage in ('spec', 'triage', 'intent'):
            with self.subTest(stage=stage):
                message = self.refused('^retry-decision-required', stage)
                self.assertIn('spec', message)
                self.assertIn('1', message)

    def test_continue_record_answers_for_any_stage(self):
        receipt = self.failed_task()
        answer = self.record('continue')
        self.begin('triage', retry=answer)
        state = s.load(self.root, 'task')
        self.assertNotIn('open_failure', state)
        self.assertEqual(state['stages']['triage']['history'][-1]['retry'], dict(
            answers=dict(stage='spec', iteration=1, receipt_sha256=canonical(receipt)),
            decision='continue',
            record=dict(kind='retry-decision', path=answer, sha256=s.digest(self.root / answer))))
        answered = [e for e in state['events'] if e['action'] == 'retry-answered']
        self.assertEqual(len(answered), 1)
        self.assertEqual(answered[0]['stage'], 'triage')
        self.proceed('triage')
        self.begin('intent')  # The failure is answered; the next begin needs nothing.
        # The same through the CLI, for the failed stage itself.
        self.failed_task('cli')
        answer = self.record('continue', task='cli')
        result = self.cli('begin', '--stage', 'spec', '--objective', 'Correct locally',
                          '--retry-decision', answer, task='cli')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(s.load(self.root, 'cli')['stages']['spec']['history'][-1]['retry']['decision'], 'continue')

    def test_reexamine_record_without_resolution_answers_only_spec_or_design(self):
        self.failed_task()
        answer = self.record('reexamine')
        for stage in ('triage', 'intent', 'plan', 'build'):
            with self.subTest(stage=stage):
                self.refused('^retry-decision-reexamine', stage, retry=answer)
        self.begin('spec', retry=answer)
        state = s.load(self.root, 'task')
        self.assertEqual(state['stages']['spec']['history'][-1]['retry']['decision'], 'reexamine')
        self.assertIn('reexamination', state)
        self.failed_task('design-task', stage='plan')
        answer = self.record('reexamine', task='design-task')
        self.begin('design', 'design-task', retry=answer)
        self.assertIn('reexamination', s.load(self.root, 'design-task'))

    def test_human_or_abstaining_record_without_resolution_is_refused(self):
        self.failed_task()
        for label, choice, confidence in (('human', 'human', .9), ('unknown', 'unknown', .9),
                                          ('uncertain continue', 'continue', .65),
                                          ('uncertain reexamine', 'reexamine', .6)):
            with self.subTest(case=label):
                answer = self.record(choice, confidence=confidence)
                self.refused('^retry-decision-human', 'spec', retry=answer)
                self.refused('^retry-decision-human', 'triage', retry=answer)

    def test_resolution_answers_a_blocked_failure_with_or_without_a_record(self):
        human = 'Maintainer chose a local correction on 2026-12-13 (synthetic)'
        cases = (('resolution only', None, None, None), ('human record', 'human', .9, 'human'),
                 ('abstaining record', 'continue', .5, 'abstained'), ('reexamine record', 'reexamine', .9, 'reexamine'),
                 ('continue record', 'continue', .9, 'continue'))
        for index, (label, choice, confidence, decision) in enumerate(cases):
            with self.subTest(case=label):
                task = f'resolved-{index}'
                receipt = self.failed_task(task)
                answer = self.record(choice, task=task, confidence=confidence) if choice else None
                self.begin('triage', task, resolution=human, retry=answer)
                state = s.load(self.root, task)
                entry = state['stages']['triage']['history'][-1]
                self.assertEqual(entry['resolution'], human)
                record = None if answer is None else dict(kind='retry-decision', path=answer,
                                                          sha256=s.digest(self.root / answer))
                self.assertEqual(entry['retry'], dict(
                    answers=dict(stage='spec', iteration=1, receipt_sha256=canonical(receipt)),
                    decision=decision, record=record))
                self.assertNotIn('open_failure', state)
                self.assertNotIn('reexamination', state)

    def test_needs_human_failure_needs_a_resolution_and_accepts_no_record(self):
        self.failed_task('other')
        foreign = self.record('continue', task='other')
        self.failed_task(decision='NEEDS_HUMAN')
        self.refused('^retry-decision-required', 'spec')
        self.refused('^retry-decision-required', 'triage')
        self.refused('^retry-decision-stale', 'triage', retry=foreign)
        self.refused('^retry-decision-stale', 'triage', retry=foreign, resolution='Synthetic human decision')
        facts = s.retry_facts(s.load(self.root, 'task'))
        self.assertEqual(facts['decision'], 'NEEDS_HUMAN')
        with self.assertRaises(ValueError):
            router.prepare(dict(kind='retry-decision', summary=SUMMARY, facts=facts))
        self.begin('triage', resolution='Synthetic human decision')
        self.assertNotIn('open_failure', s.load(self.root, 'task'))
        self.failed_task('same-stage', decision='NEEDS_HUMAN')
        self.begin('spec', 'same-stage', resolution='Synthetic human decision')

    def test_record_for_other_facts_or_of_another_kind_is_refused(self):
        self.failed_task('other')
        foreign = self.record('continue', task='other')
        self.failed_task()
        own = self.record('continue')
        self.refused('^retry-decision-stale', 'spec', retry=foreign)
        self.refused('^retry-decision-stale', 'spec', retry=foreign, resolution='Synthetic human decision')
        wrong_kind = self.build_record()
        self.refused('^retry-decision-invalid', 'spec', retry=wrong_kind)
        self.refused('^retry-decision-invalid', 'spec', retry=wrong_kind, resolution='Synthetic human decision')
        edited = json.loads((self.root / own).read_text())
        edited['task']['facts']['rounds'][0]['findings'] = 1
        (self.root / 'decisions/edited.json').write_text(json.dumps(edited))
        self.refused('^retry-decision-invalid', 'spec', retry='decisions/edited.json')
        (self.root / 'decisions/not-json.json').write_text('{"version": 1,')
        self.refused('^retry-decision-invalid', 'spec', retry='decisions/not-json.json')
        self.refused('^retry-decision-invalid', 'spec', retry='../outside.json')
        self.begin('spec', retry=own)

    def test_record_for_another_failure_of_the_same_task_is_stale(self):
        """The record binds the full facts, not only the task: one difference at a time is stale.

        A plan failure with a required finding, so that each variant is facts the helper could
        produce for another failure and passes the router's live checks.
        """
        self.failed_task(stage='plan', design_review=dict(findings=[
            dict(id='DR-1', classification='required', severity='MEDIUM', location='plan.md')]))
        current = s.retry_facts(s.load(self.root, 'task'))
        other_digest = 'e' * 64 if current['receipt_sha256'] != 'e' * 64 else 'f' * 64
        first = current['rounds'][0]
        self.assertEqual((first['findings'], first['open_required']), (1, 1))
        variants = {
            'another receipt digest': dict(current, receipt_sha256=other_digest),
            'another stage': dict(current, stage='pr-review'),
            'another round count': dict(current, rounds=[dict(first, open_required=0)]),
        }
        before = self.raw()
        for label, facts in variants.items():
            with self.subTest(changed=label):
                answer = self.record('continue', facts=facts)
                self.assertEqual(router.replay(router.router.read_json(self.root / answer)), dict(decision='continue'))
                self.refused('^retry-decision-stale', 'plan', retry=answer)
                self.refused('^retry-decision-stale', 'plan', retry=answer, resolution='Synthetic human decision')
                self.assertEqual(self.raw(), before)

    def test_record_replaced_after_the_read_pins_the_bytes_that_replayed(self):
        """The stored reference is the digest of the bytes that were parsed and replayed."""
        self.failed_task()
        answer = self.record('continue')
        replacement = (self.root / self.record('human')).read_bytes()
        replayed = (self.root / answer).read_bytes()
        real = router.replay

        def replace_then_replay(record):
            (self.root / answer).write_bytes(replacement)
            return real(record)

        with patch.object(router, 'replay', side_effect=replace_then_replay) as replay:
            self.begin('spec', retry=answer)
            replay.assert_called_once()
        retry = s.load(self.root, 'task')['stages']['spec']['history'][-1]['retry']
        self.assertEqual(retry['decision'], 'continue')
        self.assertEqual(retry['record']['sha256'], hashlib.sha256(replayed).hexdigest())
        self.assertNotEqual(retry['record']['sha256'], hashlib.sha256(replacement).hexdigest())

    def test_valid_answer_followed_by_a_failing_predecessor_writes_nothing(self):
        self.failed_task()
        answer = self.record('continue')
        self.refused('Stage spec is not complete', 'plan', retry=answer)
        self.refused('Stage spec is not complete', 'plan', resolution='Synthetic human decision')
        self.assertIn('open_failure', s.load(self.root, 'task'))

    def test_skip_validate_inspect_and_finish_are_not_gated(self):
        self.failed_task()
        self.assertIn('open_failure', s.inspect(self.root, 'task'))
        self.assertTrue(s.validate(self.root, 'task', stage='investigation')['valid'])
        s.skip(self.root, 'task', 'design', 'No structural change in the synthetic fixture')
        self.assertIn('open_failure', s.load(self.root, 'task'))
        result = self.cli('inspect')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_load_refuses_inconsistent_retry_fields(self):
        receipt = self.failed_task()
        good = json.loads(self.raw())
        failure = good['open_failure']
        reexamination = dict(answers=dict(stage='spec', iteration=1, receipt_sha256=failure['receipt_sha256']),
                             outputs=dict(spec=[], design=[]))
        broken = {
            'digest differs': dict(open_failure=dict(failure, receipt_sha256='0' * 64)),
            'iteration differs': dict(open_failure=dict(failure, iteration=2)),
            'iteration is a boolean': dict(open_failure=dict(failure, iteration=True)),
            'iteration is a float': dict(open_failure=dict(failure, iteration=1.0)),
            'decision differs': dict(open_failure=dict(failure, decision='NEEDS_HUMAN')),
            'stage differs': dict(open_failure=dict(failure, stage='intent')),
            'reexamination without design outputs': dict(reexamination=dict(reexamination, outputs=dict(spec=[]))),
            'reexamination outputs not lists': dict(reexamination=dict(reexamination, outputs=dict(spec='x', design=[]))),
            'unmarked task with open failure': dict(retry_check=None),
        }
        self.assertEqual(failure['receipt_sha256'], canonical(receipt))
        for label, change in broken.items():
            with self.subTest(case=label):
                state = json.loads(json.dumps(good))
                for key, value in change.items():
                    if value is None:
                        state.pop(key)
                    else:
                        state[key] = value
                s.atomic_json(s.state_path(self.root, 'task'), state)
                with self.assertRaises(s.GateError):
                    s.load(self.root, 'task')
        self.init('unmarked', endpoint='local')
        for field, value in (('open_failure', failure), ('reexamination', reexamination)):
            with self.subTest(field=field):
                state = json.loads(self.raw('unmarked'))
                state[field] = value
                s.atomic_json(s.state_path(self.root, 'unmarked'), state)
                with self.assertRaises(s.GateError):
                    s.load(self.root, 'unmarked')


class FactsCase(unittest.TestCase):
    """Build a state in memory; retry_facts is a pure function of the state."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        s.initialize(self.root, 'task', 'implementation', 'behavior', 'pr', ['AC1'])
        self.state = s.load(self.root, 'task')

    def attempt(self, stage, decision, **receipt):
        record = self.state['stages'][stage]
        self.state.pop('open_failure', None)  # The next begin answers an earlier failure.
        n = record['iterations_started'] + 1
        receipt = dict(iteration=n, decision=decision, reason='Synthetic', authority_source='fixture',
                       next_action='Next', **receipt)
        receipt.setdefault('candidate', 'candidate')
        record['iterations_started'] = n
        record['history'].append(dict(iteration=n, started_at=AT, objective='Synthetic', resolution=None,
                                      inputs=[], finished_at=AT, receipt=receipt))
        record['status'] = 'complete' if decision == 'PROCEED' else 'blocked'
        record['reason'] = 'Synthetic'
        self.state['events'].append(dict(at=AT, action='iteration-started', stage=stage, iteration=n))
        self.state['events'].append(dict(at=AT, action='iteration-finished', stage=stage, iteration=n,
                                         decision=decision, reason='Synthetic'))
        if decision != 'PROCEED':
            self.state['open_failure'] = dict(stage=stage, iteration=n, decision=decision,
                                              receipt_sha256=canonical(receipt))
        return receipt

    def build(self, candidate, sources=None, spec='1' * 64, decision='PROCEED'):
        outputs = [dict(kind='change-record', path=f'changes/{candidate}.diff', sha256='c' * 64)]
        for path, digest in (sources or {}).items():
            if digest is None:
                outputs.append(dict(kind='candidate-source', path=path, sha256=None, absent=True))
            else:
                outputs.append(dict(kind='candidate-source', path=path, sha256=digest))
        inputs = [dict(kind='spec', path='reports/spec.md', sha256=spec),
                  dict(kind='plan', path='reports/plan.md', sha256='2' * 64)]
        return self.attempt('build', decision, candidate=candidate, inputs=inputs, outputs=outputs)

    def review(self, candidate, findings, decision='BLOCKED'):
        return self.attempt('pr-review', decision, candidate=candidate, review=dict(findings=findings))

    def facts(self):
        return s.retry_facts(self.state)

    def rounds(self):
        return self.facts()['rounds']


def finding(fid, classification='required', resolved=None, location='a.py:1', **extra):
    item = dict(id=fid, classification=classification, location=location, severity='MEDIUM', **extra)
    if resolved is not None:
        item['resolved'] = resolved
    return item


def row(iteration, decision='BLOCKED', findings=0, open_required=0, new_findings=0, new_required=0, reopened=0,
        new_in_changed_files=0, spec_amended=False):
    return dict(iteration=iteration, decision=decision, findings=findings, open_required=open_required,
                new_findings=new_findings, new_required=new_required, reopened=reopened,
                new_in_changed_files=new_in_changed_files, spec_amended=spec_amended)


class FactsTests(FactsCase):
    """T7 (AC5): facts of a three-round code review modeled on an earlier PR."""

    def test_three_rounds_of_corrections_that_cause_new_findings(self):
        self.build('c1', {'a.py': 'a1' * 32, 'docs/README.md': 'd1' * 32}, spec='5' * 64)
        not_selected = finding('F2', 'recommended', location='docs/README.md:3', author_action='not-selected')
        self.review('c1', [finding('F1', location='a.py:10', resolved=False), not_selected])
        self.build('c2', {'a.py': 'a2' * 32, 'docs/README.md': 'd1' * 32}, spec='6' * 64)
        self.review('c2', [finding('F1', location='a.py:10', resolved=True), not_selected,
                           finding('F3', location='a.py:20', resolved=False),
                           finding('F4', location='b.py:5', resolved=True)])
        self.build('c3', {'a.py': 'a2' * 32, 'docs/README.md': 'd2' * 32, 'b.py': 'b1' * 32}, spec='7' * 64)
        last = self.review('c3', [finding('F1', location='a.py:10', resolved=False), not_selected,
                                  finding('F3', location='a.py:20', resolved=True),
                                  finding('F4', location='b.py:5', resolved=True),
                                  finding('F5', 'recommended', location='see docs/README.md:7'),
                                  finding('F6', location='b.py:1')])
        expected = dict(version=1, task='task', stage='pr-review', iteration=3, decision='BLOCKED',
                        receipt_sha256=canonical(last), iterations_used=3, iteration_limit=5, rounds=[
                            row(1, findings=2, open_required=1, new_findings=2, new_required=1),
                            row(2, findings=4, open_required=1, new_findings=2, new_required=2,
                                new_in_changed_files=1, spec_amended=True),
                            row(3, findings=6, open_required=2, new_findings=2, new_required=1, reopened=1,
                                new_in_changed_files=2, spec_amended=True)])
        self.assertEqual(self.facts(), expected)
        # The command prints the same facts for the stored state.
        s.atomic_json(s.state_path(self.root, 'task'), self.state)
        result = subprocess.run([sys.executable, str(Path(s.__file__)), 'retry-facts', '--root', str(self.root),
                                 '--task', 'task'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), {'event': 'retry-facts', 'result': expected})

    def test_empty_review_and_attempt_without_review_differ_only_in_decision(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.review('c1', [], decision='PROCEED')
        self.attempt('pr-review', 'BLOCKED', candidate='c1')  # Reviewer unavailable; no review recorded.
        self.assertEqual(self.rounds(), [row(1, 'PROCEED'), row(2)])

    def test_plan_failure_counts_design_review_findings(self):
        self.attempt('plan', 'BLOCKED', design_review=dict(findings=[
            finding('DR-1', resolved=False), finding('DR-2', 'recommended')]))
        self.attempt('plan', 'BLOCKED', design_review=dict(findings=[
            finding('DR-1', resolved=True), finding('DR-2', 'recommended'), finding('DR-3')]))
        facts = self.facts()
        self.assertEqual((facts['stage'], facts['iterations_used']), ('plan', 2))
        self.assertEqual(facts['rounds'], [row(1, findings=2, open_required=1, new_findings=2, new_required=1),
                                           row(2, findings=3, open_required=1, new_findings=1, new_required=1)])

    def test_command_fails_without_an_open_failure(self):
        result = subprocess.run([sys.executable, str(Path(s.__file__)), 'retry-facts', '--root', str(self.root),
                                 '--task', 'task'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stderr)['event'], 'retry-facts')


class FactsEdgeTests(FactsCase):
    """T8 (AC5): build binding, missing evidence, whole-token paths and partial findings."""

    def test_later_build_with_the_same_candidate_does_not_change_an_earlier_round(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.review('c1', [finding('F1', location='a.py')])
        self.build('c2', {'a.py': 'a2' * 32})
        self.review('c2', [finding('F1', location='a.py'), finding('F2', location='z.py:3')])
        self.build('c2', {'a.py': 'a2' * 32, 'z.py': 'f1' * 32})
        self.review('c2', [finding('F1', location='a.py'), finding('F2', location='z.py:3'),
                           finding('F3', location='z.py')])
        self.assertEqual(self.rounds(), [
            row(1, findings=1, open_required=1, new_findings=1, new_required=1),
            row(2, findings=2, open_required=2, new_findings=1, new_required=1),
            row(3, findings=3, open_required=3, new_findings=1, new_required=1, new_in_changed_files=1)])

    def test_intervening_blocked_build_is_ignored(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.review('c1', [finding('F1', location='a.py')])
        self.build('c2', {'a.py': 'a2' * 32})
        self.build('c2', {'a.py': 'a2' * 32, 'q.py': 'e1' * 32}, spec='9' * 64, decision='BLOCKED')
        self.review('c2', [finding('F1', location='a.py'), finding('F2', location='q.py:1')])
        self.assertEqual(self.rounds()[1], row(2, findings=2, open_required=2, new_findings=1, new_required=1))

    def test_round_without_identified_build_gives_zero_and_false(self):
        self.build('c1', {'a.py': 'a1' * 32}, spec='5' * 64)
        self.review('c1', [finding('F1', location='a.py')])
        self.build('c2', {'a.py': 'a2' * 32}, spec='6' * 64)
        self.review('c9', [finding('F1', location='a.py'), finding('F2', location='a.py:2')])
        self.review('c2', [finding('F1', location='a.py'), finding('F2', location='a.py:2'),
                           finding('F3', location='a.py:9')])
        self.assertEqual(self.rounds(), [
            row(1, findings=1, open_required=1, new_findings=1, new_required=1),
            row(2, findings=2, open_required=2, new_findings=1, new_required=1),
            # Compared with the build of round 1, the nearest earlier round that has one.
            row(3, findings=3, open_required=3, new_findings=1, new_required=1, new_in_changed_files=1,
                spec_amended=True)])

    def test_build_without_source_list_gives_zero_and_false(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.review('c1', [finding('F1', location='a.py')])
        self.build('c2')
        self.review('c2', [finding('F1', location='a.py'), finding('F2', location='a.py:2')])
        self.assertEqual(self.rounds()[1], row(2, findings=2, open_required=2, new_findings=1, new_required=1))

    def test_locations_name_files_by_whole_tokens(self):
        self.build('c1', {'README.md': 'a1' * 32, 'docs/README.md': 'd1' * 32, 'gone.py': 'e1' * 32})
        self.review('c1', [])
        self.build('c2', {'README.md': 'a2' * 32, 'docs/README.md': 'd1' * 32, 'gone.py': None})
        self.review('c2', [finding('F1', location='docs/README.md:12'),
                           finding('F2', location='(`gone.py`:4)'),
                           finding('F3', location='"README.md:1", docs/README.md'),
                           finding('F4', location=['README.md']),
                           finding('F5', location='docs/README.md;README.mdx')])
        self.assertEqual(self.rounds()[1], row(2, findings=5, open_required=5, new_findings=5, new_required=5,
                                               new_in_changed_files=2))
        self.setUp()
        self.build('c1', {'docs/README.md': 'd1' * 32})
        self.review('c1', [])
        self.build('c2', {'docs/README.md': 'd2' * 32})
        self.review('c2', [finding('F1', location='docs/README.md:12')])
        self.assertEqual(self.rounds()[1], row(2, findings=1, open_required=1, new_findings=1, new_required=1,
                                               new_in_changed_files=1))

    def test_partial_findings_are_read_field_by_field(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.attempt('pr-review', 'BLOCKED', candidate='c1', review='not an object')
        self.build('c2', {'a.py': 'a2' * 32})
        self.review('c2', [finding('N1', resolved=False, location=None)])
        self.review('c2', ['text', {}, {'id': ''}, {'id': 5, 'classification': 'required'},
                           {'classification': 'required', 'location': 'a.py'},
                           finding('N1', resolved=False, location=None)])
        self.review('c2', [finding('N1', resolved=True, location=None)])
        self.review('c2', [finding('N1', resolved=False, location=None)])
        self.assertEqual(self.rounds(), [
            row(1),
            row(2, findings=1, open_required=1, new_findings=1, new_required=1),
            row(3, findings=1, open_required=1),
            row(4, findings=1),
            row(5, findings=1, open_required=1, reopened=1)])

    def test_missing_finding_lists_count_zero(self):
        self.build('c1', {'a.py': 'a1' * 32})
        self.attempt('pr-review', 'BLOCKED', candidate='c1', review=dict(findings=None))
        self.attempt('pr-review', 'BLOCKED', candidate='c1', review=dict(findings='text'))
        self.assertEqual(self.rounds(), [row(1), row(2)])


    def test_finding_absent_from_an_intervening_round_is_not_new(self):
        self.review('c1', [finding('F1', resolved=True)])
        self.attempt('pr-review', 'BLOCKED')  # Ended before a review.
        self.review('c1', [finding('F1')])
        self.assertEqual(self.rounds(), [row(1, findings=1, new_findings=1, new_required=1), row(2),
                                         row(3, findings=1, open_required=1, reopened=1)])


class ReexaminationTests(GateCase):
    """T9 (AC4): a reexamine answer leaves an obligation that only a new revision or a human ends."""

    def setUp(self):
        super().setUp()
        self.init()
        self.complete('triage', 'intent', 'investigation')
        self.begin('spec')
        self.spec = self.ref('spec')
        self.proceed('spec', outputs=[self.spec])
        self.begin('design')
        self.design = [self.ref('design-source'), self.ref('design-html'), self.ref('design-validation')]
        self.proceed('design', outputs=self.design)
        self.begin('plan')
        self.failure = self.block('plan')
        self.answer = self.record('reexamine')
        # Before acceptance: a reexamine record answers no stage other than spec or design.
        self.refused('^retry-decision-reexamine', 'plan', retry=self.answer)
        self.refused('^retry-decision-reexamine', 'build', retry=self.answer)
        self.begin('spec', retry=self.answer)
        self.pending = s.load(self.root, 'task')['reexamination']

    def assert_pending(self):
        state = s.load(self.root, 'task')
        self.assertEqual(state.get('reexamination'), self.pending)
        self.refused('^retry-decision-reexamine', 'plan')
        self.refused('^retry-decision-reexamine', 'build')

    def ended(self):
        state = s.load(self.root, 'task')
        self.assertNotIn('reexamination', state)
        events = [e for e in state['events'] if e['action'] == 'reexamination-ended']
        self.assertEqual(len(events), 1)
        return events[0]

    def test_pending_records_the_answered_failure_and_authoritative_outputs(self):
        self.assertEqual(self.pending, dict(
            answers=dict(stage='plan', iteration=1, receipt_sha256=canonical(self.failure)),
            outputs=dict(spec=[self.spec['sha256']], design=[self.design[0]['sha256']])))
        self.assert_pending()

    def test_unchanged_spec_output_does_not_end_it(self):
        self.proceed('spec', outputs=[self.spec, self.ref('research-note')])
        self.assert_pending()
        self.begin('spec')
        self.proceed('spec', outputs=[self.spec, self.ref('spec')])
        self.assert_pending()

    def test_unchanged_design_source_does_not_end_it(self):
        self.proceed('spec', outputs=[self.spec])
        self.begin('design')
        self.proceed('design', outputs=[self.design[0], self.design[1], self.ref('design-validation')])
        self.assert_pending()

    def test_failed_spec_attempt_and_its_continue_answer_do_not_end_it(self):
        self.block('spec')
        # The new open failure comes first in the order of checks; the obligation stays recorded.
        self.assertEqual(s.load(self.root, 'task')['reexamination'], self.pending)
        self.refused('^retry-decision-required', 'plan')
        self.begin('spec', retry=self.record('continue'))
        self.assert_pending()

    def test_skip_design_does_not_end_it(self):
        self.proceed('spec', outputs=[self.spec])
        s.skip(self.root, 'task', 'design', 'Design not needed after review (synthetic)')
        self.assert_pending()

    def test_second_reexamine_decision_keeps_the_recorded_values(self):
        self.proceed('spec', outputs=[self.spec, self.ref('spec')])
        self.begin('spec')
        self.block('spec')
        self.begin('spec', retry=self.record('reexamine'))
        self.assertEqual(s.load(self.root, 'task')['stages']['spec']['history'][-1]['retry']['decision'],
                         'reexamine')
        self.assert_pending()

    def test_new_spec_revision_ends_it_and_the_renewed_stages_lead_to_build(self):
        self.proceed('spec', outputs=[self.ref('spec', 'Revised synthetic specification')])
        event = self.ended()
        self.assertEqual((event['by'], event['stage']), ('revision', 'spec'))
        state = s.load(self.root, 'task')
        self.assertEqual((state['stages']['design']['status'], state['stages']['plan']['status']),
                         ('stale', 'stale'))
        s.skip(self.root, 'task', 'design', 'Design not needed for the revised specification (synthetic)')
        self.complete('plan')
        s.skip(self.root, 'task', 'test-design', 'Content-only synthetic fixture')
        self.begin('build')

    def test_new_design_source_ends_it(self):
        self.proceed('spec', outputs=[self.spec])
        self.begin('design')
        self.proceed('design', outputs=[self.ref('design-source'), self.design[1], self.design[2]])
        event = self.ended()
        self.assertEqual((event['by'], event['stage']), ('revision', 'design'))

    def test_resolution_at_a_later_stage_ends_it_as_human(self):
        self.proceed('spec', outputs=[self.spec])
        s.skip(self.root, 'task', 'design', 'Design not needed (synthetic)')
        self.begin('plan', resolution='Maintainer decided the design stands (synthetic)')
        self.assertEqual(self.ended()['by'], 'human')


class CheckOrderTests(GateCase):
    """T10 (AC1, AC4): the first failing check gives the message."""

    def test_unanswered_needs_human_gives_a_retry_decision_message(self):
        self.init()
        self.begin('triage')
        self.block('triage', 'NEEDS_HUMAN')
        self.refused('^retry-decision-required', 'triage')

    def test_limit_comes_first_with_and_without_a_resolution(self):
        self.init()
        self.begin('triage')
        self.block('triage')
        for attempt in range(2, 6):
            self.begin('triage', resolution='Synthetic human decision')
            self.block('triage', 'NEEDS_HUMAN' if attempt == 5 else 'BLOCKED')
        self.refused('^iteration-limit-reached', 'triage')
        self.refused('^iteration-limit-reached', 'triage', resolution='Synthetic human decision')

    def test_own_needs_human_receipt_still_needs_a_resolution_after_an_answer_elsewhere(self):
        self.init()
        self.complete('triage', 'intent')
        self.begin('investigation')
        self.block('investigation', 'NEEDS_HUMAN')
        self.begin('intent', resolution='Synthetic human decision: refine the intent first')
        self.proceed('intent')
        state = s.load(self.root, 'task')
        self.assertNotIn('open_failure', state)
        self.assertEqual(state['stages']['intent']['history'][-1]['retry']['answers']['stage'], 'investigation')
        self.refused('Human decision unresolved', 'investigation')
        self.begin('investigation', resolution='Synthetic human decision: continue')

    def test_task_without_marker_keeps_the_current_messages(self):
        self.init(endpoint='local')
        self.begin('triage')
        self.block('triage', 'NEEDS_HUMAN')
        self.refused('Human decision unresolved', 'triage')
        self.begin('triage', resolution='Synthetic human decision')
        self.block('triage')
        self.begin('triage')  # No gate on an unmarked task.
        self.block('triage')
        self.begin('triage')
        self.block('triage')
        self.begin('triage')
        self.block('triage', 'NEEDS_HUMAN')
        # Unchanged order on an unmarked task: the NEEDS_HUMAN rule precedes the limit.
        self.refused('Human decision unresolved', 'triage')
        self.refused('^iteration-limit-reached', 'triage', resolution='Synthetic human decision')


class UnreadableRecordTests(GateCase):
    """T11 (AC4): a missing or unreadable record gives one fixed message and writes nothing."""

    def run_main(self, *args):
        with patch('sys.argv', ['sdlc_state.py', *map(str, args)]), patch('sys.stdout') as out, \
             patch('sys.stderr') as err:
            code = s.main()
        text = lambda stream: ''.join(c.args[0] for c in stream.write.call_args_list)
        return code, text(out), text(err)

    def test_missing_record_path(self):
        self.failed_task()
        before = self.raw()
        for extra in ((), ('--resolution', 'Synthetic human decision')):
            with self.subTest(extra=extra):
                result = self.cli('begin', '--stage', 'spec', '--objective', 'Retry', '--retry-decision',
                                  'decisions/missing-sentinel-record.json', *extra)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                error = json.loads(result.stderr)['error']
                self.assertTrue(error.startswith('retry-decision-invalid'), error)
                self.assertNotIn('missing-sentinel-record', result.stderr + result.stdout)
                self.assertEqual(self.raw(), before)

    def test_permission_error_on_read(self):
        self.failed_task()
        answer = self.record('continue')
        before = self.raw()
        original = Path.read_bytes

        def guarded(path):
            if path.name == Path(answer).name:
                raise PermissionError(13, 'Permission denied', SENTINEL)
            return original(path)

        for extra in ((), ('--resolution', 'Synthetic human decision')):
            with self.subTest(extra=extra), patch.object(Path, 'read_bytes', guarded):
                code, out, err = self.run_main('begin', '--root', self.root, '--task', 'task', '--stage', 'spec',
                                               '--objective', 'Retry', '--retry-decision', answer, *extra)
                self.assertEqual(code, 2, out + err)
                self.assertTrue(json.loads(err)['error'].startswith('retry-decision-invalid'), err)
                self.assertNotIn(SENTINEL, out + err)
                self.assertNotIn('Permission denied', out + err)
            self.assertEqual(self.raw(), before)


    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'needs FIFOs')
    def test_special_file_is_refused_without_reading(self):
        """A FIFO without a writer must not block the begin while the task lock is held."""
        self.failed_task()
        os.mkfifo(self.root / 'decisions.fifo')
        (self.root / 'decisions.dir').mkdir()
        before = self.raw()
        for name in ('decisions.fifo', 'decisions.dir'):
            with self.subTest(path=name):
                try:
                    result = subprocess.run(
                        [sys.executable, str(Path(s.__file__)), 'begin', '--root', str(self.root), '--task', 'task',
                         '--stage', 'spec', '--objective', 'Retry', '--retry-decision', name],
                        text=True, capture_output=True, timeout=30)
                except subprocess.TimeoutExpired:
                    self.fail(f'begin blocked on {name}')
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stderr), dict(event='begin', error=s.RETRY_INVALID))
                self.assertEqual(result.stdout, '')
                self.assertEqual(self.raw(), before)


class MarkerScopeTests(GateCase):
    """T12 (AC2): only new PR implementation tasks carry the marker; others keep today's behavior."""

    def test_pr_implementation_tasks_record_the_marker(self):
        for endpoint in ('pr', 'pre-merge', 'main'):
            with self.subTest(endpoint=endpoint):
                state = self.init(f'pr-{endpoint}', endpoint=endpoint, kind='behavior')
                self.assertEqual(state['retry_check'], '2026-12-13')
                self.assertEqual(s.load(self.root, f'pr-{endpoint}')['retry_check'], '2026-12-13')

    def test_other_tasks_record_limit_five_without_marker_and_are_not_gated(self):
        for mode in ('implementation', 'review-only', 'plan-only'):
            with self.subTest(mode=mode):
                task = f'local-{mode}'
                state = self.init(task, endpoint='local', mode=mode, kind='behavior')
                self.assertNotIn('retry_check', state)
                self.assertEqual({r['iteration_limit'] for r in state['stages'].values()}, {5})
                self.begin('triage', task)
                self.block('triage', task=task)
                self.assertNotIn('open_failure', s.load(self.root, task))
                self.begin('triage', task)

    def test_load_refuses_unknown_marker_values_and_out_of_scope_markers(self):
        cases = {'unknown value': ('pr', 'implementation', '2026-12-14'),
                 'boolean value': ('pr', 'implementation', True),
                 'local implementation task': ('local', 'implementation', '2026-12-13'),
                 'review-only task': ('local', 'review-only', '2026-12-13')}
        for label, (endpoint, mode, value) in cases.items():
            with self.subTest(case=label):
                task = re.sub(r'[^a-z0-9]+', '-', label)
                self.init(task, endpoint=endpoint, mode=mode)
                state = json.loads(self.raw(task))
                state['retry_check'] = value
                s.atomic_json(s.state_path(self.root, task), state)
                with self.assertRaises(s.GateError):
                    s.load(self.root, task)

    def test_explicit_null_marker_reads_as_absent(self):
        self.init()
        state = json.loads(self.raw())
        state['retry_check'] = None
        s.atomic_json(s.state_path(self.root, 'task'), state)
        s.load(self.root, 'task')
        self.begin('triage')
        self.block('triage')
        self.assertNotIn('open_failure', s.load(self.root, 'task'))
        self.begin('triage')

    def test_workflow_upgrade_does_not_add_the_marker(self):
        self.init()
        state = legacy_state(json.loads(self.raw()))
        for key in ('review_workflow', 'design_review_gate', 'retry_check'):
            state.pop(key, None)
        state['stages']['independent-verification'].update(applicable=True, status='pending', reason='')
        s.atomic_json(s.state_path(self.root, 'task'), state)
        upgraded = s.upgrade_review_workflow(self.root, 'task', 'Synthetic maintainer instruction')
        self.assertNotIn('retry_check', upgraded)
        self.begin('triage')
        self.block('triage')
        self.begin('triage')


if __name__ == '__main__':
    unittest.main()
