"""TDD regression tests for SDLC merge Go/No-Go stop rules (2026-12-12)."""
import copy
import json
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
            [sys.executable, str(Path(s.__file__)), command,
             '--root', str(self.root), '--task', task, *args],
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout + result.stderr)
        return json.loads(result.stdout if success else result.stderr)

    def build_merge_gate(self, **overrides):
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
        gate = self.build_merge_gate()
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
