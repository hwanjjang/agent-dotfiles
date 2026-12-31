"""Offline tests for paired PR and direct review."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import sdlc_state as s

MODELS = {'openai': 'gpt-6.2-sol', 'anthropic': 'claude-opus-5-5', 'google': 'gemini-4-neon'}
MATRIX = {'openai': ('anthropic', 'google', 'openai'),
          'anthropic': ('openai', 'google', 'anthropic'),
          'google': ('openai', 'anthropic', 'google'),
          'unknown': ('openai', 'anthropic', 'google')}


def legacy_state(state):
    """Represent a task initialized before paired review existed."""
    state.pop('reviewer_policy')
    state.pop('role_contract', None)  # The 2026-12-13 role contract is newer still.
    state.pop('retry_check', None)  # So is the 2026-12-13 retry check.
    state['events'][0].pop('reviewer_policy')
    state.pop('ci_evidence_gate', None)
    state['events'][0].pop('ci_evidence_gate', None)
    return state


def fixture(root, author='openai', failed=()):
    def ref(name, kind):
        path = root / name
        path.write_text(name)
        return dict(kind=kind, path=name, sha256=s.digest(path))

    diff = ref('candidate.diff', 'change-record')
    identity = dict(provider=author, account='builder', context_id='builder-context')
    build = dict(author=identity, outputs=[diff], candidate='candidate')
    scope = dict(candidate='candidate', head='1' * 40, base_sha='a' * 40, diff_sha256=diff['sha256'])
    review = dict(scope, policy='paired-v1', base='main', author=identity.copy(),
                  record_url='https://example.test/reviews/1', record_id='round',
                  verdict='PASS', findings=[], author_changes_remaining=[], attempts=[])
    for i, provider in enumerate(MATRIX[author]):
        if i == 2 and not {0, 1} <= set(failed):
            break
        attempt = dict(scope, provider=provider, account=provider, model=MODELS[provider],
                       record_id=f'run-{i}', requested_effort='high', finding_ids=[],
                       evidence=ref(f'run-{i}.txt', 'review-observation'))
        if i in failed:
            attempt.update(status='unavailable', reason='quota')
        else:
            attempt.update(status='complete', context_id=f'reviewer-{i}', independent=True,
                           model_verified=True, model_selection_source='fixture',
                           model_selection_time='2026-12-12', effort_verified=True, effort='high',
                           coverage='full', verdict='PASS')
        review['attempts'].append(attempt)
    return build, review


class PairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def check(self, build, review):
        s.validate_paired_review(self.root, build, review, 'paired-v1')

    def test_matrix_and_outages(self):
        for author, expected in MATRIX.items():
            plan = s.reviewer_plan(author, 'paired-v1')
            self.assertEqual(tuple(x['provider'] for x in plan['primary'] + [plan['fallback']]), expected)
            for failed in [(), (0,), (1,), (0, 1)]:
                self.check(*fixture(self.root, author, failed))
            with self.assertRaises(s.GateError):
                self.check(*fixture(self.root, author, (0, 1, 2)))
        for bad in ('agy', 'antigravity', 'xai', 'grok', ''):
            with self.assertRaises(s.GateError):
                s.reviewer_plan(bad)

    def test_missing_dissent_partial_and_substitution(self):
        build, review = fixture(self.root)
        for field, bad in [('status', 'partial'), ('verdict', 'CHANGES_REQUIRED'), ('provider', 'antigravity'),
                           ('provider', 'xai'), ('provider', 'openai'), ('model', 'claude-sonnet-5-5'),
                           ('effort', 'medium'), ('requested_effort', 'low'), ('model_verified', False),
                           ('context_id', 'reviewer-1'), ('context_id', 'builder-context'),
                           ('coverage', 'partial'), ('head', '2'*40), ('base_sha', '3'*40),
                           ('candidate', 'older'), ('diff_sha256', '4'*64), ('record_id', 'run-1'),
                           ('read_only_required', True), ('finding_ids', ['lost'])]:
            broken = copy.deepcopy(review)
            broken['attempts'][0][field] = bad
            with self.subTest(field=field, bad=bad), self.assertRaises(s.GateError):
                self.check(build, broken)
        for attempts in [[], review['attempts'][:1], review['attempts'][:1]*2]:
            with self.assertRaises(s.GateError):
                self.check(build, dict(review, attempts=attempts))
        with self.assertRaises(s.GateError):
            self.check(build, dict(review, author=dict(review['author'], provider='unknown')))
        (self.root / 'candidate.diff').write_text('different diff')
        with self.assertRaises(s.GateError):
            self.check(build, review)

    def test_fallback_must_be_earned(self):
        build, review = fixture(self.root, failed=(0, 1))
        for i, changes in [(0, dict(reason='disagreement')), (0, dict(head='9'*40)),
                           (1, dict(provider='anthropic')), (1, dict(verdict='CHANGES_REQUIRED')),
                           (1, dict(evidence=review['attempts'][0]['evidence'])),
                           (2, dict(context_id='builder-context')), (2, dict(model='gpt-6.2-astra'))]:
            broken = copy.deepcopy(review)
            broken['attempts'][i].update(changes)
            with self.subTest(changes=changes), self.assertRaises(s.GateError):
                self.check(build, broken)
        early = fixture(self.root, failed=(0,))[1]
        early['attempts'].append(review['attempts'][2])
        with self.assertRaises(s.GateError):
            self.check(build, early)
        (self.root / 'run-1.txt').write_text('run-0.txt')
        review['attempts'][1]['evidence']['sha256'] = s.digest(self.root / 'run-1.txt')
        with self.assertRaises(s.GateError):
            self.check(build, review)

    def test_direct_snapshot_and_findings(self):
        from test_sdlc_state import finding
        build, review = fixture(self.root, failed=(0,))
        build.update(head=review['head'], base_sha=review['base_sha'])
        review['attempts'][0]['finding_ids'] = ['ANT-1']
        review['findings'] = [finding('ANT-1', resolved=False)]
        with self.assertRaises(s.GateError):
            self.check(build, review)
        review['findings'] = [finding('ANT-1')]
        self.check(build, review)
        cli = [sys.executable, str(Path(s.__file__).with_name('reviewer_selection.py')),
               'check', '--historical-v1', '--root', str(self.root), '--snapshot', str(self.root / 'build.json'),
               '--review', str(self.root / 'review.json')]
        (self.root / 'review.json').write_text(json.dumps(review))
        for expected, head in [(0, review['head']), (2, 'b'*40), (2, None)]:
            (self.root / 'build.json').write_text(json.dumps(dict(build, head=head)))
            result = subprocess.run(cli, text=True, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stderr)

    def test_contributor_and_launcher_cannot_establish_independence(self):
        build, review = fixture(self.root, 'google')
        for record in [build, review]:
            record['author']['contributing_contexts'] = ['reviewer-0']
        with self.assertRaises(s.GateError):
            self.check(build, review)
        for launcher in ['antigravity/gemini-4-neon', 'antigravity:gemini', 'agy-cli', 'paseo profile']:
            with self.subTest(launcher=launcher), self.assertRaises(s.GateError):
                s.provider_identity(launcher)
        build['author']['contributing_contexts'] = 'not-an-array'
        with self.assertRaises(s.GateError):
            s.review_scope(self.root, build, 'paired-v1')

    def test_plan_cli(self):
        cli = [sys.executable, str(Path(s.__file__).with_name('reviewer_selection.py')), 'plan']
        plan = json.loads(subprocess.check_output(cli + ['anthropic']))
        self.assertEqual([r['provider'] for r in plan['primary']], ['openai', 'google'])
        self.assertEqual(subprocess.run(cli + ['agy'], capture_output=True).returncode, 2)

    def test_design_excludes_grok(self):
        from test_design_review_gate import reviewer_fields
        for slot in (1, 2):
            config = dict(reviewer_fields(slot=slot), status='reviewed')
            if slot == 1:
                config['provider'] = 'xai'
            else:
                config['unavailable_reviewers'][0]['provider'] = 'grok'
            with self.assertRaisesRegex(s.GateError, 'Grok is excluded'):
                s.validate_design_review(self.root, {'reviewer_policy': 'paired-v1'}, {'design_review': config})


    def test_version_guard(self):
        state = s.initialize(self.root, 'pair', 'implementation', 'behavior', 'pr', ['AC1'])
        self.assertEqual(state['reviewer_policy'], 'paired-v2')
        for marker in [None, 'old']:
            damaged = copy.deepcopy(state)
            if marker is None:
                del damaged['events'][0]['reviewer_policy']
            else:
                damaged['events'][0]['reviewer_policy'] = marker
            s.atomic_json(s.state_path(self.root, 'pair'), damaged)
            with self.assertRaises(s.GateError):
                s.load(self.root, 'pair')
        for field in [None, 'old']:
            damaged = copy.deepcopy(state)
            if field is None:
                del damaged['reviewer_policy']
            else:
                damaged['reviewer_policy'] = field
            s.atomic_json(s.state_path(self.root, 'pair'), damaged)
            with self.assertRaises(s.GateError):
                s.load(self.root, 'pair')
