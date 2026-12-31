"""Regression tests for the pre-build design and plan review gate."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import sdlc_state as s
from test_merge_stop_rules import HEAD_SHA, SHA_A, add_passing_ci
from test_paired_review import legacy_state

OMIT = object()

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

    def receipt(self, stage, extra_outputs=(), include_default=True, **fields):
        state = s.load(self.root, 'task')
        number = state['stages'][stage]['iterations_started']
        refs = list(extra_outputs)
        if include_default:
            refs.insert(0, self.ref(f'{stage}-{number}.md', f'Stage {stage} #{number}'.encode(), stage))
        rec = dict(
            iteration=number,
            decision='PROCEED',
            reason=f'Fixture {stage} evidence checked',
            authority_source='fixture test authority',
            candidate='candidate',
            next_action='Next fixture stage',
            inputs=s.required_inputs(state, stage),
            outputs=refs,
            assessment=dict(assessor='fixture-coordinator', summary=f'Assessed {stage}', criteria=state['criteria']),
        )
        rec.update(fields)
        return rec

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

    def design_outputs(self, suffix='', include_arena_judge=False, judge_overrides=None, routed=False):
        outputs = [
            self.ref(f'design{suffix}.json', dict(nodes=['spec', 'plan']), 'design-source'),
            self.ref(f'design{suffix}.html', b'<html><body>Fixture diagram</body></html>', 'design-html'),
            self.ref(f'design-validation{suffix}.json', dict(valid=True), 'design-validation'),
        ]
        if include_arena_judge:
            state = s.load(self.root, 'task')
            spec_outputs = (state['stages']['spec']['history'][-1]['receipt']['outputs']
                            if state['stages']['spec']['applicable'] else [])
            judge_doc = dict(
                record_id='arena-judge-1',
                author_provider='openai',
                provider='anthropic',
                model='fixture-model',
                context_id='design-review-context',
                verdict='PASS',
                judge_skipped=False,
                arena_candidates=['openai/cand-a', 'anthropic/cand-b'],
                arena_synthesis_verified=True,
                reviewed_inputs=[*spec_outputs, *outputs],
            )
            if judge_overrides:
                for key, val in judge_overrides.items():
                    if val is OMIT:
                        judge_doc.pop(key, None)
                    else:
                        judge_doc[key] = val
            outputs.append(self.ref(f'arena-judge{suffix}.json', judge_doc, 'arena-judge'))
        return outputs

    def advance_through_design(self, endpoint='pre-merge', change_kind='behavior', skip_design=False,
                               include_arena_judge=False, judge_overrides=None, routed=False):
        state = s.initialize(self.root, 'task', 'implementation', change_kind, endpoint, ['AC1'])
        if not routed:
            # Exercise the original design receipts including historical slot 3.
            state['reviewer_policy'] = state['events'][0]['reviewer_policy'] = s.LEGACY_PAIR
            state.pop('role_contract', None)  # Historical paired-v1 tasks predate the role contract.
            s.atomic_json(s.state_path(self.root, 'task'), state)
        for stage in ('triage', 'intent', 'investigation', 'spec'):
            s.begin(self.root, 'task', stage, f'Execute {stage}')
            s.finish(self.root, 'task', stage, self.receipt(stage))
        if skip_design:
            s.skip(self.root, 'task', 'design', 'Single-file change without architecture impact')
        else:
            s.begin(self.root, 'task', 'design', 'Produce structural design')
            s.finish(
                self.root,
                'task',
                'design',
                self.receipt('design', self.design_outputs(include_arena_judge=include_arena_judge,
                                                           judge_overrides=judge_overrides),
                             include_default=False),
            )
        return s.load(self.root, 'task')

    def start_plan_with_outputs(self, include_design_review=True, suffix='', dr_record=None, dr_doc_overrides=None,
                                resolution=None):
        s.begin(self.root, 'task', 'plan', 'Produce plan and review', resolution)
        state = s.load(self.root, 'task')
        plan_ref = self.ref(f'plan{suffix}.md', b'# Plan\n1. Build carefully\n', 'plan')
        scenarios_ref = self.scenarios_ref(f'scenarios{suffix}.json')
        reviewed_inputs = []
        if state['stages']['spec']['applicable']:
            reviewed_inputs.extend(state['stages']['spec']['history'][-1]['receipt']['outputs'])
        if state['stages']['design']['applicable']:
            reviewed_inputs.extend(
                r for r in state['stages']['design']['history'][-1]['receipt']['outputs']
                if r['kind'] != 'arena-judge'
            )
        reviewed_inputs.extend([plan_ref, scenarios_ref])
        outputs = [plan_ref, scenarios_ref]
        rec = self.receipt('plan', outputs, include_default=False)
        if include_design_review:
            record = dr_record if dr_record is not None else self.reviewed_record(reviewed_inputs)
            self.attach_design_review(rec, record, name=f'design-review{suffix}.json', doc_overrides=dr_doc_overrides)
        return state, rec, reviewed_inputs

    def attach_design_review(self, rec, record, name='design-review.json', doc_overrides=None):
        rec['design_review'] = copy.deepcopy(record)
        rec['outputs'] = [r for r in rec['outputs'] if r['kind'] != 'design-review']
        if record.get('status') in ('reviewed', 'arena-judge'):
            doc = copy.deepcopy(record)
            if doc_overrides:
                doc.update(doc_overrides)
            rec['outputs'].append(self.ref(name, doc, 'design-review'))
        return rec

    def reviewed_record(self, reviewed_inputs, **overrides):
        template = json.loads((Path(s.__file__).parent.parent / 'assets/design-review.json').read_text())
        template.update(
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
        template.update(overrides)
        return template

    def arena_record(self, state, **overrides):
        reviewed_inputs = []
        if state['stages']['spec']['applicable']:
            reviewed_inputs.extend(state['stages']['spec']['history'][-1]['receipt']['outputs'])
        if state['stages']['design']['applicable']:
            reviewed_inputs.extend(
                r for r in state['stages']['design']['history'][-1]['receipt']['outputs']
                if r['kind'] != 'arena-judge'
            )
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
            plan_scope_assessor='plan-coordinator',
            plan_scope_evidence='Verified all plan steps stay within the judged arena interface boundary',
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
        state = s.initialize(self.root, 'bad', 'implementation', 'behavior', 'pre-merge', ['AC1'])
        for bad in ('2026-01-01', True, 123):
            mutated = copy.deepcopy(state)
            mutated['design_review_gate'] = bad
            s.atomic_json(s.state_path(self.root, 'bad'), mutated)
            with self.subTest(bad=bad), self.assertRaisesRegex(s.GateError, 'Unknown design review gate revision'):
                s.load(self.root, 'bad')
        mutated = copy.deepcopy(state)
        legacy_state(mutated).pop('review_workflow')
        s.atomic_json(s.state_path(self.root, 'bad'), mutated)
        with self.assertRaisesRegex(s.GateError, 'Design review gate requires the revised PR workflow'):
            s.load(self.root, 'bad')

        # Legacy task created before 2026-12-09 (no design_review_gate) remains valid without design_review
        self.advance_through_design(endpoint='pre-merge', skip_design=True)
        legacy = s.load(self.root, 'task')
        legacy_state(legacy).pop('design_review_gate', None)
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
                flog = self.ref('focus.log', b'focus ok', 'execution-log')
                log = self.ref('smoke.log', b'ok', 'execution-log')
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
                             observed='pass', evidence=log['path'], status='passed', exit_code=0,
                             scenario_id='S1', execution_kind='real'),
                    ],
                )
                extra = [flog, log, self.ref('results.json', tr, 'test-results'),
                         self.ref('docs.json', dict(checked=True, summary='ok', new_feature=False, ux_ui_changed=False, updates=[], manual=None), 'documentation')]
            s.finish(self.root, 'task', st, self.receipt(st, extra))
        state = s.load(self.root, 'task')
        state['stages']['pr-review']['history'] = [dict(receipt=dict(candidate='candidate', review=dict(
            author_provider='openai', provider='anthropic', author_account='builder', account='reviewer',
            head=HEAD_SHA, base='b', base_sha=SHA_A, candidate='candidate',
            record_url='https://example.test/pr', record_id='1',
            verdict='PASS', findings=[], author_changes_remaining=[])))]
        authority = json.loads((Path(s.__file__).parent.parent / 'assets/pre-merge-authority.json').read_text())
        authority.update(task_id='task', repository='fixture/repo', source='Test',
                         accounts=[dict(id='builder', provider='openai'), dict(id='reviewer', provider='anthropic')])
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-ready.json').read_text())
        for k in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable', 'required_ci_passed',
                  'protections_satisfied', 'human_requests_resolved', 'remote_state_verified'):
            gate[k] = True
        gate.update(head=HEAD_SHA, base='b', base_sha=SHA_A, candidate='candidate', repository='fixture/repo',
                    pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-09',
                    remote_record='obs', production_trigger='none',
                    authority=self.ref('auth.json', authority, 'pre-merge-authority'),
                    evidence=[self.ref('obs.txt', b'obs', 'observation')])
        add_passing_ci(self.ref, gate)
        s.validate_premerge_readiness(self.root, state, gate)

    def test_missing_or_unknown_gate_rejects_plan_and_blocks_downstream(self):
        self.advance_through_design(skip_design=False)
        state, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        with self.assertRaisesRegex(s.GateError, 'Plan requires design_review gate receipt'):
            s.finish(self.root, 'task', 'plan', rec)
        for bad_dr, pattern in (
            ({'status': 'unknown'}, 'Unknown design review status'),
            ('skipped', 'Invalid design review record'),
            ([], 'Invalid design review record'),
        ):
            bad_rec = copy.deepcopy(rec)
            bad_rec['design_review'] = bad_dr
            with self.subTest(bad_dr=bad_dr), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad_rec)
        for downstream in ('test-design', 'build'):
            with self.subTest(downstream=downstream), self.assertRaisesRegex(s.GateError, 'Stage plan is not complete'):
                s.begin(self.root, 'task', downstream, 'Attempt premature entry')

    def test_arena_route_uses_design_revision_when_plan_candidate_changes(self):
        from unittest.mock import patch
        import route_assignment
        from test_route_assignment import response, ticket
        model = 'claude/claude-sonnet-5-5'
        saved = self.advance_through_design(routed=True, include_arena_judge=True,
                                            judge_overrides=dict(model=model))
        _, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        rec['candidate'] = 'later-plan'
        task = dict(ticket(), kind='design-review', author='openai',
                    provider='anthropic', task_id='task')
        task.pop('readiness')
        task['candidates'] = [dict(c, model=model) for c in task['candidates']]
        for revision in ('later-plan', 'candidate'):
            path = self.root / (revision + '.json')
            with patch.object(route_assignment.router, 'send', return_value=response()):
                route_assignment.route(dict(task, revision=revision), path)
            record = self.arena_record(saved, model=model, candidate=rec['candidate'],
                model_verified=True, requested_effort='medium', effort='medium',
                route=dict(kind='jev-route', path=path.name, sha256=s.digest(path)))
            self.attach_design_review(rec, record)
            if revision == 'later-plan':
                with self.assertRaisesRegex(s.GateError, 'Unbound reviewer'):
                    s.finish(self.root, 'task', 'plan', rec)
            else:
                s.finish(self.root, 'task', 'plan', rec)

    def test_routed_design_review(self):
        from test_route_assignment import routed_fixture
        self.advance_through_design(routed=True)
        _, rec, inputs = self.start_plan_with_outputs(include_design_review=False)
        _, pair = routed_fixture(self.root, candidate='task', diff=rec['candidate'])
        run = pair['attempts'][0]
        import route_assignment
        from unittest.mock import patch
        from test_route_assignment import response
        path = self.root / 'design-route.json'
        task = s.read_json(self.root / run['route']['path'])['task']
        task['kind'] = 'design-review'
        with patch.object(route_assignment.router, 'send', return_value=response()):
            route_assignment.route(task, path)
        record = self.reviewed_record(inputs, requested_effort='medium', effort='medium',
            model=run['model'], model_verified=True,
            route=dict(kind='jev-route', path=path.name, sha256=s.digest(path)))
        record.pop('shared_optional_review', None)
        for change in [dict(reviewer_slot=3), dict(provider='openai'), dict(route=run['route']),
                       dict(effort='low'), dict(model_verified=False)]:
            self.attach_design_review(rec, dict(record, **change))
            with self.assertRaises(s.GateError):
                s.finish(self.root, 'task', 'plan', rec)
        self.attach_design_review(rec, record)
        s.finish(self.root, 'task', 'plan', rec)

    def test_reviewed_gate_accepts_valid_and_rejects_violations(self):
        self.advance_through_design(skip_design=False)
        state, base_rec, reviewed_inputs = self.start_plan_with_outputs(include_design_review=True)

        # Missing or duplicate design-review output, or non-JSON deliverable
        no_dr = copy.deepcopy(base_rec)
        no_dr['outputs'] = [r for r in no_dr['outputs'] if r['kind'] != 'design-review']
        with self.assertRaisesRegex(s.GateError, 'Design review requires one design-review deliverable'):
            s.finish(self.root, 'task', 'plan', no_dr)

        dup_dr = copy.deepcopy(base_rec)
        dup_dr['outputs'].append(self.ref('design-review-extra.json', base_rec['design_review'], 'design-review'))
        with self.assertRaisesRegex(s.GateError, 'Design review requires one design-review deliverable'):
            s.finish(self.root, 'task', 'plan', dup_dr)

        text_dr = copy.deepcopy(base_rec)
        text_dr['outputs'] = [r for r in text_dr['outputs'] if r['kind'] != 'design-review']
        text_dr['outputs'].append(self.ref('design-review-text.md', b'# Design Review PASS\n', 'design-review'))
        with self.assertRaisesRegex(s.GateError, 'Cannot read JSON'):
            s.finish(self.root, 'task', 'plan', text_dr)

        # Reviewer config, context, model/effort, record, verdict, findings, duplicate reviewed_inputs violations
        invalid_dr_cases = [
            (dict(provider='openai', reviewer_slot=1, unavailable_reviewers=[]),
             'First and second reviewers must differ'),
            (dict(provider='codex-personal', reviewer_slot=2,
                  unavailable_reviewers=[reviewer_fields(2)['unavailable_reviewers'][0]]),
             'First and second reviewers must differ'),
            (dict(context_id='build-context'), 'Unverified reviewer independence/model'),
            (dict(latest_ga_model_verified=False), 'Unverified reviewer independence/model'),
            (dict(effort_verified=False), 'Reviewer must resolve verified authorized effort'),
            (dict(requested_effort='medium', effort='medium'), 'Reviewer must resolve verified authorized effort'),
            (dict(fresh_context_verified=False), 'Design review requires verified fresh context'),
            (dict(candidate='stale-candidate'), 'Design review not current PASS'),
            (dict(verdict='CHANGES_REQUIRED'), 'Design review not current PASS'),
            (dict(record_id=''), 'Missing design review record_id'),
            (dict(record_url=''), 'Invalid design review record_url'),
            (dict(author_changes_remaining=['DR-1']), 'Author-selected changes remain'),
            (dict(findings=[design_finding(resolved=False)]), 'Unresolved Must Fix finding'),
            (dict(findings=[dict(design_finding(fid='DR-HIGH', classification='recommended', resolved=False), severity='HIGH')]),
             'BLOCKER/HIGH findings cannot be recommendations'),
            (dict(reviewed_inputs=reviewed_inputs[:-1]), 'Design review must cover current spec, design and plan artifacts'),
            (dict(reviewed_inputs=[*reviewed_inputs, reviewed_inputs[0]]), 'Duplicate reviewed input references'),
        ]
        for idx, (patch_fields, pattern) in enumerate(invalid_dr_cases):
            bad_rec = copy.deepcopy(base_rec)
            record = dict(self.reviewed_record(reviewed_inputs), **patch_fields)
            self.attach_design_review(bad_rec, record, name='design-review-bad.json')
            with self.subTest(case=idx, keys=list(patch_fields)), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad_rec)

        # Mismatched structured design-review deliverable checks (CODEX-120-2, CLAUDE-120-9)
        stale_plan_ref = self.ref('plan-stale.md', b'# Older plan\n', 'plan')
        other_reviewed = [*reviewed_inputs[:-2], stale_plan_ref, reviewed_inputs[-1]]
        mismatch_cases = [
            (dict(status='arena-judge'), 'status disagrees'),
            (dict(candidate='other-candidate'), 'candidate disagrees'),
            (dict(record_id='other-id'), 'record_id disagrees'),
            (dict(verdict='CHANGES_REQUIRED'), 'verdict disagrees'),
            (dict(author_provider='codex'), 'author_provider disagrees'),
            (dict(provider='google'), 'provider disagrees'),
            (dict(provider='claude'), 'provider disagrees'),
            (dict(model='other-model'), 'model disagrees'),
            (dict(context_id='other-context'), 'context_id disagrees'),
            (dict(reviewed_inputs=other_reviewed), 'disagrees with receipt reviewed_inputs'),
            (dict(reviewed_inputs=list(reversed(reviewed_inputs))), 'disagrees with receipt reviewed_inputs'),
            (dict(reviewed_inputs=[dict(reviewed_inputs[0], extra='note'), *reviewed_inputs[1:]]),
             'disagrees with receipt reviewed_inputs'),
            (dict(findings=[design_finding(fid='DR-99')]), 'findings disagree'),
        ]
        for idx, (doc_patch, pattern) in enumerate(mismatch_cases):
            bad_rec = copy.deepcopy(base_rec)
            self.attach_design_review(bad_rec, self.reviewed_record(reviewed_inputs),
                                      name=f'design-review-mismatch-{idx}.json', doc_overrides=doc_patch)
            with self.subTest(mismatch=idx, keys=list(doc_patch)), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad_rec)

        # Valid slot-3 fallback and optional record_url=None
        slot3_rec = copy.deepcopy(base_rec)
        slot3_record = self.reviewed_record(
            reviewed_inputs,
            **reviewer_fields(slot=3, provider='openai', author_provider='openai'),
            record_url=None,
            findings=[design_finding(fid='DR-1', classification='required', resolved=True)],
        )
        self.attach_design_review(slot3_rec, slot3_record, name='design-review.json')
        s.finish(self.root, 'task', 'plan', slot3_rec)
        (self.root / 'plan.md').write_text('# Mutated after review\n')
        with self.assertRaisesRegex(s.GateError, 'Stale artifact'):
            s.begin(self.root, 'task', 'test-design', 'Start test design on stale plan')

    def test_extra_reviewed_inputs_immutable_snapshot_boundary(self):
        # CLAUDE-120-1 & CLAUDE-120-5: mutable source paths rejected, frozen reports/sdlc/<task>/ snapshot allowed across build,
        # and mutating that frozen snapshot directly breaks reviewed_inputs check_ref.
        self.advance_through_design(skip_design=False)
        state, base_rec, reviewed_inputs = self.start_plan_with_outputs(include_design_review=True)

        # Mutable live source path outside upstream deliverables / reports/sdlc/<task>/ MUST fail
        src_ref = self.ref('src/mod.py', b'x = 1\n', 'code-evidence')
        bad_rec = copy.deepcopy(base_rec)
        self.attach_design_review(
            bad_rec,
            self.reviewed_record([*reviewed_inputs, src_ref]),
            name='design-review-live-src.json',
        )
        with self.assertRaisesRegex(s.GateError, 'Extra reviewed_inputs must be upstream stage deliverables or frozen snapshots'):
            s.finish(self.root, 'task', 'plan', bad_rec)

        # Live task state files under reports/sdlc/<task>/ MUST also fail (including symlinks, .state.lock, and case variants)
        state_file = s.state_path(self.root, 'task')
        symlink_ref_path = self.root / 'reports/sdlc/task/evidence/link-state.json'
        symlink_ref_path.parent.mkdir(parents=True, exist_ok=True)
        symlink_ref_path.symlink_to(state_file)
        temp_state_ref = self.ref('reports/sdlc/task/.sdlc-temp.json', b'{}', 'state-temp')
        live_state_refs = [
            ('artifacts.json', dict(kind='state', path='reports/sdlc/task/artifacts.json', sha256=s.digest(state_file))),
            ('Artifacts.json', dict(kind='state', path='reports/sdlc/task/Artifacts.json', sha256=s.digest(state_file))),
            ('.state.lock', dict(kind='state-lock', path='reports/sdlc/task/.state.lock', sha256='0' * 64)),
            ('.STATE.LOCK', dict(kind='state-lock', path='reports/sdlc/task/.STATE.LOCK', sha256='0' * 64)),
            ('.sdlc-temp', temp_state_ref),
            ('.SDLC-temp', dict(kind='state-temp', path='reports/sdlc/task/.SDLC-temp.json', sha256='0' * 64)),
            ('symlink-artifacts.json', dict(kind='state-link', path='reports/sdlc/task/evidence/link-state.json', sha256=s.digest(state_file))),
        ]
        if (self.root / 'REPORTS/SDLC/TASK/ARTIFACTS.JSON').exists():
            live_state_refs.append(
                ('REPORTS-ARTIFACTS.JSON', dict(kind='state', path='REPORTS/SDLC/TASK/ARTIFACTS.JSON', sha256=s.digest(state_file)))
            )
        for label, bad_ref in live_state_refs:
            bad_live = copy.deepcopy(base_rec)
            self.attach_design_review(
                bad_live,
                self.reviewed_record([*reviewed_inputs, bad_ref]),
                name=f'design-review-{label}.json',
            )
            with self.subTest(live_ref=label), self.assertRaisesRegex(
                s.GateError, 'Live task state files cannot be used as reviewed_inputs'
            ):
                s.finish(self.root, 'task', 'plan', bad_live)
        symlink_ref_path.unlink()

        # Absent/unhashed or 0-byte references are forbidden in reviewed_inputs (CODEX-120-R3-01)
        existing_snap = self.ref('reports/sdlc/task/evidence/existing.txt', b'keep\n', 'candidate-source')
        empty_snap = self.ref('reports/sdlc/task/evidence/empty.txt', b'', 'candidate-source')
        invalid_snapshot_refs = [
            ('absent-true-ghost',
             dict(kind='candidate-source', path='reports/sdlc/task/evidence/ghost.txt', absent=True, sha256=None),
             'Reviewed inputs must reference existing hashed files with SHA-256 digests'),
            ('absent-false-marker',
             dict(existing_snap, absent=False),
             'Reviewed inputs must reference existing hashed files with SHA-256 digests'),
            ('empty-candidate-source',
             empty_snap,
             'Missing/empty artifact'),
        ]
        for label, bad_ref, pattern in invalid_snapshot_refs:
            bad_snap = copy.deepcopy(base_rec)
            self.attach_design_review(
                bad_snap,
                self.reviewed_record([*reviewed_inputs, bad_ref]),
                name=f'design-review-{label}.json',
            )
            with self.subTest(invalid_snap=label), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad_snap)

        # Frozen evidence snapshot (including a copied state snapshot) under reports/sdlc/task/ PASSES plan
        # and remains valid when artifacts.json and src/mod.py change downstream (while build still supports absent=True)!
        snap_ref = self.ref('reports/sdlc/task/evidence/mod-baseline.txt', b'x = 1\n', 'code-evidence')
        state_snap_ref = self.ref('reports/sdlc/task/evidence/state-snapshot.json', state_file.read_bytes(), 'state-snapshot')
        good_rec = copy.deepcopy(base_rec)
        self.attach_design_review(
            good_rec,
            self.reviewed_record([*reviewed_inputs, snap_ref, state_snap_ref]),
            name='design-review.json',
        )
        s.finish(self.root, 'task', 'plan', good_rec)

        s.begin(self.root, 'task', 'test-design', 'Design tests')
        s.finish(self.root, 'task', 'test-design', self.receipt('test-design', [self.ref('tp.md', b'# TP', 'test-plan')], include_default=False))
        s.begin(self.root, 'task', 'build', 'Edit src/mod.py cleanly despite snapshot in reviewed_inputs')
        (self.root / 'src/mod.py').write_text('x = 2\n')
        s.finish(self.root, 'task', 'build', self.receipt('build', [
            self.ref('build.diff', b'-x = 1\n+x = 2\n', 'change-record'),
            self.ref('src/mod.py', b'x = 2\n', 'candidate-source'),
            dict(kind='candidate-source', path='src/deleted.py', absent=True, sha256=None),
        ], author=dict(provider='openai', account='builder', context_id='build-context')))

        # Mutating the frozen snapshot itself triggers Stale artifact on reviewed_inputs during check_completed(plan)
        (self.root / 'reports/sdlc/task/evidence/mod-baseline.txt').write_text('tampered\n')
        with self.assertRaisesRegex(s.GateError, 'Stale artifact: .*mod-baseline\\.txt'):
            s.begin(self.root, 'task', 'self-verification', 'Must detect mutated frozen design-review snapshot')

    def test_reviewed_works_with_intent_effort_authority_and_skipped_design(self):
        state = s.initialize(self.root, 'task', 'implementation', 'behavior', 'pre-merge', ['AC1'])
        state['reviewer_policy'] = state['events'][0]['reviewer_policy'] = s.LEGACY_PAIR
        state.pop('role_contract', None)  # Historical paired-v1 tasks predate the role contract.
        s.atomic_json(s.state_path(self.root, 'task'), state)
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
        state, rec, reviewed_inputs = self.start_plan_with_outputs(include_design_review=False)
        auth_ref = s.load(self.root, 'task')['stages']['intent']['history'][-1]['receipt']['outputs'][1]

        rec_high = copy.deepcopy(rec)
        self.attach_design_review(rec_high, self.reviewed_record(reviewed_inputs, reviewer_effort_authority=auth_ref), name='dr-high.json')
        with self.assertRaisesRegex(s.GateError, 'Reviewer must resolve verified authorized effort'):
            s.finish(self.root, 'task', 'plan', rec_high)

        rec_med = copy.deepcopy(rec)
        self.attach_design_review(
            rec_med,
            self.reviewed_record(reviewed_inputs, requested_effort='medium', effort='medium', reviewer_effort_authority=auth_ref),
            name='dr-med.json',
        )
        s.finish(self.root, 'task', 'plan', rec_med)
        s.begin(self.root, 'task', 'test-design', 'Proceed after reviewed plan')

    def test_cross_attempt_finding_handoff_and_anti_evasion(self):
        self.advance_through_design(skip_design=False)
        _, rec1, reviewed_inputs = self.start_plan_with_outputs(include_design_review=False, suffix='-1')
        rec1.update(
            decision='BLOCKED',
            reason='Design review requested changes',
        )
        self.attach_design_review(
            rec1,
            self.reviewed_record(
                reviewed_inputs,
                verdict='CHANGES_REQUIRED',
                findings=[design_finding(fid='DR-1', classification='required', resolved=False)],
            ),
            name='dr-1.json',
        )
        s.finish(self.root, 'task', 'plan', rec1)

        _, rec2, reviewed_inputs2 = self.start_plan_with_outputs(
            include_design_review=False, suffix='-2',
            resolution='Synthetic human decision: retry after the recorded failure (fixture)')
        dropped = copy.deepcopy(rec2)
        self.attach_design_review(dropped, self.reviewed_record(reviewed_inputs2, findings=[]), name='dr-drop.json')
        with self.assertRaisesRegex(s.GateError, 'Reviewer handoff dropped finding DR-1'):
            s.finish(self.root, 'task', 'plan', dropped)

        downgraded = copy.deepcopy(rec2)
        f_down = design_finding(fid='DR-1', classification='recommended', resolved=False)
        f_down['severity'] = 'LOW'
        f_down['reviewer_resolution'] = ''
        self.attach_design_review(downgraded, self.reviewed_record(reviewed_inputs2, findings=[f_down]), name='dr-down.json')
        with self.assertRaisesRegex(s.GateError, 'Unexplained downgrade of DR-1'):
            s.finish(self.root, 'task', 'plan', downgraded)

        blocked2 = copy.deepcopy(rec2)
        blocked2.update(decision='BLOCKED', reason='Needs design update for DR-1')
        self.attach_design_review(
            blocked2,
            self.reviewed_record(
                reviewed_inputs2,
                verdict='CHANGES_REQUIRED',
                findings=[design_finding(fid='DR-1', classification='required', resolved=False)],
            ),
            name='dr-2b.json',
        )
        s.finish(self.root, 'task', 'plan', blocked2)

        s.begin(self.root, 'task', 'design', 'Revise design per DR-1',
                'Synthetic human decision: retry after the recorded failure (fixture)')
        new_design_outputs = self.design_outputs('-v2')
        s.finish(self.root, 'task', 'design', self.receipt('design', new_design_outputs))
        self.assertEqual(s.load(self.root, 'task')['stages']['plan']['status'], 'stale')

        _, rec3, new_inputs = self.start_plan_with_outputs(include_design_review=False, suffix='-3')
        stale_inputs_rec = copy.deepcopy(rec3)
        self.attach_design_review(
            stale_inputs_rec,
            self.reviewed_record(reviewed_inputs, findings=[design_finding(fid='DR-1', classification='required', resolved=True)]),
            name='dr-stale.json',
        )
        with self.assertRaisesRegex(s.GateError, 'Design review must cover current spec, design and plan artifacts'):
            s.finish(self.root, 'task', 'plan', stale_inputs_rec)

        self.attach_design_review(
            rec3,
            self.reviewed_record(new_inputs, findings=[design_finding(fid='DR-1', classification='required', resolved=True)]),
            name='dr-3.json',
        )
        s.finish(self.root, 'task', 'plan', rec3)

        # CODEX-120-4 & CLAUDE-120-4: test skip anti-evasion independently for (a) findings-only, (b) CHANGES_REQUIRED-only, (c) NEEDS_HUMAN-only
        skip_cases = [
            ('findings-only', dict(verdict='PASS', findings=[design_finding(fid='DR-1', classification='recommended', resolved=False)])),
            ('changes-required-only', dict(verdict='CHANGES_REQUIRED', findings=[])),
            ('needs-human-only', dict(verdict='NEEDS_HUMAN', findings=[])),
        ]
        for label, prior_patch in skip_cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                r = Path(td)
                s.initialize(r, 't2', 'implementation', 'behavior', 'pre-merge', ['AC1'])
                for st in ('triage', 'intent', 'investigation', 'spec'):
                    st_obj = s.load(r, 't2')
                    s.begin(r, 't2', st, f'Run {st}')
                    p = r / f'{st}.md'
                    p.write_text('x')
                    s.finish(r, 't2', st, dict(
                        iteration=1, decision='PROCEED', reason='ok', authority_source='t', candidate='c', next_action='n',
                        inputs=s.required_inputs(st_obj, st), outputs=[dict(kind=st, path=f'{st}.md', sha256=s.digest(p))],
                        assessment=dict(assessor='a', summary='s', criteria=['AC1']),
                    ))
                s.skip(r, 't2', 'design', 'Initial skip')
                st_obj = s.load(r, 't2')
                s.begin(r, 't2', 'plan', 'Attempt 1 blocked')
                p_plan = r / 'plan.md'
                p_plan.write_text('plan')
                p_sc = r / 'sc.json'
                p_sc.write_text(json.dumps(dict(scenarios=[dict(id='S1', user='u', goal='g', prerequisites='p',
                                                                steps=['s'], expected='e', failure='f', criteria=['AC1'])])))
                r_plan = dict(kind='plan', path='plan.md', sha256=s.digest(p_plan))
                r_sc = dict(kind='user-scenarios', path='sc.json', sha256=s.digest(p_sc))
                spec_ref = st_obj['stages']['spec']['history'][-1]['receipt']['outputs']
                dr_prior = dict(
                    status='reviewed', **reviewer_fields(), fresh_context_verified=True, candidate='c',
                    record_id='dr-1', reviewed_inputs=[*spec_ref, r_plan, r_sc], author_changes_remaining=[],
                    **prior_patch,
                )
                s.finish(r, 't2', 'plan', dict(
                    iteration=1, decision='BLOCKED', reason='Prior review state', authority_source='t', candidate='c', next_action='fix',
                    design_review=dr_prior,
                ))
                s.begin(r, 't2', 'plan', 'Try to evade via skip',
                        'Synthetic human decision: retry after the recorded failure (fixture)')
                expected_err = ('Cannot skip design review after earlier review findings'
                                if prior_patch['findings']
                                else 'Cannot skip design review after an earlier non-PASS design review verdict')
                with self.assertRaisesRegex(s.GateError, expected_err):
                    s.finish(r, 't2', 'plan', dict(
                        iteration=2, decision='PROCEED', reason='ok', authority_source='t', candidate='c', next_action='build',
                        inputs=s.required_inputs(s.load(r, 't2'), 'plan'), outputs=[r_plan, r_sc],
                        assessment=dict(assessor='a', summary='s', criteria=['AC1']),
                        design_review=dict(status='skipped', skip_reason='Trying to skip after review',
                                           skip_criteria_checked=clean_skip_criteria()),
                    ))

    def test_arena_judge_gate_rules(self):
        # Arena judge accepted ONLY when design recorded valid cross-provider arena-judge deliverable
        state = self.advance_through_design(skip_design=False, include_arena_judge=True)
        _, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        base_arena = self.arena_record(state)

        for idx, (bad_patch, pattern) in enumerate((
            (dict(provider='openai', reviewer_slot=1, unavailable_reviewers=[]), 'First and second reviewers must differ'),
            (reviewer_fields(slot=3, provider='openai', author_provider='openai'),
             'Arena judge must be from a different provider than the design lead'),
            (dict(arena_candidates=['openai/only-one']), 'Arena judge requires at least two distinct candidates'),
            (dict(arena_candidates=['openai/dup', 'openai/dup']), 'Arena judge requires at least two distinct candidates'),
            (dict(arena_candidates=['openai/a', '   ']), 'Arena judge requires at least two distinct candidates'),
            (dict(arena_synthesis_verified=False), 'Arena judge requires verified synthesis'),
            (dict(plan_within_arena_scope=False), 'Arena judge reuse requires plan_within_arena_scope with assessor and evidence'),
            (dict(plan_scope_assessor=''), 'Arena judge reuse requires plan_within_arena_scope with assessor and evidence'),
            (dict(plan_scope_evidence=''), 'Arena judge reuse requires plan_within_arena_scope with assessor and evidence'),
            (dict(record_id='different-arena-id'), 'Design stage arena-judge record_id differs'),
            (dict(arena_candidates=['openai/x', 'anthropic/y']), 'Design stage arena-judge candidates differ'),
            (dict(model='other-model'), 'Design stage arena-judge identity differs'),
        )):
            bad = copy.deepcopy(rec)
            self.attach_design_review(bad, dict(base_arena, **bad_patch), name=f'arena-bad-{idx}.json')
            with self.subTest(bad_patch=bad_patch), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad)

        # Mismatched structured design-review deliverable on arena-judge (CODEX-120-1, CODEX-120-2, CLAUDE-120-9)
        for doc_patch, pattern in (
            (dict(status='reviewed'), 'status disagrees'),
            (dict(candidate='other-candidate'), 'candidate disagrees'),
            (dict(author_provider='codex'), 'author_provider disagrees'),
            (dict(provider='claude'), 'provider disagrees'),
            (dict(reviewed_inputs=list(reversed(base_arena['reviewed_inputs']))), 'disagrees with receipt reviewed_inputs'),
            (dict(reviewed_inputs=[dict(base_arena['reviewed_inputs'][0], extra='note'), *base_arena['reviewed_inputs'][1:]]),
             'disagrees with receipt reviewed_inputs'),
            (dict(arena_candidates=['openai/z', 'anthropic/y']), 'disagrees with arena-judge receipt'),
            (dict(arena_synthesis_verified=False), 'disagrees with arena-judge receipt'),
        ):
            bad_doc = copy.deepcopy(rec)
            self.attach_design_review(bad_doc, base_arena, name='arena-doc-mismatch.json', doc_overrides=doc_patch)
            with self.subTest(arena_doc_patch=doc_patch), self.assertRaisesRegex(s.GateError, pattern):
                s.finish(self.root, 'task', 'plan', bad_doc)

        # Missing design-review deliverable fails on arena-judge too (CODEX-120-3 consistency)
        no_dr_arena = copy.deepcopy(rec)
        no_dr_arena['design_review'] = base_arena
        with self.assertRaisesRegex(s.GateError, 'Design review requires one design-review deliverable'):
            s.finish(self.root, 'task', 'plan', no_dr_arena)

        # Valid arena-judge succeeds when design-review deliverable is attached
        good_arena = copy.deepcopy(rec)
        self.attach_design_review(good_arena, base_arena, name='design-review.json')
        s.finish(self.root, 'task', 'plan', good_arena)

        # Valid slot-2 different-provider arena-judge succeeds (CLAUDE-120-9)
        with tempfile.TemporaryDirectory() as td:
            orig_root = self.root
            self.root = Path(td)
            try:
                st2 = self.advance_through_design(
                    skip_design=False,
                    include_arena_judge=True,
                    judge_overrides=dict(provider='google', author_provider='openai'),
                )
                _, slot2_rec, _ = self.start_plan_with_outputs(include_design_review=False)
                slot2_arena = self.arena_record(
                    st2,
                    **reviewer_fields(slot=2, provider='google', author_provider='openai', account='google-judge'),
                )
                self.attach_design_review(slot2_rec, slot2_arena, name='design-review.json')
                s.finish(self.root, 'task', 'plan', slot2_rec)
                s.begin(self.root, 'task', 'test-design', 'Slot-2 different-provider arena judge proceeds')
            finally:
                self.root = orig_root

        # Negative design-stage arena-judge scenarios (CODEX-120-1, CODEX-120-2)
        for case, design_kwargs, plan_mutation, pattern in (
            ('missing-design-arena-judge', dict(include_arena_judge=False), None,
             'Arena judge design review requires one arena-judge deliverable from the design stage'),
            ('missing-judge-skipped-key', dict(include_arena_judge=True, judge_overrides={'judge_skipped': OMIT}), None,
             'Design stage arena-judge record must explicitly record judge_skipped: false'),
            ('skipped-judge-in-design', dict(include_arena_judge=True, judge_overrides=dict(judge_skipped=True)), None,
             'Design stage arena-judge record must explicitly record judge_skipped: false'),
            ('non-pass-judge-in-design', dict(include_arena_judge=True, judge_overrides=dict(verdict='CHANGES_REQUIRED')), None,
             'Design stage arena-judge record is not PASS'),
            ('same-provider-in-design-arena-judge',
             dict(include_arena_judge=True, judge_overrides=dict(author_provider='anthropic', provider='anthropic')), None,
             'Design stage arena-judge record must show a different provider than the design lead'),
            ('missing-author-provider-in-design-arena-judge',
             dict(include_arena_judge=True, judge_overrides={'author_provider': OMIT}), None,
             'Design stage arena-judge record must show a different provider than the design lead'),
            ('author-provider-mismatch-in-design-arena-judge',
             dict(include_arena_judge=True, judge_overrides=dict(author_provider='google', provider='anthropic')), None,
             'Design stage arena-judge identity differs'),
            ('provider-alias-mismatch-in-design-arena-judge',
             dict(include_arena_judge=True, judge_overrides=dict(provider='claude')), None,
             'Design stage arena-judge identity differs'),
            ('arena-candidates-mismatch-in-design',
             dict(include_arena_judge=True, judge_overrides=dict(arena_candidates=['openai/other', 'anthropic/cand-b'])), None,
             'Design stage arena-judge candidates differ'),
            ('arena-synthesis-false-in-design',
             dict(include_arena_judge=True, judge_overrides=dict(arena_synthesis_verified=False)), None,
             'Design stage arena-judge synthesis not verified'),
            ('reviewed-inputs-mismatch-between-plan-and-design',
             dict(include_arena_judge=True), 'extra-snapshot',
             'Design stage arena-judge reviewed_inputs differ from receipt'),
            ('reviewed-inputs-order-mismatch-between-plan-and-design',
             dict(include_arena_judge=True), 'reverse',
             'Design stage arena-judge reviewed_inputs differ from receipt'),
            ('reviewed-inputs-extra-field-mismatch-between-plan-and-design',
             dict(include_arena_judge=True), 'extra-field',
             'Design stage arena-judge reviewed_inputs differ from receipt'),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as td:
                orig_root = self.root
                self.root = Path(td)
                try:
                    st = self.advance_through_design(skip_design=False, **design_kwargs)
                    _, r2, _ = self.start_plan_with_outputs(include_design_review=False)
                    arena_rec = self.arena_record(st)
                    if plan_mutation == 'extra-snapshot':
                        snap = self.ref('reports/sdlc/task/evidence/plan-extra.txt', b'extra\n', 'code-evidence')
                        arena_rec['reviewed_inputs'].append(snap)
                    elif plan_mutation == 'reverse':
                        arena_rec['reviewed_inputs'].reverse()
                    elif plan_mutation == 'extra-field':
                        arena_rec['reviewed_inputs'][0]['extra'] = 'note'
                    self.attach_design_review(r2, arena_rec, name='dr.json')
                    with self.assertRaisesRegex(s.GateError, pattern):
                        s.finish(self.root, 'task', 'plan', r2)
                finally:
                    self.root = orig_root

        # Arena judge cannot be claimed when design stage was skipped
        with tempfile.TemporaryDirectory() as td:
            orig_root = self.root
            self.root = Path(td)
            try:
                state2 = self.advance_through_design(skip_design=True)
                _, rec2, _ = self.start_plan_with_outputs(include_design_review=False)
                self.attach_design_review(rec2, self.arena_record(state2), name='dr.json')
                with self.assertRaisesRegex(s.GateError, 'Arena judge design review requires an applicable design stage'):
                    s.finish(self.root, 'task', 'plan', rec2)
            finally:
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
        with self.assertRaisesRegex(s.GateError, 'Cannot skip design review when design stage applies'):
            s.finish(self.root, 'task', 'plan', rec)

        with tempfile.TemporaryDirectory() as td:
            orig_root = self.root
            self.root = Path(td)
            try:
                self.advance_through_design(skip_design=True)
                _, rec2, _ = self.start_plan_with_outputs(include_design_review=False)
                for bad_dr, pattern in (
                    (dict(status='skipped', skip_reason='', skip_criteria_checked=clean_skip_criteria()),
                     'Skipped design review requires skip_reason'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(architecture_or_boundary_change=True)),
                     'Skipped design review must confirm all non-trivial triggers are false'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(multi_slice_or_parallel_plan=0)),
                     'Skipped design review must confirm all non-trivial triggers are false'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(extra_flag=False)),
                     'Skipped design review must confirm all non-trivial triggers are false'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked={k: False for k in SKIP_CRITERIA[:-1]}),
                     'Skipped design review must confirm all non-trivial triggers are false'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(), verdict='PASS'),
                     'Skipped design review cannot record findings or verdict'),
                    (dict(status='skipped', skip_reason='ok', skip_criteria_checked=clean_skip_criteria(), findings=[design_finding()]),
                     'Skipped design review cannot record findings or verdict'),
                ):
                    bad = copy.deepcopy(rec2)
                    bad['design_review'] = bad_dr
                    with self.subTest(bad_dr=bad_dr), self.assertRaisesRegex(s.GateError, pattern):
                        s.finish(self.root, 'task', 'plan', bad)

                good = copy.deepcopy(rec2)
                good['design_review'] = dict(
                    status='skipped',
                    skip_reason='Single-file copy fix touching none of the 5 triggers',
                    skip_criteria_checked=clean_skip_criteria(),
                )
                s.finish(self.root, 'task', 'plan', good)
            finally:
                self.root = orig_root

    def test_arena_judge_premerge_account_authorization(self):
        # CLAUDE-120-5: ensure pre-merge account/provider authorization also enforces arena-judge accounts
        state = self.advance_through_design(skip_design=False, include_arena_judge=True)
        _, rec, _ = self.start_plan_with_outputs(include_design_review=False)
        arena_rec = self.arena_record(state, account='arena-judge-account')
        self.attach_design_review(rec, arena_rec, name='design-review.json')
        s.finish(self.root, 'task', 'plan', rec)
        state = s.load(self.root, 'task')
        legacy_state(state)
        state['stages']['self-verification']['history'] = [dict(receipt=dict(candidate='candidate'))]
        state['stages']['pr-review']['history'] = [dict(receipt=dict(candidate='candidate', review=dict(
            author_provider='openai', provider='anthropic', author_account='builder', account='pr-reviewer',
            head='h', base='b', candidate='candidate', record_url='https://example.test/pr', record_id='1',
            verdict='PASS', findings=[], author_changes_remaining=[])))]
        authority = json.loads((Path(s.__file__).parent.parent / 'assets/pre-merge-authority.json').read_text())
        authority.update(
            task_id='task', repository='fixture/repo', source='Test',
            accounts=[dict(id='builder', provider='openai'), dict(id='pr-reviewer', provider='anthropic')],
        )
        gate = json.loads((Path(s.__file__).parent.parent / 'assets/merge-ready.json').read_text())
        for k in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable', 'required_ci_passed',
                  'protections_satisfied', 'human_requests_resolved', 'remote_state_verified'):
            gate[k] = True
        gate.update(
            head='h', base='b', candidate='candidate', repository='fixture/repo',
            pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-09',
            remote_record='obs', production_trigger='none',
            authority=self.ref('auth.json', authority, 'pre-merge-authority'),
            evidence=[self.ref('obs.txt', b'obs', 'observation')],
        )
        with self.assertRaisesRegex(s.GateError, 'Execution account/provider outside authority'):
            s.validate_premerge_readiness(self.root, state, gate)
        # Wrong provider for arena-judge account also rejected
        authority['accounts'].append(dict(id='arena-judge-account', provider='openai'))
        gate['authority'] = self.ref('auth.json', authority, 'pre-merge-authority')
        with self.assertRaisesRegex(s.GateError, 'Execution account/provider outside authority'):
            s.validate_premerge_readiness(self.root, state, gate)
        # Matching provider passes
        authority['accounts'][-1] = dict(id='arena-judge-account', provider='anthropic')
        gate['authority'] = self.ref('auth.json', authority, 'pre-merge-authority')
        s.validate_premerge_readiness(self.root, state, gate)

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

        # Replay a design-gated pre-pair workflow, including its original PR account.
        s.atomic_json(s.state_path(self.root, 'task'), legacy_state(s.load(self.root, 'task')))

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
        blocked_plan = make_receipt(
            'plan',
            [plan1_ref, sc1_ref, self.ref('dr-1.json', blocked_dr, 'design-review')],
            include_default=False,
            decision='BLOCKED',
            reason='DR-1 must be resolved before build',
            design_review=blocked_dr,
        )
        finish_cli('plan', blocked_plan)
        err = self.cli('begin', '--stage', 'test-design', '--objective', 'Must reject blocked plan', success=False)
        self.assertIn('Stage plan is not complete', err['error'])

        # Plan attempt 2: PROCEED with DR-1 resolved
        self.cli('begin', '--stage', 'plan', '--objective', 'Revise plan and confirm DR-1 resolution')
        plan2_ref = self.ref('plans-task-2.md', b'# Plan v2\n', 'plan')
        sc2_ref = self.scenarios_ref('sc-2.json')
        passed_dr = self.reviewed_record(
            [*spec_outputs, *design_outputs, plan2_ref, sc2_ref],
            record_id='dr-2',
            findings=[design_finding(fid='DR-1', classification='required', resolved=True)],
        )
        dr2_file = self.ref('dr-2.json', passed_dr, 'design-review')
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
            head=HEAD_SHA, base='base', base_sha=SHA_A, candidate='candidate',
            record_url='https://example.test/pr/1', record_id='pr-1',
            verdict='PASS', findings=[], author_changes_remaining=[],
        )
        finish_cli('pr-review', make_receipt('pr-review', review=pr_rev))

        # Pre-merge readiness must verify BOTH pr-reviewer AND design-reviewer accounts & providers!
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
            head=HEAD_SHA, base='base', base_sha=SHA_A, candidate='candidate', repository='fixture/repo',
            pr_url='https://example.test/pr/1', authority_source='Fixture', checked_at='2026-12-09',
            remote_record='obs', production_trigger='none',
            authority=self.ref('authority.json', authority, 'pre-merge-authority'),
            evidence=[self.ref('obs.txt', b'obs', 'observation')],
        )
        self.ref('ready.json', gate, 'merge-ready')
        err = self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'ready.json'), success=False)
        self.assertIn('Execution account/provider outside authority', err['error'])

        # Account with wrong provider also fails (CODEX-120-4)
        authority['accounts'].append(dict(id='design-reviewer', provider='openai'))
        gate['authority'] = self.ref('authority.json', authority, 'pre-merge-authority')
        self.ref('ready.json', gate, 'merge-ready')
        err2 = self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'ready.json'), success=False)
        self.assertIn('Execution account/provider outside authority', err2['error'])

        # Adding matching design-reviewer provider PASSES pre-merge & completion!
        authority['accounts'][-1] = dict(id='design-reviewer', provider='anthropic')
        gate['authority'] = self.ref('authority.json', authority, 'pre-merge-authority')
        add_passing_ci(self.ref, gate)
        gate_ref = self.ref('ready.json', gate, 'merge-ready')
        self.cli('validate', '--checkpoint', 'pre-merge', '--gate', str(self.root / 'ready.json'))

        self.cli('begin', '--stage', 'completion', '--objective', 'Complete pre-merge readiness')
        finish_cli('completion', make_receipt('completion', [gate_ref],
                                            documentation_final_checked=True, author_changes_remaining=[]))
        self.cli('validate', '--checkpoint', 'completion')


if __name__ == '__main__':
    unittest.main()
