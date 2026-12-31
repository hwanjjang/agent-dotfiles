"""TDD regression tests for SDLC merge Go/No-Go stop rules (2026-12-12)."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import sdlc_state as s
from test_paired_review import legacy_state
from test_role_contract import COORDINATOR, add_build_route
from test_route_assignment import routed_fixture as pair_fixture

SHA_A = 'a' * 40
SHA_B = 'b' * 40
HEAD_SHA = '1' * 40
MAIN_SHA = '2' * 40


def ci_pair(*, head=HEAD_SHA, base='main', base_sha=SHA_A, attempt=1):
    pins = dict(repository='fixture/repo', pr_number=1, event='pull_request', base=base,
                head=head, base_sha=base_sha, tested_merge_sha='3' * 40,
                workflow='.github/workflows/ci.yml', run_id=10, run_attempt=attempt)
    names = ['Repository checks', 'Packaging']
    return (dict(pins, required_checks=names),
            dict(pins, status='completed', conclusion='success', checks=[
                dict(name=name, run_id=pins['run_id'], run_attempt=pins['run_attempt'],
                     status='completed', conclusion='success') for name in names
            ]))


def ci_evidence(ref, expected, observed):
    return [
        ref('ci-expectation.json', expected, 'ci-expectation'),
        ref('ci-observation.json', observed, 'ci-observation'),
    ]


def add_passing_ci(ref, gate):
    gate.update(repository='fixture/repo', pr_url='https://example.test/fixture/repo/pull/1')
    gate['evidence'].extend(ci_evidence(ref, *ci_pair(
        head=gate['head'], base=gate['base'], base_sha=gate['base_sha'])))


def reviewer(slot=1, provider='anthropic', base_sha=SHA_A):
    config = dict(
        author_provider='openai', provider=provider, author_account='builder',
        account='reviewer', model='fixture-model', context_id='review-context',
        builder_context_id='build-context', independent=True,
        model_selection_source='fixture catalog', model_selection_time='2026-12-12',
        latest_ga_model_verified=True, requested_effort='high', effort='high',
        effort_verified=True, requested_mode='auto', mode='auto', mode_verified=True,
        reviewer_slot=slot, unavailable_reviewers=[
            dict(slot=i, provider='anthropic', account=f'reviewer-{i}',
                 reason='Required check could not run', evidence=f'observation-{i}')
            for i in range(1, slot)],
    )
    if base_sha is not None:
        config['base_sha'] = base_sha
    return config


class MergeStopRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def ref(self, name, value, kind=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        return dict(kind=kind or name, path=name, sha256=s.digest(path))

    def cli(self, command, *args, task='task', success=True):
        result = subprocess.run(
            [sys.executable, "-B", str(Path(s.__file__)), command,
             '--root', str(self.root), '--task', task, *args],
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout + result.stderr)
        return json.loads(result.stdout if success else result.stderr)

    def build_merge_gate(self, *, include_ci=True, **overrides):
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-gate.json').read_text())
        gate.update(
            head=HEAD_SHA,
            base='main',
            base_sha=SHA_A,
            candidate='candidate',
            delegated=True,
            required_ci_passed=True,
            protections_satisfied=True,
            human_requests_resolved=True,
            production_trigger='none',
            residual_risk_status='clear',
            residual_risk_summary='Reversible docs/validator change; no irreversible blast radius.',
            remote_state_verified=True,
            authority_source='AK fixture merge authorization',
            checked_at='2026-12-12T07:00:00Z',
            remote_record='https://example.test/pr/1',
            evidence=[self.ref('merge-obs.txt', b'Fresh remote observation', 'observation')],
        )
        gate.update(overrides)
        if include_ci:
            add_passing_ci(self.ref, gate)
        return gate

    def advance_task_to_pr_review(self, task='task', endpoint='main', base_sha=SHA_A, strip_gate=False):
        self.cli('init', '--mode', 'implementation', '--change-kind', 'non-executable',
                 '--endpoint', endpoint, '--criteria', 'AC1', task=task)
        # Existing tasks with optional base pins predate the paired review gate.
        if base_sha is None:
            state = s.load(self.root, task)
            legacy_state(state)
            if strip_gate:
                state.pop('merge_stop_gate', None)
            s.atomic_json(s.state_path(self.root, task), state)
        self.cli('skip', '--stage', 'design', '--reason', 'No structural change', task=task)
        self.cli('skip', '--stage', 'test-design', '--reason', 'Content-only fixture', task=task)

        def receipt(stage, extra_outputs=(), **fields):
            state = s.load(self.root, task)
            number = state['stages'][stage]['iterations_started']
            refs = [self.ref(f'{task}-{stage}-{number}.txt', b'Fixture stage evidence', stage), *extra_outputs]
            return dict(
                iteration=number, decision='PROCEED', reason='Fixture evidence assessed',
                authority_source='test fixture only', candidate='candidate', next_action='Next stage',
                inputs=s.required_inputs(state, stage), outputs=refs,
                assessment=dict(assessor='test', summary='Fixture checked', criteria=['AC1']),
                **fields,
            )

        def finish(stage, value, success=True):
            p = self.root / f'{task}-receipt.json'
            p.write_text(json.dumps(value))
            return self.cli('finish', '--stage', stage, '--receipt', str(p), task=task, success=success)

        build, pair = pair_fixture(self.root)
        for stage in ('triage', 'intent', 'investigation', 'spec', 'plan', 'build', 'self-verification'):
            self.cli('begin', '--stage', stage, '--objective', f'Run {stage}', task=task)
            extra = []
            fields = {}
            if stage == 'plan':
                sc_ref = self.ref(f'{task}-scenarios.json', dict(scenarios=[dict(
                    id='S1', user='Coordinator', goal='Verify merge gate',
                    prerequisites='PR reviewed', steps=['Validate gate'],
                    expected='Gate enforces rules', failure='Unsafe merge blocked', criteria=['AC1'],
                )]), 'user-scenarios')
                extra.append(sc_ref)
                fields['design_review'] = dict(
                    status='skipped',
                    skip_reason='Fixture skipping design with all triggers false',
                    skip_criteria_checked={k: False for k in s.DESIGN_REVIEW_SKIP_CRITERIA},
                )
            elif stage == 'build':
                fields['author'] = build['author']
                extra.extend([
                    *build['outputs'],
                    self.ref(f'{task}-source.md', b'Updated fixture', 'candidate-source'),
                ])
            elif stage == 'self-verification':
                log = self.ref(f'{task}-content-check.txt', b'Checked', 'execution-log')
                data = dict(
                    candidate='candidate', scenarios=[], not_applicable_reason='Fixture',
                    runs=[dict(id='doc1', phase='document', candidate='candidate', command='check',
                               environment='temp', observed='ok', evidence=log['path'], exit_code=0, status='passed')],
                )
                extra.extend([
                    log,
                    self.ref(f'{task}-results.json', data, 'test-results'),
                    self.ref(f'{task}-docs.json', dict(
                        checked=True, summary='No product/manual change',
                        new_feature=False, ux_ui_changed=False, updates=[], manual=None,
                    ), 'documentation'),
                ])
            value = receipt(stage, extra, **fields)
            if stage == 'build':
                # New PR tasks bind the routed builder; reviews carry the same author record.
                add_build_route(self.root, task, value)
                pair['author'] = copy.deepcopy(build['author'])
            finish(stage, value)

        self.cli('begin', '--stage', 'pr-review', '--objective', 'Review candidate', task=task)
        review = dict(
            reviewer(base_sha=base_sha),
            candidate='candidate', head=HEAD_SHA, base='main', verdict='PASS',
            record_url='https://example.test/pr/1#review', record_id='rev-1',
            findings=[], author_changes_remaining=[],
        )
        return receipt, finish, pair if base_sha is not None else review

    def test_main_endpoint_records_merge_stop_gate_and_others_do_not(self):
        main_state = s.initialize(self.root, 'main-task', 'implementation', 'behavior', 'main', ['AC1'])
        self.assertEqual(main_state.get('merge_stop_gate'), '2026-12-12')
        for ep in ('local', 'pr', 'pre-merge'):
            st = s.initialize(self.root, f'ep-{ep}', 'implementation', 'behavior', ep, ['AC1'])
            self.assertNotIn('merge_stop_gate', st)

    def test_load_rejects_invalid_merge_stop_gate_marker(self):
        state = s.initialize(self.root, 'bad-gate', 'implementation', 'behavior', 'main', ['AC1'])
        state['merge_stop_gate'] = '2099-01-01'
        s.atomic_json(s.state_path(self.root, 'bad-gate'), state)
        with self.assertRaises(s.GateError):
            s.load(self.root, 'bad-gate')

        pm = s.initialize(self.root, 'bad-ep', 'implementation', 'behavior', 'pre-merge', ['AC1'])
        pm['merge_stop_gate'] = '2026-12-12'
        s.atomic_json(s.state_path(self.root, 'bad-ep'), pm)
        with self.assertRaises(s.GateError):
            s.load(self.root, 'bad-ep')

    def test_commit_sha_and_base_sha_pair_validation(self):
        self.assertTrue(s.is_commit_sha(SHA_A))
        for bad in ('main', 'A' * 40, 'a' * 39, 'a' * 41, SHA_A + '\n', ' ' * 40, '', None, False, 0, [], {}):
            self.assertFalse(s.is_commit_sha(bad), f'Expected invalid commit SHA: {bad!r}')

        # Optional mode: both absent allowed, asymmetric or invalid rejected
        s.validate_base_sha_pair(None, None, required=False)
        s.validate_base_sha_pair('', '', required=False)
        s.validate_base_sha_pair(None, '', required=False)
        s.validate_base_sha_pair(SHA_A, SHA_A, required=False)
        for left, right in (
            (SHA_A, None), (SHA_A, ''), (None, SHA_A), ('', SHA_A),
            (SHA_A, SHA_B), (SHA_A, 'main'), (SHA_A + '\n', SHA_A + '\n'),
            (False, None), (None, 0), ([], ''), ('', {}),
        ):
            with self.subTest(left=left, right=right), self.assertRaises(s.GateError):
                s.validate_base_sha_pair(left, right, required=False)

        # Required mode: absent rejected, matching 40-hex passes
        s.validate_base_sha_pair(SHA_A, SHA_A, required=True)
        for left, right in ((None, None), ('', ''), (SHA_A, SHA_B), ('main', 'main'), (SHA_A + '\n', SHA_A + '\n')):
            with self.subTest(required_left=left, required_right=right), self.assertRaises(s.GateError):
                s.validate_base_sha_pair(left, right, required=True)

    def test_validate_residual_risk_gated_and_nongated(self):
        # Required mode
        s.validate_residual_risk({'residual_risk_status': 'clear', 'residual_risk_summary': 'Checked rollback'}, required=True)
        for bad_gate in (
            {},
            {'residual_risk_status': 'unknown', 'residual_risk_summary': 'Not checked'},
            {'residual_risk_status': 'needs-human', 'residual_risk_summary': 'Migration needs sign-off'},
            {'residual_risk_status': 'clear'},
            {'residual_risk_status': 'clear', 'residual_risk_summary': ''},
            {'residual_risk_status': 'clear', 'residual_risk_summary': '   '},
            {'residual_risk_status': 'clear', 'residual_risk_summary': 123},
            {'residual_risk_status': 'other', 'residual_risk_summary': 'Invalid'},
        ):
            with self.subTest(required_bad=bad_gate), self.assertRaises(s.GateError):
                s.validate_residual_risk(bad_gate, required=True)

        # Non-gated mode
        s.validate_residual_risk({}, required=False)
        s.validate_residual_risk({'residual_risk_status': None}, required=False)
        s.validate_residual_risk({'residual_risk_status': None, 'residual_risk_summary': ''}, required=False)
        s.validate_residual_risk({'residual_risk_status': 'clear', 'residual_risk_summary': 'Clean'}, required=False)
        for bad_gate in (
            {'residual_risk_status': None, 'residual_risk_summary': 123},
            {'residual_risk_status': None, 'residual_risk_summary': False},
            {'residual_risk_status': 'needs-human', 'residual_risk_summary': 'Irreversible'},
            {'residual_risk_status': 'unknown', 'residual_risk_summary': 'Unassessed'},
            {'residual_risk_status': 'clear'},
            {'residual_risk_status': 'clear', 'residual_risk_summary': None},
            {'residual_risk_status': 'clear', 'residual_risk_summary': '  '},
            {'residual_risk_status': 'clear', 'residual_risk_summary': []},
            {'residual_risk_status': False, 'residual_risk_summary': 'Bad type'},
        ):
            with self.subTest(optional_bad=bad_gate), self.assertRaises(s.GateError):
                s.validate_residual_risk(bad_gate, required=False)

    def test_paired_review_renewal_after_build_and_verification(self):
        from test_sdlc_state import finding
        receipt, finish, original = self.advance_task_to_pr_review()
        previous = finding('ANT-1', resolved=False)
        blocked = receipt('pr-review', review=dict(findings=[previous]))
        blocked.update(decision='BLOCKED', reason='Correction required')
        finish('pr-review', blocked)
        for stage in ('build', 'self-verification', 'pr-review', 'correction'):
            resolution = (('--resolution', 'Synthetic human decision: retry after the recorded failure (fixture)')
                          if stage == 'build' else ())
            self.cli('begin', '--stage', stage, '--objective', 'Verify corrected candidate', *resolution)
            if stage == 'build':
                change = self.ref('fixed.diff', b'+fix', 'change-record')
                value = receipt(stage, [change, self.ref('fixed.md', b'fixed', 'candidate-source')],
                                author=original['author'], coordinator=dict(context_id=COORDINATOR))
            elif stage == 'self-verification':
                log = self.ref('new.log', b'checked again', 'execution-log')
                results = dict(candidate='fixed', scenarios=[], not_applicable_reason='Fixture',
                               runs=[dict(id='doc2', phase='document', candidate='fixed', command='check',
                                          environment='temp', observed='ok', evidence=log['path'],
                                          exit_code=0, status='passed')])
                docs = dict(checked=True, summary='Rechecked', new_feature=False, ux_ui_changed=False,
                            updates=[], manual=None)
                value = receipt(stage, [log, self.ref('new.json', results, 'test-results'),
                                        self.ref('docs.json', docs, 'documentation')])
            elif stage == 'pr-review':
                stale = dict(receipt(stage, review=original), candidate='fixed')
                finish(stage, stale, success=False)
                # The original reporter is unavailable. The remaining reviewer confirms the fix.
                _, renewed = pair_fixture(self.root, failed=(0,), candidate='fixed', diff=change['sha256'])
                for record in [renewed, *renewed['attempts']]:
                    record.update(candidate='fixed', head='8'*40, diff_sha256=change['sha256'])
                renewed['author'] = copy.deepcopy(original['author'])
                value = receipt(stage, review=renewed)
                finish(stage, dict(value, candidate='fixed'), success=False)
                renewed['findings'] = [finding('ANT-1')]
            else:
                value = receipt(stage)
            finish(stage, dict(value, candidate='fixed'))
        gate = self.build_merge_gate(head='8'*40, candidate='fixed')
        self.ref('gate.json', gate)
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'gate.json'))

    def test_paired_premerge_checks_every_account(self):
        receipt, finish, review = self.advance_task_to_pr_review(task='pair', endpoint='pre-merge')
        finish('pr-review', receipt('pr-review', review=dict(review, attempts=review['attempts'][:1])), success=False)
        finish('pr-review', receipt('pr-review', review=review))
        state = s.load(self.root, 'pair')
        assets = Path(s.__file__).parent.parent / 'assets'
        auth = json.loads((assets / 'pre-merge-authority.json').read_text())
        auth.update(task_id='pair', repository='fixture/repo', source='Fixture',
                    accounts=[dict(id='builder', provider='openai'), dict(id='anthropic', provider='anthropic')])
        gate = json.loads((assets / 'merge-ready.json').read_text())
        gate.update(head=HEAD_SHA, base='main', base_sha=SHA_A, candidate='candidate', repository='fixture/repo',
                    pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-12',
                    remote_record='obs', production_trigger='none', merge_ready=True, push_verified=True,
                    pr_verified=True, mergeable=True, required_ci_passed=True, protections_satisfied=True,
                    human_requests_resolved=True, remote_state_verified=True,
                    evidence=[self.ref('pair-obs.txt', b'obs', 'observation')],
                    authority=self.ref('auth.json', auth, 'pre-merge-authority'))
        with self.assertRaisesRegex(s.GateError, 'outside authority'):
            s.validate_premerge_readiness(self.root, state, gate)
        auth['accounts'].append(dict(id='google', provider='google'))
        gate['authority'] = self.ref('auth.json', auth, 'pre-merge-authority')
        add_passing_ci(self.ref, gate)
        s.validate_premerge_readiness(self.root, state, gate)

    def test_premerge_readiness_enforces_optional_base_sha_and_residual_risk(self):
        receipt, finish, review = self.advance_task_to_pr_review(task='pm', endpoint='pre-merge', base_sha=None)
        finish('pr-review', receipt('pr-review', review=review))
        state = s.load(self.root, 'pm')
        authority = json.loads((Path(s.__file__).parent.parent / 'assets/pre-merge-authority.json').read_text())
        authority.update(
            task_id='pm', repository='fixture/repo', source='Fixture',
            accounts=[dict(id='builder', provider='openai'), dict(id='reviewer', provider='anthropic')],
        )
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-ready.json').read_text())
        for key in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable', 'required_ci_passed',
                    'protections_satisfied', 'human_requests_resolved', 'remote_state_verified'):
            gate[key] = True
        gate.update(
            head=HEAD_SHA, base='main', candidate='candidate', repository='fixture/repo',
            pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-12',
            remote_record='obs-1', production_trigger='none',
            authority=self.ref('pm-auth.json', authority, 'pre-merge-authority'),
            evidence=[self.ref('pm-obs.txt', b'obs', 'observation')],
        )
        # Backward compatible with assets/merge-ready.json when omitted
        s.validate_premerge_readiness(self.root, state, gate)

        # Explicitly escalated or unassessed residual risk fails on pre-merge readiness too
        for bad_status in ('needs-human', 'unknown'):
            bad = copy.deepcopy(gate)
            bad['residual_risk_status'] = bad_status
            bad['residual_risk_summary'] = 'Requires review'
            with self.assertRaises(s.GateError):
                s.validate_premerge_readiness(self.root, state, bad)

        # Asymmetric base_sha on gate when review omitted base_sha fails
        bad_sha = copy.deepcopy(gate)
        bad_sha['base_sha'] = SHA_A
        with self.assertRaises(s.GateError):
            s.validate_premerge_readiness(self.root, state, bad_sha)

        # Valid clear residual_risk passes
        good = copy.deepcopy(gate)
        good['residual_risk_status'] = 'clear'
        good['residual_risk_summary'] = 'No irreversible risk'
        s.validate_premerge_readiness(self.root, state, good)

    def test_legacy_main_task_remains_compatible_and_blocks_explicit_drift_or_null_merge(self):
        receipt, finish, review = self.advance_task_to_pr_review(
            task='legacy', endpoint='main', base_sha=None, strip_gate=True
        )
        finish('pr-review', receipt('pr-review', review=review))
        gate = self.build_merge_gate(include_ci=False)
        gate.pop('base_sha')
        gate.pop('residual_risk_status')
        gate.pop('residual_risk_summary')
        gate_path = self.root / 'legacy-gate.json'
        gate_path.write_text(json.dumps(gate))
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(gate_path), task='legacy')

        # Explicitly escalated residual_risk_status still blocks legacy main
        bad_gate = copy.deepcopy(gate)
        bad_gate['residual_risk_status'] = 'needs-human'
        bad_gate['residual_risk_summary'] = 'Destructive migration'
        bad_path = self.root / 'legacy-bad-gate.json'
        bad_path.write_text(json.dumps(bad_gate))
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(bad_path), task='legacy', success=False)

        # merge: null raises GateError (exit 2), not AttributeError
        self.cli('begin', '--stage', 'merge', '--objective', 'Legacy merge', task='legacy')
        finish('merge', receipt('merge', merge_gate=gate, merge=None), success=False)

        # Asymmetric base_sha on merge receipt when review omitted base_sha is rejected
        bad_merge = dict(
            delegated=True, production_trigger='none', protections_satisfied=True,
            required_ci_passed=True, base='main', base_sha=SHA_A, expected_head=HEAD_SHA,
            main_commit=MAIN_SHA, record_url='https://example.test/pr/1#merge', remote_main_verified=True,
        )
        finish('merge', receipt('merge', merge_gate=gate, merge=bad_merge), success=False)

        # Explicit non-clear residual_risk_status on legacy merge receipt is rejected
        bad_merge2 = copy.deepcopy(bad_merge)
        bad_merge2.pop('base_sha')
        bad_merge2['residual_risk_status'] = 'needs-human'
        finish('merge', receipt('merge', merge_gate=gate, merge=bad_merge2), success=False)

        # Clean legacy merge succeeds
        good_merge = copy.deepcopy(bad_merge)
        good_merge.pop('base_sha')
        finish('merge', receipt('merge', merge_gate=gate, merge=good_merge))

    def test_cli_main_endpoint_end_to_end_merge_stop_rules(self):
        receipt, finish, review = self.advance_task_to_pr_review(task='mainflow', endpoint='main', base_sha=SHA_A)

        # pr-review must reject branch name or missing base_sha on gated main tasks
        for bad_sha in ('main', '', None, SHA_A + '\n', False):
            bad_rev = copy.deepcopy(review)
            if bad_sha is None:
                bad_rev.pop('base_sha', None)
            else:
                bad_rev['base_sha'] = bad_sha
            finish('pr-review', receipt('pr-review', review=bad_rev), success=False)

        finish('pr-review', receipt('pr-review', review=review))

        # pre-merge checkpoint rejects base_sha drift, branch name, unknown/needs-human, empty summary
        for overrides in (
            {'base_sha': SHA_B},
            {'base_sha': 'main'},
            {'base_sha': ''},
            {'residual_risk_status': 'unknown'},
            {'residual_risk_status': 'needs-human'},
            {'residual_risk_summary': ''},
            {'residual_risk_summary': '   '},
        ):
            bad = self.build_merge_gate(**overrides)
            p = self.root / 'bad-main-gate.json'
            p.write_text(json.dumps(bad))
            self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(p), task='mainflow', success=False)

        good_gate = self.build_merge_gate()
        good_path = self.root / 'good-main-gate.json'
        good_path.write_text(json.dumps(good_gate))
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(good_path), task='mainflow')

        # Merge stage rejects merge: null, drifted base_sha, and non-clear residual_risk_status
        self.cli('begin', '--stage', 'merge', '--objective', 'Integrate verified PR', task='mainflow')
        finish('merge', receipt('merge', merge_gate=good_gate, merge=None), success=False)

        merge_body = dict(
            delegated=True, production_trigger='none', protections_satisfied=True,
            required_ci_passed=True, base='main', base_sha=SHA_A, expected_head=HEAD_SHA,
            residual_risk_status='clear', main_commit=MAIN_SHA,
            record_url='https://example.test/pr/1#merge', remote_main_verified=True,
        )
        for overrides in (
            {'base_sha': SHA_B},
            {'base_sha': ''},
            {'base': 'another-branch'},
            {'main_commit': 'not-a-commit'},
            {'residual_risk_status': 'needs-human'},
            {'residual_risk_status': 'unknown'},
        ):
            bad_m = copy.deepcopy(merge_body)
            bad_m.update(overrides)
            finish('merge', receipt('merge', merge_gate=good_gate, merge=bad_m), success=False)

        finish('merge', receipt('merge', merge_gate=good_gate, merge=merge_body))

        self.cli('begin', '--stage', 'completion', '--objective', 'Complete main integration', task='mainflow')
        finish('completion', receipt('completion', documentation_final_checked=True, author_changes_remaining=[]))
        self.cli('validate', '--checkpoint', 'completion', task='mainflow')
        self.ref('ci-observation.json', dict(ci_pair()[1], conclusion='failure'))
        failure = self.cli('validate', '--checkpoint', 'completion', task='mainflow', success=False)
        self.assertIn('Stale ci-observation', failure['error'])

    def ci_gate(self, endpoint, task):
        gate = self.build_merge_gate(include_ci=False, repository='fixture/repo',
                                     pr_url='https://example.test/fixture/repo/pull/1')
        if endpoint == 'pre-merge':
            assets = Path(s.__file__).parent.parent / 'assets'
            authority = json.loads((assets / 'pre-merge-authority.json').read_text())
            authority.update(task_id=task, repository='fixture/repo', source='Fixture',
                             accounts=[dict(id=provider, provider=provider) for provider in ('anthropic', 'google')]
                             + [dict(id='builder', provider='openai')])
            gate.update(merge_ready=True, push_verified=True, pr_verified=True, mergeable=True,
                        merge_authorized=False, auto_merge_enabled=False, merge_queue_enqueued=False,
                        authority=self.ref('ci-authority.json', authority, 'pre-merge-authority'))
        return gate

    def test_ci_checkpoint_blocks_contradictions(self):
        for endpoint in ('main', 'pre-merge'):
            self.root = Path(self.tmp.name) / endpoint
            self.root.mkdir()
            receipt, finish, review = self.advance_task_to_pr_review(task=endpoint, endpoint=endpoint)
            finish('pr-review', receipt('pr-review', review=review))
            gate = self.ci_gate(endpoint, endpoint)
            path = str(self.root / 'ci-gate.json')
            for field, value in (
                ('head', '4' * 40), ('base_sha', SHA_B), ('conclusion', 'failure'),
                ('checks', [dict(name='Unrelated', run_id=10, run_attempt=1,
                                 status='completed', conclusion='success')]),
            ):
                with self.subTest(endpoint=endpoint, field=field):
                    expected, observed = ci_pair()
                    observed[field] = value
                    self.ref('ci-gate.json', dict(gate, evidence=ci_evidence(self.ref, expected, observed)))
                    self.cli('validate', '--checkpoint', 'pre-merge', '--gate', path,
                             task=endpoint, success=False)
            for attempt in (1, 2):
                with self.subTest(endpoint=endpoint, attempt=attempt):
                    self.ref('ci-gate.json', dict(gate, evidence=ci_evidence(self.ref, *ci_pair(attempt=attempt))))
                    self.cli('validate', '--checkpoint', 'pre-merge', '--gate', path, task=endpoint)

    def test_ci_checkpoint_requires_complete_bound_evidence(self):
        for endpoint in ('main', 'pre-merge'):
            self.root = Path(self.tmp.name) / endpoint
            self.root.mkdir()
            receipt, finish, review = self.advance_task_to_pr_review(endpoint=endpoint)
            finish('pr-review', receipt('pr-review', review=review))
            gate = self.ci_gate(endpoint, 'task')

            def reject(**overrides):
                self.ref('ci-gate.json', dict(gate, **overrides))
                return self.cli('validate', '--checkpoint', 'pre-merge', '--gate',
                                str(self.root / 'ci-gate.json'), success=False)

            for field, value in (
                ('repository', 'other/repo'), ('pr_number', 2), ('workflow', 'Different workflow'),
                ('event', 'push'), ('base', 'other'), ('tested_merge_sha', '4' * 40), ('run_id', 11),
                ('run_attempt', 2), ('run_attempt', True), ('pr_number', True), ('run_id', 0),
                ('status', 'in_progress'), ('conclusion', 'cancelled'), ('conclusion', 'skipped'),
                ('checks', None), ('head', 'A' * 40),
            ):
                with self.subTest(endpoint=endpoint, field=field, value=value):
                    expected, observed = ci_pair()
                    reject(evidence=ci_evidence(self.ref, expected, dict(observed, **{field: value})))

            for field, value in (
                ('run_attempt', 2), ('run_id', 11), ('run_id', True), ('status', 'queued'),
                ('conclusion', 'skipped'), ('conclusion', 'cancelled'), ('conclusion', 'failure'),
            ):
                with self.subTest(endpoint=endpoint, job_field=field, value=value):
                    expected, observed = ci_pair()
                    observed['checks'][0][field] = value
                    reject(evidence=ci_evidence(self.ref, expected, observed))

            expected, observed = ci_pair()
            refs = ci_evidence(self.ref, expected, observed)
            for label, bad_refs in (
                ('no structured refs', gate['evidence']), ('no observation', refs[:1]),
                ('duplicate ref', [*refs, refs[0]]),
                ('missing source', [refs[0], dict(refs[1], path='missing.json')]),
                ('stale digest', [refs[0], dict(refs[1], sha256='0' * 64)]),
            ):
                with self.subTest(endpoint=endpoint, evidence=label):
                    reject(evidence=bad_refs)
            reject(evidence=refs, pr_url='https://example.test/fixture/repo/pull/2')
            reject(evidence=refs, repository='other/repo')
            for patch in ({'event': 'pull_request_target'}, {'head': '4' * 40}, {'base_sha': SHA_B},
                          {'base': 'other'}, {'run_id': True}):
                with self.subTest(endpoint=endpoint, matching_bad_pins=patch):
                    reject(evidence=ci_evidence(self.ref, dict(expected, **patch), dict(observed, **patch)))
            for names in ([], ['  '], ['Packaging', 'Packaging']):
                reject(evidence=ci_evidence(self.ref, dict(expected, required_checks=names), observed))
            reject(evidence=ci_evidence(self.ref, expected, dict(observed, checks=observed['checks'] * 2)))
            reject(evidence=ci_evidence(self.ref, expected, b'not JSON'))
            duplicate = b'{"status":"pending",' + json.dumps(observed).encode()[1:]
            failure = reject(evidence=ci_evidence(self.ref, expected, duplicate))
            self.assertIn('Duplicate JSON key', failure['error'])
            combined = self.ref('combined.json', dict(expected, **observed), 'ci-expectation')
            os.link(self.root / 'combined.json', self.root / 'same-file.json')
            reject(evidence=[combined, dict(combined, path='same-file.json', kind='ci-observation')])
            os.mkfifo(self.root / 'ci-pipe')
            reject(evidence=[refs[0], dict(refs[1], path='ci-pipe')])

    def test_multi_workflow_evidence_at_both_endpoints(self):
        first, first_seen = ci_pair(attempt=2)
        second = dict(first, workflow='.github/workflows/package.yml', run_id=42,
                      run_attempt=3, required_checks=['Package'])
        second_seen = {k: v for k, v in second.items() if k != 'required_checks'}
        second_seen.update(status='completed', conclusion='success', checks=[
            dict(name='Package', run_id=42, run_attempt=3, status='completed',
                 conclusion='success'),
        ])
        expected = {'workflows': [first, second]}
        observed = {'workflows': [second_seen, first_seen]}
        third = dict(first, workflow='.github/workflows/extra.yml', run_id=43)
        third_seen = dict(first_seen, workflow=third['workflow'], run_id=43,
                          checks=[dict(check, run_id=43) for check in first_seen['checks']])
        expanded_expected = {'workflows': [first, second, third]}
        expanded_observed = {'workflows': [third_seen, second_seen, first_seen]}
        for endpoint in ('pre-merge', 'main'):
            with self.subTest(endpoint=endpoint):
                self.root = Path(self.tmp.name) / endpoint
                self.root.mkdir()
                receipt, finish, review = self.advance_task_to_pr_review(endpoint=endpoint)
                finish('pr-review', receipt('pr-review', review=review))
                gate = self.ci_gate(endpoint, 'task')

                def bind(wanted, seen):
                    gate['evidence'] = ci_evidence(self.ref, wanted, seen)
                    return self.root / self.ref('gate.json', gate)['path']

                def validate(path, success=True):
                    self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(path),
                             success=success)

                validate(bind(first, first_seen))
                validate(bind(expected, observed))
                validate(bind(expanded_expected, expanded_observed))
                wrong_run = dict(second_seen['checks'][0], run_id=10)
                bad_jobs = (
                    [wrong_run], [dict(wrong_run, run_id=42, run_attempt=2)],
                    [dict(second_seen['checks'][0], conclusion='failure')], [],
                )
                for jobs in bad_jobs:
                    validate(bind(expected, {'workflows': [dict(second_seen, checks=jobs),
                                                           first_seen]}), success=False)
                for wanted, seen in (
                    (expected, first_seen),
                    (dict(expected, **first), observed),
                    (expected, {'workflows': [first_seen]}),
                    ({'workflows': [first]}, observed),
                    ({'workflows': [first]}, {'workflows': [first_seen]}),
                    (expanded_expected, observed),
                    (expected, expanded_observed),
                    (expected, {'workflows': [dict(second_seen, workflow='unlisted'), first_seen]}),
                    ({'workflows': [first, dict(second, workflow=first['workflow'])]}, observed),
                    ({'workflows': [first, dict(second, run_id=10)]}, observed),
                    ({'workflows': [first, dict(second, tested_merge_sha='4' * 40)]},
                     {'workflows': [dict(second_seen, tested_merge_sha='4' * 40), first_seen]}),
                ):
                    validate(bind(wanted, seen), success=False)

                validate(bind(expected, observed))
                if endpoint == 'main':
                    self.cli('begin', '--stage', 'merge', '--objective', 'Merge fixture')
                    merge = dict(delegated=True, production_trigger='none',
                                 protections_satisfied=True, required_ci_passed=True,
                                 base='main', base_sha=SHA_A, expected_head=HEAD_SHA,
                                 residual_risk_status='clear', main_commit=MAIN_SHA,
                                 record_url='https://example.test/pr/1#merge', remote_main_verified=True)
                    finish('merge', receipt('merge', merge_gate=gate, merge=merge))
                    evidence = []
                else:
                    evidence = [self.ref('ci-ready.json', gate, 'merge-ready')]
                self.cli('begin', '--stage', 'completion', '--objective', 'Complete fixture')
                finish('completion', receipt('completion', evidence, documentation_final_checked=True,
                                             author_changes_remaining=[]))
                self.cli('validate', '--checkpoint', 'completion')
                self.ref('ci-observation.json', {'workflows': [first_seen]})
                failure = self.cli('validate', '--checkpoint', 'completion', success=False)
                self.assertIn('Stale ci-observation', failure['error'])

    def test_ci_marker_route_and_legacy_replay(self):
        marker = 'ci_evidence_gate'
        for endpoint in ('local', 'pr', 'pre-merge', 'main'):
            state = s.initialize(self.root, endpoint, 'implementation', 'behavior', endpoint, ['AC1'])
            path = s.state_path(self.root, endpoint)
            self.assertEqual(s.load(self.root, endpoint), state)
            if endpoint in ('local', 'pr'):
                self.assertNotIn(marker, state)
                self.assertNotIn(marker, state['events'][0])
                state[marker] = state['events'][0][marker] = '2026-12-31'
                s.atomic_json(path, state)
                with self.assertRaises(s.GateError):
                    s.load(self.root, endpoint)
                continue
            self.assertEqual(state[marker], '2026-12-31')
            self.assertEqual(state['events'][0][marker], state[marker])
            for invalid in ('left missing', 'right missing', 'null', 'unknown'):
                with self.subTest(endpoint=endpoint, marker=invalid):
                    bad = copy.deepcopy(state)
                    if invalid == 'left missing':
                        bad.pop(marker)
                    elif invalid == 'right missing':
                        bad['events'][0].pop(marker)
                    else:
                        bad[marker] = bad['events'][0][marker] = None if invalid == 'null' else 'old'
                    s.atomic_json(path, bad)
                    with self.assertRaises(s.GateError):
                        s.load(self.root, endpoint)
            state.pop(marker)
            state['events'][0].pop(marker)
            s.atomic_json(path, state)
            self.assertEqual(s.load(self.root, endpoint), state)

    def test_ci_readiness_finish_and_completion_replay(self):
        receipt, finish, review = self.advance_task_to_pr_review(endpoint='pre-merge')
        finish('pr-review', receipt('pr-review', review=review))
        self.cli('begin', '--stage', 'merge', '--objective', 'Try to integrate', success=False)
        self.cli('begin', '--stage', 'completion', '--objective', 'Record readiness')
        gate = self.ci_gate('pre-merge', 'task')

        def completion(value):
            ready = self.ref('ci-ready.json', value, 'merge-ready')
            return receipt('completion', [ready], documentation_final_checked=True, author_changes_remaining=[])

        finish('completion', completion(gate), success=False)
        expected, observed = ci_pair(attempt=2)
        gate['evidence'] = ci_evidence(self.ref, expected, dict(observed, run_attempt=1))
        finish('completion', completion(gate), success=False)
        gate['evidence'] = ci_evidence(self.ref, expected, observed)
        finish('completion', completion(gate))
        self.cli('validate', '--checkpoint', 'completion')
        self.ref('ci-observation.json', dict(observed, conclusion='failure'))
        failure = self.cli('validate', '--checkpoint', 'completion', success=False)
        self.assertIn('Stale ci-observation', failure['error'])

    def test_legacy_checkpoint_validates_explicit_ci(self):
        receipt, finish, review = self.advance_task_to_pr_review()
        finish('pr-review', receipt('pr-review', review=review))
        state = s.load(self.root, 'task')
        state.pop('ci_evidence_gate')
        state['events'][0].pop('ci_evidence_gate')
        s.atomic_json(s.state_path(self.root, 'task'), state)
        gate = self.ci_gate('main', 'task')
        path = str(self.root / 'legacy-ci-gate.json')
        self.ref('legacy-ci-gate.json', gate)
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', path)
        expected, observed = ci_pair()
        gate['evidence'] = ci_evidence(self.ref, expected, observed)
        self.ref('legacy-ci-gate.json', gate)
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', path)
        gate['evidence'] = ci_evidence(self.ref, expected, dict(observed, base_sha=SHA_B))
        self.ref('legacy-ci-gate.json', gate)
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', path, success=False)

    def test_templates_include_expected_fields(self):
        assets = Path(s.__file__).parent.parent / 'assets'
        merge_gate = json.loads((assets / 'merge-gate.json').read_text())
        self.assertEqual(merge_gate.get('base_sha'), '')
        self.assertEqual(merge_gate.get('residual_risk_status'), 'unknown')
        self.assertEqual(merge_gate.get('residual_risk_summary'), '')

        reviewer_cfg = json.loads((assets / 'reviewer-configuration.json').read_text())
        self.assertEqual(reviewer_cfg.get('base_sha'), '')


if __name__ == '__main__':
    unittest.main()
