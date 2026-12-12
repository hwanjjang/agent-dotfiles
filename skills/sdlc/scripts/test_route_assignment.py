"""Behavioral checks for the pre-dispatch gate, provider isolation and attribution."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sdlc_state as state
from test_paired_review import fixture


def ticket():
    return dict(kind='build', task_id='T1', revision='v1', summary='Retry after disconnect',
                checks=['Exactly one object after reconnect'], scope='task',
                readiness=dict(outcome='PASS', inputs='client v1', ownership='uploader only',
                               failure_check='offline leaves queue intact', verification='run reconnect test',
                               dependencies=[], unresolved=[], split=False),
                candidates=[dict(model='codex/gpt-6.2-sol', effort=e,
                                 capabilities='Can exercise the offline suite') for e in ['medium', 'high']])


def response():
    return dict(model='jev-1.14.0', answers=dict(pick=dict(type='choice', choice='c0',
                confidence=.9, probabilities=dict(c0=.9, c1=.05, unknown=.05))))


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        import route_assignment
        self.router = route_assignment
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_unsplit_and_verified_child_only(self):
        task = ticket()
        r = self.router
        self.assertNotIn('client v1', str(r.prepare(task)))
        self.assertEqual(r.decide(task, response())['effort'], 'medium')
        for change in [dict(outcome='FAIL'), dict(ownership=''), dict(verification=''),
                       dict(unresolved=['format']), dict(dependencies=[{'task':'A'}]), dict(split=True),
                       dict(split=True, parent='P', child='P', linked=True)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.prepare(dict(task, readiness=dict(task['readiness'], **change)))
        task['readiness'].update(split=True, parent='org/repo#1', child='org/repo#2', linked=True)
        with self.assertRaises(ValueError):
            r.prepare(task)
        task['task_id'] = task['readiness']['child']
        r.prepare(task)

    def test_measured_choice_and_abstention(self):
        r = self.router
        task = ticket()
        uncertain = response()
        uncertain['answers']['pick']['confidence'] = .1
        self.assertIsNone(r.decide(task, uncertain))
        for row, accepted, cost in zip(task['candidates'], [95,94], [120,100]):
            row.update(assigned=100,accepted=accepted,total=cost,unit='credits',cohort='retries',
                       scope='task',source='local',revision='r2')
        answer = dict(type='choice',choice='match',confidence=.9,
                      probabilities=dict(match=.9,mismatch=.05,unknown=.05))
        result = dict(model='jev-1.14.0',answers=dict(c0=answer,c1=answer))
        self.assertEqual(r.decide(task,result)['effort'],'medium')
        self.assertEqual(r.decide(dict(task,gap_pp=1),result)['effort'],'high')
        del task['candidates'][0]['total']
        with self.assertRaises(ValueError):
            r.prepare(task)

    def test_provider_boundary_and_record(self):
        r = self.router
        task = ticket()
        task.pop('readiness')
        task.update(kind='review', author='google', provider='openai')
        for bad in [dict(author='openai'), dict(author='unknown'), dict(provider='anthropic'),
                    dict(candidates=[dict(task['candidates'][0], model='codex/claude-fake')])]:
            with self.assertRaises(ValueError):
                r.prepare(dict(task, **bad))
        self.assertEqual(r.provider('antigravity/claude-opus-5-5'), 'anthropic')
        self.assertEqual(r.provider('antigravity/gemini-4-neon'), 'google')
        with patch.object(r.router,'send',return_value=response()) as send:
            path=self.root/'record.json'
            rec=r.route(task,path)
            self.assertEqual(r.replay(rec), dict(model='codex/gpt-6.2-sol',effort='medium'))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('gpt-6.2', str(send.call_args))
            with self.assertRaises(ValueError):
                r.route(task,path)
            send.assert_called_once()
            rec['task']['revision']='drift'
            with self.assertRaises(ValueError):
                r.replay(rec)

    def bind(self, run, model, request, index):
        run.update(model=model, model_verified=True, effort='medium', requested_effort='medium',
                   effort_verified=True)
        request['candidates'] = [dict(c, model=model) for c in request['candidates']]
        path = self.root / f'route-{index}.json'
        with patch.object(self.router.router, 'send', return_value=response()):
            self.router.route(request, path)
        run['route'] = dict(kind='jev-route', path=path.name, sha256=state.digest(path))

    def test_independent_pair_bound_to_decision(self):
        build, review = fixture(self.root)
        build['author'].update(model='codex/gpt-6.2-sol', effort='high')
        review.update(policy='paired-v2', author=build['author'].copy())
        for i, model in enumerate(['antigravity/claude-sonnet-5-5','antigravity/gemini-4-neon']):
            run = review['attempts'][i]
            task = dict(ticket(), kind='review', author='openai', provider=run['provider'],
                        revision=review['diff_sha256'],task_id=review['candidate'])
            task.pop('readiness')
            self.bind(run, model, task, i)
        state.validate_paired_review(self.root,build,review)
        for change in [dict(effort='low'),dict(requested_effort='high'),dict(model='claude/claude-opus-5-5'),
                       dict(provider='openai'),dict(route=None)]:
            bad=copy.deepcopy(review)
            bad['attempts'][0].update(change)
            with self.assertRaises(state.GateError):
                state.validate_paired_review(self.root,build,bad)
        for run in review['attempts']:
            run.update(status='unavailable',reason='quota',verdict=None)
        with self.assertRaises(state.GateError):
            state.validate_paired_review(self.root,build,review)
        review['attempts'].append(fixture(self.root,failed=(0,1))[1]['attempts'][2])
        with self.assertRaises(state.GateError):
            state.validate_paired_review(self.root,build,review)

    def test_review_plan_has_no_fixed_pair_or_same_provider_fallback(self):
        p=state.reviewer_plan('openai')
        self.assertEqual(p['primary'],[{'provider':'anthropic'},{'provider':'google'}])
        self.assertIsNone(p['fallback'])
        with self.assertRaises(state.GateError):
            state.reviewer_plan('unknown')

def routed_fixture(root, failed=(), candidate='candidate', diff=None):
    import route_assignment as router
    build, pair = fixture(root, failed=failed)
    build['author'].update(model='codex/gpt-6.2-sol', effort='high')
    pair.update(author=build['author'].copy(), policy='paired-v2')
    for run, model in zip(pair['attempts'], ['claude/claude-sonnet-5-5','antigravity/gemini-4-neon']):
        task = dict(ticket(), kind='review', author='openai', provider=run['provider'],
                    revision=diff or pair['diff_sha256'], task_id=candidate)
        task.pop('readiness')
        task['candidates'] = [dict(c, model=model) for c in task['candidates']]
        path = root / f"route-{candidate}-{run['provider']}.json"
        with patch.object(router.router, 'send', return_value=response()):
            router.route(task, path)
        run.update(model=model, requested_effort='medium',
                   route=dict(kind='jev-route', path=path.name, sha256=state.digest(path)))
        if run['status']=='complete':
            run.update(effort='medium')
    return build, pair


class AttributionTests(unittest.TestCase):
    def test_export_only_verified_execution_without_private_fields(self):
        import reviewer_selection
        with tempfile.TemporaryDirectory() as td:
            build, review = routed_fixture(Path(td), failed=(0,))
            state.validate_paired_review(Path(td), build, review)
            lines = reviewer_selection.attribution(review, 'T1')
            self.assertEqual(len(lines), 2)
            self.assertIn('role=builder model=codex/gpt-6.2-sol effort=high', lines[0])
            self.assertIn('role=reviewer model=antigravity/gemini-4-neon effort=medium', lines[1])
            self.assertNotIn('claude', str(lines))
            self.assertNotIn('builder-context', str(lines))
            with self.assertRaises(ValueError):
                reviewer_selection.attribution(review, 'task\nExtra: text')


class LiveAssignmentTests(unittest.TestCase):
    def test_host_gate_precedes_send_and_never_affects_replay(self):
        import route_assignment as route
        with tempfile.TemporaryDirectory() as directory:
            task, record = Path(directory) / 'task', Path(directory) / 'record'
            task.write_bytes(route.router.encode(ticket()))
            def reject(data):
                raise ValueError('stale model')
            with patch.object(route.router, 'send', return_value=response()) as send, \
                 patch('sys.argv', ['route', str(task), '--send-to-jev', '--record', str(record)]), \
                 patch('sys.stdout'), patch('sys.stderr'):
                self.assertEqual(route.main(validate_live=reject), 1)
                send.assert_not_called()
                self.assertFalse(record.exists())
                self.assertEqual(route.main(), 0)
                with patch('sys.argv', ['route', str(record), '--replay']):
                    self.assertEqual(route.main(validate_live=reject), 0)
                send.assert_called_once()

    def test_joint_comparison_at_equal_and_near_equal_success(self):
        import route_assignment as route
        task = ticket()
        common = dict(scope='task', cohort='synthetic', source='fixture', revision='a',
                      assigned=1000, unit='credits', capabilities='Runs the offline checks')
        task['candidates'] = [
            dict(common, model='claude/claude-opus-5-5', effort='medium', accepted=900, total=900),
            dict(common, model='claude/claude-sonnet-5-5', effort='xhigh', accepted=906, total=1300)]
        answer = dict(type='choice', choice='match', confidence=.9,
                      probabilities=dict(match=.95, mismatch=.03, unknown=.02))
        result = dict(model='jev-1.14.0', answers=dict(c0=answer, c1=answer))
        self.assertEqual(route.decide(task, result)['effort'], 'xhigh')
        self.assertEqual(route.decide(dict(task, gap_pp=.6), result)['effort'], 'medium')
        task['candidates'][1]['accepted'] = 900
        self.assertEqual(route.decide(task, result)['effort'], 'medium')

class ContributorTests(unittest.TestCase):
    def test_each_additional_context_needs_its_provider(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            build, review = routed_fixture(root)
            for author in (build['author'], review['author']):
                author['contributing_contexts'] = ['helper']
            with self.assertRaises(state.GateError):
                state.validate_paired_review(root, build, review)
            for author in (build['author'], review['author']):
                author['contributing_providers'] = ['openai']
            state.validate_paired_review(root, build, review)
