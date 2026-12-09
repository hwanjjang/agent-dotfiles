"""Regression tests for the pre-build design and plan review gate."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import sdlc_state as s

SKIP_CRITERIA = (
    'architecture_or_boundary_change',
    'public_interface_or_schema_change',
    'concurrency_state_or_security_invariant',
    'migration_or_irreversible_blast_radius',
    'multi_slice_or_parallel_plan',
)


def reviewer_fields(slot=1, provider='anthropic', author_provider='openai', account='design-reviewer'):
    return dict(
        author_provider=author_provider,
        provider=provider,
        author_account='builder',
        account=account,
        model='fixture-model',
        context_id='design-review-context',
        builder_context_id='build-context',
        independent=True,
        model_selection_source='fixture catalog',
        model_selection_time='2026-12-09',
        latest_ga_model_verified=True,
        requested_effort='high',
        effort='high',
        effort_verified=True,
        requested_mode=None,
        mode=None,
        mode_verified=False,
        read_only_required=False,
        read_only_verified=True,
        read_only_evidence='Isolated read-only fixture context',
        reviewer_slot=slot,
        unavailable_reviewers=[
            dict(
                slot=i,
                provider='anthropic',
                account=f'reviewer-{i}',
                reason='Rate limit observed',
                evidence=f'observation-{i}',
            )
            for i in range(1, slot)
        ],
    )


def design_finding(fid='DR-1', classification='required', resolved=True):
    return dict(
        id=fid,
        classification=classification,
        severity='HIGH' if classification == 'required' else 'LOW',
        category='Architecture',
        location='plans/task.md:12',
        finding='Interface boundary leaves failure path unspecified',
        evidence='Reviewed plan step 2 omits error recovery contract',
        impact='Implementer would have to guess rollback behavior',
        verification='Add failure state transition and error test scenario',
        requirement='AC1',
        confidence='High',
        disposition='Applied' if resolved else 'Must Fix',
        author_action='applied' if resolved else 'rebutted',
        author_response='Updated plan and scenarios' if resolved else 'Need resolution',
        resolved=resolved,
        reviewer_resolution='Confirmed plan and scenarios address failure path' if resolved else '',
    )


def clean_skip_criteria(**overrides):
    data = {k: False for k in SKIP_CRITERIA}
    data.update(overrides)
    return data


class DesignReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def ref(self, name, value, kind=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        return dict(kind=kind or name, path=name, sha256=s.digest(path))

    def receipt(self, stage, extra_outputs=(), **fields):
        state = s.load(self.root, 'task')
        number = state['stages'][stage]['iterations_started']
        refs = [self.ref(f'{stage}-{number}.md', f'Stage {stage} #{number}'.encode(), stage), *extra_outputs]
        return dict(
            iteration=number,
            decision='PROCEED',
            reason=f'Fixture {stage} evidence checked',
            authority_source='fixture test authority',
            candidate='candidate',
            next_action='Next fixture stage',
            inputs=s.required_inputs(state, stage),
            outputs=refs,
            assessment=dict(assessor='fixture-coordinator', summary=f'Assessed {stage}', criteria=state['criteria']),
            **fields,
        )

    def scenarios_ref(self, name='scenarios.json'):
        return self.ref(
            name,
            dict(
                scenarios=[
                    dict(
                        id='S1',
                        user='Maintainer',
                        goal='Exercise design flow',
                        prerequisites='Fixture initialized',
                        steps=['Run flow'],
                        expected='Outcome holds',
                        failure='Failure reported',
                        criteria=['AC1'],
                    )
                ]
            ),
            'user-scenarios',
        )

    def design_outputs(self, suffix=''):
        return [
            self.ref(f'design{suffix}.json', dict(nodes=['spec', 'plan']), 'design-source'),
            self.ref(f'design{suffix}.html', b'<html><body>Fixture diagram</body></html>', 'design-html'),
            self.ref(f'design-validation{suffix}.json', dict(valid=True), 'design-validation'),
        ]

    def advance_through_design(self, endpoint='pre-merge', change_kind='behavior', skip_design=False):
        s.initialize(self.root, 'task', 'implementation', change_kind, endpoint, ['AC1'])
        for stage in ('triage', 'intent', 'investigation', 'spec'):
            s.begin(self.root, 'task', stage, f'Execute {stage}')
            s.finish(self.root, 'task', stage, self.receipt(stage))
        if skip_design:
            s.skip(self.root, 'task', 'design', 'Single-file change without architecture impact')
        else:
            s.begin(self.root, 'task', 'design', 'Produce structural design')
            s.finish(self.root, 'task', 'design', self.receipt('design', self.design_outputs()))
        return s.load(self.root, 'task')

    def start_plan_with_outputs(self, include_design_review=True, suffix=''):
        state = s.load(self.root, 'task')
        s.begin(self.root, 'task', 'plan', 'Produce plan and review')
        state = s.load(self.root, 'task')
        plan_ref = self.ref(f'plan{suffix}.md', b'# Plan\n1. Build carefully\n', 'plan')
        scenarios_ref = self.scenarios_ref(f'scenarios{suffix}.json')
        outputs = [plan_ref, scenarios_ref]
        if include_design_review:
            outputs.append(self.ref(f'design-review{suffix}.md', b'# Design Review PASS\n', 'design-review'))
        reviewed_inputs = []
        for upstream in ('spec', 'design'):
            if state['stages'][upstream]['applicable']:
                reviewed_inputs.extend(state['stages'][upstream]['history'][-1]['receipt']['outputs'])
        reviewed_inputs.extend([plan_ref, scenarios_ref])
        rec = dict(
            iteration=state['stages']['plan']['iterations_started'],
            decision='PROCEED',
            reason='Plan and design review passed',
            authority_source='fixture test authority',
            candidate='candidate',
            next_action='Proceed to test-design',
            inputs=s.required_inputs(state, 'plan'),
            outputs=outputs,
            assessment=dict(assessor='fixture-coordinator', summary='Assessed plan', criteria=['AC1']),
        )
        return state, rec, reviewed_inputs

    def reviewed_record(self, reviewed_inputs, **overrides):
        record = dict(
            status='reviewed',
            **reviewer_fields(),
            fresh_context_verified=True,
            candidate='candidate',
            record_id='dr-fixture-1',
            record_url='https://example.test/design-review/1',
            reviewed_inputs=copy.deepcopy(reviewed_inputs),
            verdict='PASS',
            findings=[],
            author_changes_remaining=[],
        )
        record.update(overrides)
        return record

    def arena_record(self, state, **overrides):
        reviewed_inputs = []
        for upstream in ('spec', 'design'):
            if state['stages'][upstream]['applicable']:
                reviewed_inputs.extend(state['stages'][upstream]['history'][-1]['receipt']['outputs'])
        record = dict(
            status='arena-judge',
            **reviewer_fields(),
            fresh_context_verified=True,
            candidate='candidate',
            record_id='arena-judge-1',
            record_url=None,
            reviewed_inputs=reviewed_inputs,
            verdict='PASS',
            findings=[],
            author_changes_remaining=[],
            arena_candidates=['openai/cand-a', 'anthropic/cand-b'],
            arena_synthesis_verified=True,
            plan_within_arena_scope=True,
        )
        record.update(overrides)
        return record

    def test_init_and_compatibility(self):
        for ep in ('pr', 'pre-merge', 'main'):
            with self.subTest(endpoint=ep):
                state = s.initialize(self.root, f'task-{ep}', 'implementation', 'behavior', ep, ['AC1'])
                self.assertEqual(state.get('design_review_gate'), '2026-12-09')
        for task_id, mode, ep in (('loc', 'implementation', 'local'), ('planonly', 'plan-only', 'local'), ('rev', 'review-only', 'local')):
            with self.subTest(mode=mode, endpoint=ep):
                state = s.initialize(self.root, task_id, mode, 'behavior', ep, ['AC1'])
                self.assertNotIn('design_review_gate', state)

        # load rejects invalid values and missing review_workflow coupling
        state = s.initialize(self.root, 'bad', 'implementation', 'pre-merge' if False else 'behavior', 'pre-merge', ['AC1'])
        for bad in ('2026-01-01', True, 123):
            mutated = copy.deepcopy(state)
            mutated['design_review_gate'] = bad
            s.atomic_json(s.state_path(self.root, 'bad'), mutated)
            with self.subTest(bad=bad), self.assertRaises(s.GateError):
                s.load(self.root, 'bad')
        mutated = copy.deepcopy(state)
        mutated.pop('review_workflow')
        s.atomic_json(s.state_path(self.root, 'bad'), mutated)
        with self.assertRaises(s.GateError):
            s.load(self.root, 'bad')

        # Legacy task created before 2026-12-09 (no design_review_gate) remains valid without design_review
        self.advance_through_design(endpoint='pre-merge', skip_design=True)
        legacy = s.load(self.root, 'task')
        legacy.pop('design_review_gate', None)
        s.atomic_json(s.state_path(self.root, 'task'), legacy)
        state, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        s.finish(self.root, 'task', 'plan', rec)
        s.begin(self.root, 'task', 'test-design', 'Run test-design')
        s.finish(self.root, 'task', 'test-design', self.receipt('test-design', [self.ref('tp.md', b'# TP', 'test-plan')]))
        for st in ('build', 'self-verification'):
            s.begin(self.root, 'task', st, f'Run {st}')
            extra = []
            if st == 'build':
                extra = [self.ref('c.diff', b'+x', 'change-record'), self.ref('src.py', b'x=1\n', 'candidate-source')]
            if st == 'self-verification':
                log = self.ref('smoke.log', b'ok', 'execution-log')
                tr = dict(
                    candidate='candidate',
                    scenarios=[dict(id='S1', requirement='AC1', required=True, environment='local',
                                    prerequisites='p', actions='a', expected='e', failure='f', cleanup='c')],
                    runs=[
                        dict(id='r1', phase='red', candidate='candidate', command='p red', environment='l',
                             observed='fail', evidence='smoke.log', status='passed', exit_code=1, intended_failure=True),
                        dict(id='r2', phase='green', candidate='candidate', command='p green', environment='l',
                             observed='pass', evidence='smoke.log', status='passed', exit_code=0),
                        dict(id='r3', phase='post-refactor', candidate='candidate', command='p ref', environment='l',
                             observed='pass', evidence='smoke.log', status='passed', exit_code=0),
                        dict(id='r4', phase='smoke', candidate='candidate', command='p smk', environment='l',
                             observed='pass', evidence=log['path'], status='passed', exit_code=0,
                             scenario_id='S1', execution_kind='real'),
                    ],
                )
                # Ensure distinct focused vs smoke log
                flog = self.ref('focus.log', b'focus ok', 'execution-log')
                for r in tr['runs'][:3]:
                    r['evidence'] = flog['path']
                extra = [flog, log, self.ref('results.json', tr, 'test-results'),
                         self.ref('docs.json', dict(checked=True, summary='ok', new_feature=False, ux_ui_changed=False, updates=[], manual=None), 'documentation')]
            s.finish(self.root, 'task', st, self.receipt(st, extra))
        # Legacy state passes completion of pre-commit and pre-merge readiness without design_review
        state = s.load(self.root, 'task')
        state['stages']['pr-review']['history'] = [dict(receipt=dict(candidate='candidate', review=dict(
            author_provider='openai', provider='anthropic', author_account='builder', account='reviewer',
            head='h', base='b', candidate='candidate', record_url='https://example.test/pr', record_id='1',
            verdict='PASS', findings=[], author_changes_remaining=[])))]
        authority = json.loads((Path(s.__file__).parent.parent / 'assets/pre-merge-authority.json').read_text())
        authority.update(task_id='task', repository='fixture/repo', source='Test',
                         accounts=[dict(id='builder', provider='openai'), dict(id='reviewer', provider='anthropic')])
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-ready.json').read_text())
        for k in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable', 'required_ci_passed',
                  'protections_satisfied', 'human_requests_resolved', 'remote_state_verified'):
            gate[k] = True
        gate.update(head='h', base='b', candidate='candidate', repository='fixture/repo',
                    pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-09',
                    remote_record='obs', production_trigger='none',
                    authority=self.ref('auth.json', authority, 'pre-merge-authority'),
                    evidence=[self.ref('obs.txt', b'obs', 'observation')])
        s.validate_premerge_readiness(self.root, state, gate)

    def test_missing_or_unknown_gate_rejects_plan_and_blocks_downstream(self):
        self.advance_through_design(skip_design=False)
        state, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', rec)
        for bad_dr in ({'status': 'unknown'}, 'skipped', []):
            bad_rec = copy.deepcopy(rec)
            bad_rec['design_review'] = bad_dr
            with self.subTest(bad_dr=bad_dr), self.assertRaises(s.GateError):
                s.finish(self.root, 'task', 'plan', bad_rec)
        # Downstream test-design and build cannot begin while plan has not passed the gate
        for downstream in ('test-design', 'build'):
            with self.subTest(downstream=downstream), self.assertRaises(s.GateError):
                s.begin(self.root, 'task', downstream, 'Attempt premature entry')

    def test_reviewed_gate_accepts_valid_and_rejects_violations(self):
        self.advance_through_design(skip_design=False)
        state, base_rec, reviewed_inputs = self.start_plan_with_outputs(include_design_review=True)
        valid_rec = copy.deepcopy(base_rec)
        valid_rec['design_review'] = self.reviewed_record(reviewed_inputs)

        # Reject missing design-review output, duplicate design-review output
        no_dr = copy.deepcopy(valid_rec)
        no_dr['outputs'] = [r for r in no_dr['outputs'] if r['kind'] != 'design-review']
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', no_dr)
        dup_dr = copy.deepcopy(valid_rec)
        dup_dr['outputs'].append(self.ref('design-review-extra.md', b'# Extra\n', 'design-review'))
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', dup_dr)

        # Reject reviewer config, context, model/effort, record, verdict, findings violations
        invalid_dr_cases = [
            dict(provider='openai', reviewer_slot=1, unavailable_reviewers=[]),
            dict(provider='codex-personal', reviewer_slot=2,
                 unavailable_reviewers=[reviewer_fields(2)['unavailable_reviewers'][0]]),
            dict(context_id='build-context'),
            dict(latest_ga_model_verified=False),
            dict(effort_verified=False),
            dict(requested_effort='medium', effort='medium'),
            dict(fresh_context_verified=False),
            dict(candidate='stale-candidate'),
            dict(verdict='CHANGES_REQUIRED'),
            dict(record_id=''),
            dict(record_url=''),
            dict(author_changes_remaining=['DR-1']),
            dict(findings=[design_finding(resolved=False)]),
            dict(findings=[dict(design_finding(fid='DR-HIGH', classification='recommended', resolved=False), severity='HIGH')]),
            dict(reviewed_inputs=reviewed_inputs[:-1]),
        ]
        for idx, patch_fields in enumerate(invalid_dr_cases):
            bad_rec = copy.deepcopy(valid_rec)
            bad_rec['design_review'] = dict(self.reviewed_record(reviewed_inputs), **patch_fields)
            with self.subTest(case=idx, keys=list(patch_fields)), self.assertRaises(s.GateError):
                s.finish(self.root, 'task', 'plan', bad_rec)

        # Valid slot-3 fallback and optional record_url=None and shared_optional_review
        slot3_rec = copy.deepcopy(valid_rec)
        slot3_rec['design_review'] = self.reviewed_record(
            reviewed_inputs,
            **reviewer_fields(slot=3, provider='openai', author_provider='openai'),
            record_url=None,
            findings=[design_finding(fid='DR-1', classification='required', resolved=True)],
        )
        s.finish(self.root, 'task', 'plan', slot3_rec)
        # Mutating reviewed plan file on disk after completion must block build entry
        (self.root / 'plan.md').write_text('# Mutated after review\n')
        with self.assertRaises(s.GateError):
            s.begin(self.root, 'task', 'test-design', 'Start test design on stale plan')

    def test_reviewed_works_with_intent_effort_authority_and_skipped_design(self):
        s.initialize(self.root, 'task', 'implementation', 'behavior', 'pre-merge', ['AC1'])
        for stage in ('triage', 'intent', 'investigation', 'spec'):
            s.begin(self.root, 'task', stage, f'Execute {stage}')
            extra = []
            if stage == 'intent':
                user_src = self.ref('instruction.md', b'AK selects medium effort', 'user-instruction')
                auth_ref = self.ref('effort-auth.json', dict(
                    task_id='task', authorized_by='AK', explicit=True, effort='medium', source=user_src
                ), 'reviewer-effort-authority')
                extra = [auth_ref]
            s.finish(self.root, 'task', stage, self.receipt(stage, extra))
        s.skip(self.root, 'task', 'design', 'No structural diagram needed, plan still needs review')
        state, rec, reviewed_inputs = self.start_plan_with_outputs(include_design_review=True)
        # Missing intent effort authority check: high must fail when medium was explicitly authorized
        auth_ref = s.load(self.root, 'task')['stages']['intent']['history'][-1]['receipt']['outputs'][1]
        rec_high = copy.deepcopy(rec)
        rec_high['design_review'] = self.reviewed_record(reviewed_inputs, reviewer_effort_authority=auth_ref)
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', rec_high)
        # Matching medium passes even with skipped design (covering spec + plan + user-scenarios)
        rec_med = copy.deepcopy(rec)
        rec_med['design_review'] = self.reviewed_record(
            reviewed_inputs,
            requested_effort='medium',
            effort='medium',
            reviewer_effort_authority=auth_ref,
        )
        s.finish(self.root, 'task', 'plan', rec_med)
        s.begin(self.root, 'task', 'test-design', 'Proceed after reviewed plan')

    def test_cross_attempt_finding_handoff_and_anti_evasion(self):
        self.advance_through_design(skip_design=False)
        state, rec1, reviewed_inputs = self.start_plan_with_outputs(include_design_review=True, suffix='-1')
        rec1.update(
            decision='BLOCKED',
            reason='Design review requested changes',
            design_review=self.reviewed_record(
                reviewed_inputs,
                verdict='CHANGES_REQUIRED',
                findings=[design_finding(fid='DR-1', classification='required', resolved=False)],
            ),
        )
        s.finish(self.root, 'task', 'plan', rec1)

        # Attempt 2 cannot drop DR-1 or silently downgrade DR-1 without resolution
        _, rec2, reviewed_inputs2 = self.start_plan_with_outputs(include_design_review=True, suffix='-2')
        dropped = copy.deepcopy(rec2)
        dropped['design_review'] = self.reviewed_record(reviewed_inputs2, findings=[])
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', dropped)

        downgraded = copy.deepcopy(rec2)
        f_down = design_finding(fid='DR-1', classification='recommended', resolved=False)
        f_down['severity'] = 'LOW'
        f_down['reviewer_resolution'] = ''
        downgraded['design_review'] = self.reviewed_record(reviewed_inputs2, findings=[f_down])
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', downgraded)

        # Finish Attempt 2 as BLOCKED carrying DR-1 so plan is not running before upstream design re-entry
        blocked2 = copy.deepcopy(rec2)
        blocked2.update(
            decision='BLOCKED',
            reason='Needs design update for DR-1',
            design_review=self.reviewed_record(
                reviewed_inputs2,
                verdict='CHANGES_REQUIRED',
                findings=[design_finding(fid='DR-1', classification='required', resolved=False)],
            ),
        )
        s.finish(self.root, 'task', 'plan', blocked2)

        # Design re-entry invalidates plan and requires refreshed reviewed_inputs hashes
        s.begin(self.root, 'task', 'design', 'Revise design per DR-1')
        new_design_outputs = self.design_outputs('-v2')
        s.finish(self.root, 'task', 'design', self.receipt('design', new_design_outputs))
        self.assertEqual(s.load(self.root, 'task')['stages']['plan']['status'], 'stale')

        _, rec3, new_inputs = self.start_plan_with_outputs(include_design_review=True, suffix='-3')
        stale_inputs_rec = copy.deepcopy(rec3)
        stale_inputs_rec['design_review'] = self.reviewed_record(
            reviewed_inputs, findings=[design_finding(fid='DR-1', classification='required', resolved=True)]
        )
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', stale_inputs_rec)

        rec3['design_review'] = self.reviewed_record(
            new_inputs, findings=[design_finding(fid='DR-1', classification='required', resolved=True)]
        )
        s.finish(self.root, 'task', 'plan', rec3)

        # Also test anti-evasion to skipped when design was skipped from start
        self.tmp2 = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp2.cleanup)
        root2 = Path(self.tmp2.name)
        s.initialize(root2, 't2', 'implementation', 'behavior', 'pre-merge', ['AC1'])
        for st in ('triage', 'intent', 'investigation', 'spec'):
            st_obj = s.load(root2, 't2')
            s.begin(root2, 't2', st, f'Run {st}')
            p = root2 / f'{st}.md'
            p.write_text('x')
            s.finish(root2, 't2', st, dict(
                iteration=1, decision='PROCEED', reason='ok', authority_source='t', candidate='c', next_action='n',
                inputs=s.required_inputs(st_obj, st), outputs=[dict(kind=st, path=f'{st}.md', sha256=s.digest(p))],
                assessment=dict(assessor='a', summary='s', criteria=['AC1']),
            ))
        s.skip(root2, 't2', 'design', 'Initial skip')
        st_obj = s.load(root2, 't2')
        s.begin(root2, 't2', 'plan', 'Attempt 1 blocked with finding')
        p_plan = root2 / 'plan.md'
        p_plan.write_text('plan')
        p_sc = root2 / 'sc.json'
        p_sc.write_text(json.dumps(dict(scenarios=[dict(id='S1', user='u', goal='g', prerequisites='p',
                                                        steps=['s'], expected='e', failure='f', criteria=['AC1'])])))
        r_plan = dict(kind='plan', path='plan.md', sha256=s.digest(p_plan))
        r_sc = dict(kind='user-scenarios', path='sc.json', sha256=s.digest(p_sc))
        spec_ref = st_obj['stages']['spec']['history'][-1]['receipt']['outputs']
        s.finish(root2, 't2', 'plan', dict(
            iteration=1, decision='BLOCKED', reason='Changes required', authority_source='t', candidate='c', next_action='fix',
            design_review=dict(
                status='reviewed', **reviewer_fields(), fresh_context_verified=True, candidate='c',
                record_id='dr-1', reviewed_inputs=[*spec_ref, r_plan, r_sc], verdict='CHANGES_REQUIRED',
                findings=[design_finding(fid='DR-1', resolved=False)], author_changes_remaining=[],
            ),
        ))
        s.begin(root2, 't2', 'plan', 'Try to evade finding via skip')
        with self.assertRaises(s.GateError):
            s.finish(root2, 't2', 'plan', dict(
                iteration=2, decision='PROCEED', reason='ok', authority_source='t', candidate='c', next_action='build',
                inputs=s.required_inputs(s.load(root2, 't2'), 'plan'), outputs=[r_plan, r_sc],
                assessment=dict(assessor='a', summary='s', criteria=['AC1']),
                design_review=dict(status='skipped', skip_reason='Trying to skip after finding',
                                   skip_criteria_checked=clean_skip_criteria()),
            ))

    def test_arena_judge_gate_rules(self):
        # Arena judge accepted when design applicable and all constraints pass
        state = self.advance_through_design(skip_design=False)
        state, rec, _ = self.start_plan_with_outputs(include_design_review=True)
        valid_arena = copy.deepcopy(rec)
        valid_arena['design_review'] = self.arena_record(state)
        for bad_patch in (
            dict(provider='openai', reviewer_slot=1, unavailable_reviewers=[]),
            dict(arena_candidates=['openai/only-one']),
            dict(arena_candidates=['openai/dup', 'openai/dup']),
            dict(arena_candidates=['openai/a', '   ']),
            dict(arena_synthesis_verified=False),
            dict(plan_within_arena_scope=False),
        ):
            bad = copy.deepcopy(valid_arena)
            bad['design_review'] = self.arena_record(state, **bad_patch)
            with self.subTest(bad_patch=bad_patch), self.assertRaises(s.GateError):
                s.finish(self.root, 'task', 'plan', bad)

        # Mutate design output on disk -> reviewed_inputs check fails
        (self.root / 'design.html').write_text('<html>changed</html>')
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', valid_arena)

        # Restore design.html to match digest -> passes
        (self.root / 'design.html').write_bytes(b'<html><body>Fixture diagram</body></html>')
        s.finish(self.root, 'task', 'plan', valid_arena)

        # Arena judge cannot be claimed when design stage was skipped
        tmp2 = tempfile.TemporaryDirectory()
        self.addCleanup(tmp2.cleanup)
        orig_root = self.root
        self.root = Path(tmp2.name)
        state2 = self.advance_through_design(skip_design=True)
        _, rec2, _ = self.start_plan_with_outputs(include_design_review=True)
        rec2['design_review'] = self.arena_record(state2)
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', rec2)
        self.root = orig_root

    def test_skipped_gate_rules(self):
        # Cannot skip design review when design stage applies
        self.advance_through_design(skip_design=False)
        _, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        rec['design_review'] = dict(
            status='skipped',
            skip_reason='No structural work',
            skip_criteria_checked=clean_skip_criteria(),
        )
        with self.assertRaises(s.GateError):
            s.finish(self.root, 'task', 'plan', rec)

        # When design IS skipped, test strict criteria validation
        tmp2 = tempfile.TemporaryDirectory()
        self.addCleanup(tmp2.cleanup)
        self.root = Path(tmp2.name)
        self.advance_through_design(skip_design=True)
        _, rec2, _ = self.start_plan_with_outputs(include_design_review=False)
        for bad_dr in (
            dict(status='skipped', skip_reason='', skip_criteria_checked=clean_skip_criteria()),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(architecture_or_boundary_change=True)),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(multi_slice_or_parallel_plan=0)),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(extra_flag=False)),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked={k: False for k in SKIP_CRITERIA[:-1]}),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(), verdict='PASS'),
            dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(), findings=[design_finding()]),
        ):
            bad = copy.deepcopy(rec2)
            bad['design_review'] = bad_dr
            with self.subTest(bad_dr=bad_dr), self.assertRaises(s.GateError):
                s.finish(self.root, 'task', 'plan', bad)

        good = copy.deepcopy(rec2)
        good['design_review'] = dict(
            status='skipped',
            skip_reason='Single-file copy fix touching none of the 5 triggers',
            skip_criteria_checked=clean_skip_criteria(),
        )
        s.finish(self.root, 'task', 'plan', good)

    def cli(self, command, *args, success=True):
        result = subprocess.run(
            [sys.executable, str(Path(s.__file__)), command, '--root', str(self.root), '--task', 'task', *args],
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout + result.stderr)
        return json.loads(result.stdout if success else result.stderr)

    def test_premerge_account_check_and_full_cli_end_to_end(self):
        self.cli('init', '--mode', 'implementation', '--change-kind', 'behavior',
                 '--endpoint', 'pre-merge', '--criteria', 'AC1')

        def make_receipt(stage, extra_outputs=(), include_default=True, **fields):
            state = s.load(self.root, 'task')
            n = state['stages'][stage]['iterations_started']
            refs = list(extra_outputs)
            if include_default:
                refs.insert(0, self.ref(f'{stage}-{n}.md', f'Evidence {stage} #{n}'.encode(), stage))
            rec = dict(
                iteration=n,
                decision='PROCEED',
                reason=f'Assessed {stage}',
                authority_source='fixture authority',
                candidate='candidate',
                next_action='Next stage',
                inputs=s.required_inputs(state, stage),
                outputs=refs,
                assessment=dict(assessor='coordinator', summary=f'Checked {stage}', criteria=['AC1']),
            )
            rec.update(fields)
            return rec

        def finish_cli(stage, val, success=True):
            self.ref('tmp-receipt.json', val)
            return self.cli('finish', '--stage', stage, '--receipt', str(self.root / 'tmp-receipt.json'), success=success)

        for st in ('triage', 'intent', 'investigation', 'spec'):
            self.cli('begin', '--stage', st, '--objective', f'Run {st}')
            finish_cli(st, make_receipt(st))
        self.cli('begin', '--stage', 'design', '--objective', 'Create architecture design')
        finish_cli('design', make_receipt('design', self.design_outputs()))

        # Plan attempt 1: BLOCKED with DR-1
        self.cli('begin', '--stage', 'plan', '--objective', 'Plan and run independent design review')
        plan1_ref = self.ref('plans-task-1.md', b'# Plan v1\n', 'plan')
        sc1_ref = self.scenarios_ref('sc-1.json')
        spec_outputs = s.load(self.root, 'task')['stages']['spec']['history'][-1]['receipt']['outputs']
        design_outputs = s.load(self.root, 'task')['stages']['design']['history'][-1]['receipt']['outputs']
        blocked_dr = self.reviewed_record(
            [*spec_outputs, *design_outputs, plan1_ref, sc1_ref],
            verdict='CHANGES_REQUIRED',
            findings=[design_finding(fid='DR-1', classification='required', resolved=False)],
        )
        blocked_plan = make_receipt('plan', [plan1_ref, sc1_ref, self.ref('dr-1.md', b'# DR1 CHANGES_REQUIRED\n', 'design-review')],
                                    include_default=False, decision='BLOCKED', reason='DR-1 must be resolved before build',
                                    design_review=blocked_dr)
        finish_cli('plan', blocked_plan)
        self.cli('begin', '--stage', 'test-design', '--objective', 'Must reject blocked plan', success=False)

        # Plan attempt 2: PROCEED with DR-1 resolved
        self.cli('begin', '--stage', 'plan', '--objective', 'Revise plan and confirm DR-1 resolution')
        plan2_ref = self.ref('plans-task-2.md', b'# Plan v2\n', 'plan')
        sc2_ref = self.scenarios_ref('sc-2.json')
        dr2_file = self.ref('dr-2.md', b'# DR2 PASS\n', 'design-review')
        passed_dr = self.reviewed_record(
            [*spec_outputs, *design_outputs, plan2_ref, sc2_ref],
            record_id='dr-2',
            findings=[design_finding(fid='DR-1', classification='required', resolved=True)],
        )
        finish_cli('plan', make_receipt('plan', [plan2_ref, sc2_ref, dr2_file], include_default=False, design_review=passed_dr))

        # Test-design, build, self-verification, pre-commit
        self.cli('begin', '--stage', 'test-design', '--objective', 'Design behavior tests')
        finish_cli('test-design', make_receipt('test-design', [self.ref('test-plan.md', b'# Test Plan\n', 'test-plan')], include_default=False))
        self.cli('begin', '--stage', 'build', '--objective', 'Implement slice')
        finish_cli('build', make_receipt('build', [self.ref('diff.patch', b'+code', 'change-record'),
                                                   self.ref('mod.py', b'x=1\n', 'candidate-source')]))
        self.cli('begin', '--stage', 'self-verification', '--objective', 'Verify candidate')
        flog = self.ref('focus.log', b'focus ok', 'execution-log')
        slog = self.ref('smoke.log', b'smoke ok', 'execution-log')
        tr = dict(
            candidate='candidate',
            scenarios=[dict(id='S1', requirement='AC1', required=True, environment='local',
                            prerequisites='p', actions='a', expected='e', failure='f', cleanup='c')],
            runs=[
                dict(id='r1', phase='red', candidate='candidate', command='p red', environment='l',
                     observed='fail', evidence=flog['path'], status='passed', exit_code=1, intended_failure=True),
                dict(id='r2', phase='green', candidate='candidate', command='p green', environment='l',
                     observed='pass', evidence=flog['path'], status='passed', exit_code=0),
                dict(id='r3', phase='post-refactor', candidate='candidate', command='p ref', environment='l',
                     observed='pass', evidence=flog['path'], status='passed', exit_code=0),
                dict(id='r4', phase='smoke', candidate='candidate', command='p smk', environment='l',
                     observed='pass', evidence=slog['path'], status='passed', exit_code=0,
                     scenario_id='S1', execution_kind='real'),
            ],
        )
        finish_cli('self-verification', make_receipt('self-verification', [
            flog, slog,
            self.ref('test-results.json', tr, 'test-results'),
            self.ref('documentation.json', dict(checked=True, summary='Checked docs',
                                                new_feature=False, ux_ui_changed=False, updates=[], manual=None), 'documentation'),
        ]))
        self.cli('validate', '--checkpoint', 'pre-commit')

        # PR review & correction
        self.cli('begin', '--stage', 'pr-review', '--objective', 'Independent PR review')
        pr_rev = dict(
            author_provider='openai', provider='anthropic', author_account='builder', account='pr-reviewer',
            model='fixture-model', context_id='pr-rev-ctx', builder_context_id='build-context', independent=True,
            model_selection_source='catalog', model_selection_time='2026-12-09', latest_ga_model_verified=True,
            requested_effort='high', effort='high', effort_verified=True, requested_mode=None, mode=None, mode_verified=False,
            read_only_required=False, read_only_verified=True, read_only_evidence='isolated',
            reviewer_slot=1, unavailable_reviewers=[],
            head='head', base='base', candidate='candidate', record_url='https://example.test/pr/1', record_id='pr-1',
            verdict='PASS', findings=[], author_changes_remaining=[],
        )
        finish_cli('pr-review', make_receipt('pr-review', review=pr_rev))

        # Pre-merge readiness must verify BOTH pr-reviewer AND design-reviewer accounts!
        authority = json.loads((Path(s.__file__).parent.parent / 'assets/pre-merge-authority.json').read_text())
        authority.update(
            task_id='task', repository='fixture/repo', source='Test fixture authority',
            accounts=[dict(id='builder', provider='openai'), dict(id='pr-reviewer', provider='anthropic')],
        )
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-ready.json').read_text())
        for k in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable', 'required_ci_passed',
                  'protections_satisfied', 'human_requests_resolved', 'remote_state_verified'):
            gate[k] = True
        gate.update(
            head='head', base='base', candidate='candidate', repository='fixture/repo',
            pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-09',
            remote_record='obs', production_trigger='none',
            authority=self.ref('authority.json', authority, 'pre-merge-authority'),
            evidence=[self.ref('obs.txt', b'obs', 'observation')],
        )
        self.ref('ready.json', gate, 'merge-ready')
        # Missing design-reviewer in authority accounts must FAIL!
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'ready.json'), success=False)

        # Adding design-reviewer to authority accounts PASSES pre-merge & completion!
        authority['accounts'].append(dict(id='design-reviewer', provider='anthropic'))
        gate['authority'] = self.ref('authority.json', authority, 'pre-merge-authority')
        gate_ref = self.ref('ready.json', gate, 'merge-ready')
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'ready.json'))

        self.cli('begin', '--stage', 'completion', '--objective', 'Complete pre-merge readiness')
        finish_cli('completion', make_receipt('completion', [gate_ref],
                                            documentation_final_checked=True, author_changes_remaining=[]))
        self.cli('validate', '--checkpoint', 'completion')


if __name__ == '__main__':
    unittest.main()
