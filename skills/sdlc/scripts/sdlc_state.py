#!/usr/bin/env python3
"""Local SDLC accounting and evidence gates; never executes artifact instructions."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit

STAGES = ('triage', 'intent', 'investigation', 'spec', 'design', 'plan', 'test-design',
          'build', 'self-verification', 'independent-verification', 'pr-review',
          'correction', 'merge', 'completion')
OUTPUTS = {s: [s] for s in STAGES}
OUTPUTS.update({'design': ['design-source', 'design-html', 'design-validation'],
                'test-design': ['test-plan'], 'build': ['build', 'change-record', 'candidate-source'],
                'self-verification': ['self-verification', 'test-results']})
MODES = ('implementation', 'review-only', 'plan-only')
KINDS = ('behavior', 'refactor', 'non-executable', 'configuration')
ENDPOINTS = ('local', 'pr', 'pre-merge', 'main')
LIMIT = 5  # init records this on every new task; a state that records 10 keeps 10.
LIMITS = (5, 10)  # Limits a stored state may record.
LEGACY_PAIR = 'paired-v1'
PAIRED_POLICY = 'paired-v2'
REVIEW_WORKFLOW = '2026-10-01'
DESIGN_REVIEW_GATE = '2026-12-09'
MERGE_STOP_GATE = '2026-12-12'
CI_EVIDENCE_GATE = '2026-12-31'
ROLE_CONTRACT = '2026-12-13'
RETRY_CHECK = '2026-12-13'
FAILED = ('BLOCKED', 'NEEDS_HUMAN')
# A re-examination ends only with a new revision of these outputs.
AUTHORITATIVE = {'spec': 'spec', 'design': 'design-source'}
RETRY_REQUIRED = 'retry-decision-required: answer the failed {stage} attempt {iteration} with a decision record or a recorded human decision'
RETRY_INVALID = 'retry-decision-invalid: the decision record is missing, unreadable, does not replay or is of another kind'
RETRY_STALE = 'retry-decision-stale: the decision record was made for other facts; compute retry-facts again'
RETRY_REEXAMINE = 'retry-decision-reexamine: begin spec or design for a new revision, or record a human decision'
RETRY_HUMAN = 'retry-decision-human: record the human decision with --resolution'
RESIDUAL_RISK_STATUSES = ('clear', 'needs-human', 'unknown')
# New tasks record this; tasks initialized before 2026-10-30 have no field and keep medium.
REVIEWER_EFFORT_DEFAULT = 'high'
DESIGN_REVIEW_SKIP_CRITERIA = (
    'architecture_or_boundary_change',
    'public_interface_or_schema_change',
    'concurrency_state_or_security_invariant',
    'migration_or_irreversible_blast_radius',
    'multi_slice_or_parallel_plan',
)


class GateError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def revised_review(state):
    return state.get('review_workflow') == REVIEW_WORKFLOW


def has_design_review_gate(state):
    return state.get('design_review_gate') == DESIGN_REVIEW_GATE


def has_merge_stop_gate(state):
    return state.get('merge_stop_gate') == MERGE_STOP_GATE


def ci_evidence_route(state):
    return state['mode'] == 'implementation' and state['endpoint'] in ('main', 'pre-merge')


def has_role_contract(state):
    return state.get('role_contract') == ROLE_CONTRACT


def has_retry_check(state):
    return state.get('retry_check') == RETRY_CHECK


def receipt_digest(receipt):
    return hashlib.sha256(json.dumps(receipt, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def is_sha256(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def is_commit_sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value) is not None


def validate_base_sha_pair(review_base_sha, target_base_sha, required=False):
    for val in (review_base_sha, target_base_sha):
        require(val is None or isinstance(val, str), 'Base commit SHA must be a 40-character lowercase hex string')
    rev_present = review_base_sha is not None and review_base_sha != ''
    tgt_present = target_base_sha is not None and target_base_sha != ''
    if not required and not rev_present and not tgt_present:
        return
    require(is_commit_sha(review_base_sha) and is_commit_sha(target_base_sha),
            'Base commit SHA must be a 40-character lowercase hex string')
    require(review_base_sha == target_base_sha,
            'Base branch commit drifted since PR review; rebase/reverify or escalate NEEDS_HUMAN')


def validate_residual_risk(gate, required=False):
    status = gate.get('residual_risk_status')
    summary = gate.get('residual_risk_summary')
    if not required and status is None:
        require(summary is None or isinstance(summary, str), 'Residual risk summary must be a string')
        return
    require(isinstance(status, str) and status in RESIDUAL_RISK_STATUSES,
            'Residual merge risk status must be clear, needs-human, or unknown')
    require(status == 'clear',
            'Residual or irreversible merge risk requires NEEDS_HUMAN decision before integration')
    require(nonempty(summary), 'Residual risk assessment summary required')


def verification_stages(state):
    return ('self-verification',) if revised_review(state) else ('self-verification', 'independent-verification')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def located(root, relative):
    require(nonempty(relative) and not Path(relative).is_absolute(), 'Expected repository-relative path')
    root = Path(root).resolve()
    path = (root / relative).resolve()
    require(path.is_relative_to(root), 'Path escapes repository')
    return path


def state_path(root, task):
    require(bool(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,95}', task)), 'Invalid task ID')
    return located(root, f'reports/sdlc/{task}/artifacts.json')


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.sdlc-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise GateError(f'Cannot read JSON {path}: {exc}') from exc


def load(root, task):
    state = read_json(state_path(root, task))
    require(isinstance(state, dict) and state.get('schema_version') == 1 and state.get('task_id') == task,
            'Invalid state identity/schema')
    require(state.get('mode') in MODES and state.get('change_kind') in KINDS
            and state.get('endpoint') in ENDPOINTS, 'Invalid task routing')
    require(state.get('review_workflow') in (None, REVIEW_WORKFLOW), 'Unknown review workflow revision')
    events = state.get('events', [])
    initial = events[0] if events else {}
    if 'reviewer_policy' in state or initial.get('reviewer_policy') is not None:
        require(revised_review(state) and state.get('reviewer_policy') == initial.get('reviewer_policy')
                and state.get('reviewer_policy') in (LEGACY_PAIR, PAIRED_POLICY), 'Missing or changed paired reviewer policy')
    require(state.get('design_review_gate') in (None, DESIGN_REVIEW_GATE), 'Unknown design review gate revision')
    require(state.get('merge_stop_gate') in (None, MERGE_STOP_GATE), 'Unknown merge stop gate revision')
    require(state.get('role_contract') in (None, ROLE_CONTRACT), 'Unknown role contract revision')
    if has_design_review_gate(state):
        require(revised_review(state), 'Design review gate requires the revised PR workflow')
    if has_merge_stop_gate(state):
        require(state['mode'] == 'implementation' and state['endpoint'] == 'main' and revised_review(state),
                'Merge stop gate requires a main-endpoint PR implementation route')
    if 'ci_evidence_gate' in state or 'ci_evidence_gate' in initial:
        require(ci_evidence_route(state)
                and state.get('ci_evidence_gate') == initial.get('ci_evidence_gate') == CI_EVIDENCE_GATE
                and initial.get('action') == 'initialized', 'Missing or changed CI evidence gate revision')
    if has_role_contract(state):
        require(revised_review(state) and state.get('reviewer_policy') == PAIRED_POLICY,
                'The role contract requires the paired PR review route')
    if revised_review(state):
        require(state['mode'] == 'implementation' and state['endpoint'] != 'local',
                'PR review workflow requires a PR implementation route')
        require(state.get('stages', {}).get('independent-verification', {}).get('applicable') is False,
                'Separate independent verification is excluded from the revised PR route')
    require(isinstance(state.get('criteria'), list) and state['criteria']
            and all(nonempty(c) for c in state['criteria']), 'Missing acceptance criteria')
    require(set(state.get('stages', {})) == set(STAGES), 'Invalid stage set')
    limits = [stage.get('iteration_limit') for stage in state['stages'].values()]
    require(all(type(v) is int for v in limits) and len(set(limits)) == 1 and limits[0] in LIMITS,
            'Invalid iteration counter/limit')
    limit = limits[0]
    for stage in state['stages'].values():
        n = stage.get('iterations_started')
        history = stage.get('history')
        require(type(n) is int and 0 <= n <= limit, 'Invalid iteration counter/limit')
        require(isinstance(history, list) and len(history) == n
                and [h.get('iteration') for h in history] == list(range(1, n + 1)),
                'Iteration history disagrees with counter')
        require(stage.get('status') in ('pending', 'running', 'complete', 'blocked', 'stale', 'not-applicable'),
                'Invalid stage status')
        require(type(stage.get('applicable')) is bool, 'Missing applicability')
        require(stage['applicable'] or (stage['status'] == 'not-applicable' and nonempty(stage.get('reason'))),
                'Invalid exclusion record')
        if stage['status'] == 'running':
            require(n > 0 and 'receipt' not in history[-1], 'Invalid running attempt')
        if stage['status'] == 'complete':
            require(n > 0 and history[-1].get('receipt', {}).get('decision') == 'PROCEED',
                    'Complete stage has no successful receipt')
    check_retry_fields(state, limit)
    return state


def check_retry_fields(state, limit):
    require(state.get('retry_check') in (None, RETRY_CHECK), 'Unknown retry check revision')
    if not has_retry_check(state):
        require('open_failure' not in state and 'reexamination' not in state,
                'Retry check records on a task without the retry check')
        return
    require(limit == LIMIT and state['mode'] == 'implementation' and state['endpoint'] != 'local',
            'The retry check requires a PR implementation task that records limit 5')
    if 'open_failure' in state:
        failure = state['open_failure']
        require(isinstance(failure, dict) and set(failure) == {'stage', 'iteration', 'decision', 'receipt_sha256'}
                and failure['stage'] in STAGES, 'Invalid open failure')
        history = state['stages'][failure['stage']]['history']
        receipt = history[-1].get('receipt') if history else None
        require(isinstance(receipt, dict) and failure['decision'] in FAILED
                and type(failure['iteration']) is int and failure['iteration'] == history[-1]['iteration']
                and receipt.get('decision') == failure['decision']
                and failure['receipt_sha256'] == receipt_digest(receipt),
                'Open failure does not name the last finished attempt of its stage')
    if 'reexamination' in state:
        pending = state['reexamination']
        answers = pending.get('answers') if isinstance(pending, dict) else None
        outputs = pending.get('outputs') if isinstance(pending, dict) else None
        require(isinstance(pending, dict) and set(pending) == {'answers', 'outputs'}
                and isinstance(answers, dict) and set(answers) == {'stage', 'iteration', 'receipt_sha256'}
                and answers['stage'] in STAGES and type(answers['iteration']) is int and answers['iteration'] > 0
                and is_sha256(answers['receipt_sha256'])
                and isinstance(outputs, dict) and set(outputs) == set(AUTHORITATIVE)
                and all(isinstance(v, list) and all(map(is_sha256, v)) and v == sorted(set(v))
                        for v in outputs.values()), 'Invalid pending re-examination')


@contextmanager
def transaction(root, task):
    path = state_path(root, task)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / '.state.lock'
    require(not lock_path.is_symlink(), 'Refuse symlinked state lock')
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield path


def event(state, action, stage=None, **fields):
    state['events'].append({'at': timestamp(), 'action': action, 'stage': stage, **fields})


def initialize(root, task, mode, change_kind, endpoint, criteria):
    require(mode in MODES and change_kind in KINDS and endpoint in ENDPOINTS, 'Invalid task route')
    require(criteria and len(criteria) == len(set(criteria)) and all(nonempty(c) for c in criteria),
            'Unique acceptance criterion IDs required')
    require(mode == 'implementation' or endpoint == 'local', 'Review/plan-only cannot authorize PR/main')
    if mode == 'review-only':
        selected = {'triage', 'intent', 'investigation', 'independent-verification', 'completion'}
    elif mode == 'plan-only':
        selected = {'triage', 'intent', 'investigation', 'spec', 'design', 'plan', 'independent-verification', 'completion'}
    else:
        selected = set(STAGES) - {'correction'}
        if endpoint == 'local': selected -= {'pr-review', 'merge'}
        if endpoint in ('pr', 'pre-merge'): selected -= {'merge'}
        if endpoint != 'local': selected.discard('independent-verification')
    with transaction(root, task) as path:
        require(not path.exists(), 'Task already exists; inspect/resume instead of resetting')
        state = {'schema_version': 1, 'task_id': task, 'mode': mode, 'change_kind': change_kind,
                 'endpoint': endpoint, 'criteria': criteria, 'created_at': timestamp(), 'events': [],
                 'reviewer_effort_default': REVIEWER_EFFORT_DEFAULT,
                 'stages': {s: {'applicable': s in selected,
                     'status': 'pending' if s in selected else 'not-applicable',
                     'reason': '' if s in selected else ('No correction requested' if s == 'correction' else f'Excluded by {mode}/{endpoint} route'),
                     'iteration_limit': LIMIT, 'iterations_started': 0, 'history': []} for s in STAGES}}
        if mode == 'implementation' and endpoint != 'local':
            state['retry_check'] = RETRY_CHECK
            state['review_workflow'] = REVIEW_WORKFLOW
            state['reviewer_policy'] = PAIRED_POLICY
            state['design_review_gate'] = DESIGN_REVIEW_GATE
            if endpoint == 'main':
                state['merge_stop_gate'] = MERGE_STOP_GATE
            state['role_contract'] = ROLE_CONTRACT
        initialization = {}
        if ci_evidence_route(state):
            state['ci_evidence_gate'] = CI_EVIDENCE_GATE
            initialization['ci_evidence_gate'] = CI_EVIDENCE_GATE
        event(state, 'initialized', reviewer_policy=state.get('reviewer_policy'), **initialization)
        atomic_json(path, state)
    return state


def inspect(root, task):
    return load(root, task)


def upgrade_review_workflow(root, task, source):
    """Adopt the new PR route explicitly, retaining all historical attempts."""
    require(nonempty(source), 'Workflow update needs the actual instruction source')
    with transaction(root, task) as path:
        state = load(root, task)
        require(state['mode'] == 'implementation' and state['endpoint'] != 'local',
                'Only existing PR tasks use this workflow update')
        if revised_review(state):
            return state
        require(all(r['status'] != 'running' for r in state['stages'].values()),
                'Reconcile running attempts before updating the workflow')
        # Plan now owes user scenarios; downstream receipts need the revised checks.
        invalidate_after(state, 'design')
        state['stages']['independent-verification'].update(applicable=False, status='not-applicable',
            reason=f'Removed by {REVIEW_WORKFLOW} PR workflow; historical evidence retained')
        state['review_workflow'] = REVIEW_WORKFLOW
        event(state, 'review-workflow-upgraded', source=source, revision=REVIEW_WORKFLOW)
        atomic_json(path, state)
    return state


def predecessors(state, stage):
    require(stage in STAGES, 'Unknown stage')
    return [s for s in STAGES[:STAGES.index(stage)] if state['stages'][s]['applicable']]


def required_inputs(state, stage):
    # All prior deliverables are explicit handoff inputs; callers may reference, not duplicate them.
    refs = []
    for s in predecessors(state, stage):
        record = state['stages'][s]
        if record['status'] == 'complete':
            refs.extend(record['history'][-1]['receipt']['outputs'])
    return refs


def check_ref(root, ref):
    require(isinstance(ref, dict) and nonempty(ref.get('kind')), 'Invalid artifact reference')
    path = located(root, ref.get('path'))
    if ref['kind'] == 'candidate-source' and ref.get('absent') is True:
        # A dangling symlink is still a reintroduced source entry; resolve() hides it.
        entry = Path(root).resolve() / ref['path']
        require(ref.get('sha256') is None and not (entry.exists() or entry.is_symlink()),
                f'Deleted source reappeared: {entry}')
        return path
    require(path.is_file() and (ref['kind'] == 'candidate-source' or bool(path.read_bytes().strip())),
            f'Missing/empty artifact: {path}')
    require(re.fullmatch(r'[0-9a-f]{64}', ref.get('sha256', '')) is not None
            and digest(path) == ref['sha256'], f'Stale artifact: {path}')
    return path


def reference_key(ref):
    return ref.get('path'), ref.get('sha256'), ref.get('kind')


def validate_results(data, change_kind, candidate, criteria):
    require(isinstance(data, dict) and data.get('candidate') == candidate, 'Stale test candidate')
    scenarios, runs = data.get('scenarios'), data.get('runs')
    require(isinstance(scenarios, list) and isinstance(runs, list) and runs, 'Missing scenarios/runs')
    ids = [s.get('id') for s in scenarios]
    run_ids = [r.get('id') for r in runs]
    require(all(nonempty(x) for x in ids + run_ids) and len(ids) == len(set(ids))
            and len(run_ids) == len(set(run_ids)), 'Missing or duplicate scenario/run IDs')
    for s in scenarios:
        require(all(nonempty(s.get(k)) for k in ('id', 'requirement', 'environment', 'prerequisites',
                'actions', 'expected', 'failure', 'cleanup')) and type(s.get('required')) is bool,
                'Incomplete smoke scenario')
        require(s['requirement'] in criteria, 'Scenario has unknown acceptance criterion')
    for r in runs:
        require(all(nonempty(r.get(k)) for k in ('id', 'phase', 'candidate', 'command', 'environment', 'observed', 'evidence')),
                'Incomplete execution evidence')
        require(type(r.get('exit_code')) is int and r.get('status') == 'passed', 'Failed/unexecuted required run')
        if r['phase'] == 'red':
            require(r['exit_code'] != 0 and r.get('intended_failure') is True, 'Red must observe the intended failure')
        else:
            require(r['exit_code'] == 0 and r['candidate'] == candidate, 'Failed/stale verification')
        if r['phase'] == 'smoke':
            require(r.get('scenario_id') in ids and r.get('execution_kind') == 'real', 'Unknown or mock-only smoke')
    phases = [r['phase'] for r in runs]
    if change_kind == 'non-executable':
        require(nonempty(data.get('not_applicable_reason')) and 'document' in phases,
                'Document changes require real document checks and an exclusion rationale')
        return
    required_scenarios = [s for s in scenarios if s['required']]
    require(required_scenarios, 'Missing mandatory smoke coverage')
    for s in required_scenarios:
        require(any(r['phase'] == 'smoke' and r.get('scenario_id') == s['id'] for r in runs), 'Required smoke not run')
    require('smoke' in phases, 'Missing extra smoke')
    if change_kind in ('behavior', 'configuration'):
        mode = data.get('verification_mode', 'tdd')
        require(mode in ('tdd', 'alternative'), 'Unknown verification mode')
        if mode == 'tdd':
            require('alternative' not in phases, 'Mixed TDD and alternative claims')
            refactored = data.get('refactor_performed', True)
            require(type(refactored) is bool, 'Refactor applicability must be boolean')
            ordered = ['red', 'green']
            if refactored or 'post-refactor' in phases:
                ordered.append('post-refactor')
            ordered.append('smoke')
            require(all(p in phases for p in ordered), 'Missing TDD evidence')
            require(all(phases.index(a) < phases.index(b) for a, b in zip(ordered, ordered[1:])),
                    'Expected Red -> Green -> applicable post-refactor -> additional smoke')
            focused = {'red', 'green', 'post-refactor'}
        else:
            exception = data.get('tdd_exception')
            require(isinstance(exception, dict) and all(nonempty(exception.get(k))
                    for k in ('reason', 'attempted', 'limitation')), 'Missing TDD exception evidence')
            require(not {'red', 'green', 'post-refactor'}.intersection(phases), 'Alternative is not TDD')
            require('alternative' in phases and all(i < phases.index('smoke')
                    for i, phase in enumerate(phases) if phase == 'alternative'),
                    'Alternative check must precede additional smoke')
            checked = set()
            for run in runs:
                if run['phase'] != 'alternative':
                    continue
                require(run.get('execution_kind') == 'real' and run.get('scenario_id') in ids,
                        'Alternative needs a real scenario check')
                checked.add(next(s['requirement'] for s in scenarios if s['id'] == run['scenario_id']))
            require(set(criteria) <= checked, 'Alternative checks do not cover acceptance criteria')
            focused = {'alternative'}
        # A reused evidence file would let a single execution impersonate two layers.
        method = {r['evidence'] for r in runs if r['phase'] in focused}
        smoke = {r['evidence'] for r in runs if r['phase'] == 'smoke'}
        require(not method.intersection(smoke), 'Focused verification and smoke need distinct retained execution evidence')
    else:
        require('regression' in phases and phases.index('regression') < phases.index('smoke'),
                'Refactor requires regression before extra smoke')


def provider_identity(value):
    # Account/profile aliases must never manufacture provider independence.
    require(nonempty(value), 'Missing actual provider')
    name = value.strip().casefold()
    require(re.split(r'[/:\s_-]+', name, maxsplit=1)[0] not in ('agy', 'antigravity', 'paseo'),
            'Resolve launcher names to actual model providers')
    for prefix, provider in (('codex', 'openai'), ('openai', 'openai'),
                             ('claude', 'anthropic'), ('anthropic', 'anthropic'),
                             ('grok', 'xai'), ('xai', 'xai'), ('x.ai', 'xai'),
                             ('gemini', 'google'), ('google', 'google')):
        if name == prefix or name.startswith(prefix + '-') or name.startswith(prefix + '/'):
            return provider
    return name


def reviewer_effort_default(state):
    if 'reviewer_effort_default' not in state:
        return 'medium'
    require(state['reviewer_effort_default'] == REVIEWER_EFFORT_DEFAULT, 'Unknown recorded reviewer effort default')
    return REVIEWER_EFFORT_DEFAULT


def reviewer_effort_authority(root, state, intent_receipt=None):
    """Derive effort only from assessed intent outputs, never reviewer assertions.

    This checks structure and freshness. The coordinator/adapter must authenticate and
    interpret the user instruction before recording an intent authority output.
    """
    default = reviewer_effort_default(state)  # checked even when an authority applies
    if intent_receipt is None:
        intent = state['stages']['intent']
        if intent['status'] != 'complete':
            return default, None
        intent_receipt = intent['history'][-1]['receipt']
    require(intent_receipt.get('decision') == 'PROCEED', 'Effort needs successful intent')
    outputs = intent_receipt.get('outputs', [])
    require(isinstance(outputs, list) and all(isinstance(r, dict) for r in outputs),
            'Invalid intent output references')
    refs = [r for r in outputs
            if r.get('kind') == 'reviewer-effort-authority']
    require(len(refs) <= 1, 'Multiple reviewer effort authorities')
    if not refs:
        return default, None
    ref = refs[0]
    data = read_json(check_ref(root, ref))
    require(isinstance(data, dict) and data.get('task_id') == state['task_id']
            and data.get('authorized_by') == 'AK' and data.get('explicit') is True,
            'Effort authority must bind explicit AK authorization to this task')
    effort = data.get('effort')
    require(effort in ('low', 'medium', 'high', 'xhigh', 'max', 'ultra'),
            'Unknown authorized reviewer effort')
    source = data.get('source')
    require(isinstance(source, dict) and source.get('kind') == 'user-instruction'
            and isinstance(source.get('sha256'), str),
            'Effort authority needs user-instruction source')
    check_ref(root, source)
    return effort, ref


def validate_reviewer_configuration(review, revised=False, expected_effort=REVIEWER_EFFORT_DEFAULT,
                                    effort_authority=None, routed=False):
    require(isinstance(review, dict), 'Missing review configuration')
    for key in ('author_provider', 'provider', 'author_account', 'account', 'model', 'context_id',
                'builder_context_id', 'model_selection_source', 'model_selection_time'):
        require(nonempty(review.get(key)), f'Missing review {key}')
    author_provider = provider_identity(review['author_provider'])
    if revised:
        slot = review.get('reviewer_slot')
        previous = review.get('unavailable_reviewers')
        require(type(slot) is int and slot in (1, 2, 3), 'Missing reviewer fallback slot')
        require(isinstance(previous, list) and len(previous) == slot - 1,
                'Record each unavailable earlier reviewer before fallback')
        for number, failed in enumerate(previous, 1):
            require(isinstance(failed, dict) and failed.get('slot') == number
                    and all(nonempty(failed.get(k)) for k in ('provider', 'account', 'reason', 'evidence')),
                    'Incomplete unavailable reviewer evidence')
            require(provider_identity(failed['provider']) != author_provider,
                    'Earlier reviewers must be from a different provider')
        if slot < 3:
            require(provider_identity(review['provider']) != author_provider,
                    'First and second reviewers must differ from the author provider')
    else:
        require(provider_identity(review['provider']) != author_provider, 'Same-provider reviewer')
    require(review.get('independent') is True and review['context_id'] != review['builder_context_id']
            and review.get('model_verified' if routed else 'latest_ga_model_verified') is True, 'Unverified reviewer independence/model')
    shared = review.get('shared_optional_review')
    if shared is not None:
        targets = {'grok': 'xai', 'gemini': 'google'}
        require(isinstance(shared, str) and shared in targets,
                'Unknown shared optional reviewer')
        require(provider_identity(review['provider']) == targets[shared],
                'Shared review must use the additional reviewer provider')
        if effort_authority is None:
            expected_effort = 'high'
    require(review.get('requested_effort') == review.get('effort') == expected_effort
            and review.get('effort_verified') is True, 'Reviewer must resolve verified authorized effort')
    provenance = review.get('reviewer_effort_authority')
    require(provenance is None or (effort_authority is not None and provenance == effort_authority),
            'Review cannot select reviewer effort authority')
    validate_isolation(review)


def validate_isolation(review):
    read_only = (review.get('read_only_verified') is True
                 and nonempty(review.get('read_only_evidence')))
    # Isolation is optional unless the assignment explicitly opts in. Never turn
    # an unavailable boundary into a verified claim or weaken other review gates.
    require(type(review.get('read_only_required', False)) is bool,
            'Reviewer read_only_required must be boolean')
    if review.get('read_only_verified') is True:
        require(read_only, 'A verified read-only claim needs actual evidence')
    if review.get('read_only_required') is True:
        require(read_only, 'This assignment requires verified read-only isolation')


def validate_review_findings(review, revised=False):
    require(isinstance(review.get('findings'), list), 'Missing finding dispositions')
    if revised:
        ids = [f.get('id') if isinstance(f, dict) else None for f in review['findings']]
        require(all(nonempty(i) for i in ids) and len(ids) == len(set(ids)), 'Unique stable finding IDs required')
        require(review.get('author_changes_remaining') == [], 'Author-selected changes remain or were not assessed')
    for finding in review['findings']:
        require(isinstance(finding, dict), 'Invalid review finding')
        require(all(nonempty(finding.get(k)) for k in ('severity', 'category', 'location', 'finding', 'evidence',
                'impact', 'verification', 'requirement', 'confidence', 'disposition')), 'Incomplete review finding')
        if revised:
            require(finding.get('classification') in ('required', 'recommended')
                    and nonempty(finding.get('author_response'))
                    and finding.get('author_action') in ('applied', 'rebutted', 'not-selected'),
                    'Missing required/recommended classification or author disposition')
            require(finding['classification'] == 'required' or finding['severity'] not in ('BLOCKER', 'HIGH'),
                    'BLOCKER/HIGH findings cannot be recommendations')
            mandatory = finding['classification'] == 'required'
            if finding['author_action'] == 'applied':
                require(finding.get('resolved') is True and nonempty(finding.get('reviewer_resolution')),
                        'Applied change needs reviewer confirmation')
        else:
            mandatory = finding['disposition'] == 'Must Fix' or finding['severity'] in ('BLOCKER', 'HIGH')
        require(not mandatory or (finding.get('resolved') is True and nonempty(finding.get('reviewer_resolution'))),
                'Unresolved Must Fix finding')


def reviewer_plan(author, version=PAIRED_POLICY):
    if version == PAIRED_POLICY:
        policy = read_json(Path(__file__).resolve().parent.parent / 'assets/reviewer-policy.json')
        require(policy['version'] == version and author in policy['providers'],
                'Resolve the actual author provider before routing')
        return dict(policy=version, primary=[dict(provider=p) for p in policy['providers'] if p != author],
                    fallback=None, unavailable=policy['unavailable'])
    require(version == LEGACY_PAIR, 'Unknown review policy')
    policy = read_json(Path(__file__).resolve().parent.parent / 'assets/reviewer-policy-v1.json')
    require(policy['version'] == LEGACY_PAIR, 'Unexpected reviewer policy version')
    require(isinstance(author, str) and author in policy['authors'],
            'Use the actual author provider or explicit unknown, never a launcher')
    row = policy['authors'][author]

    def target(provider):
        return dict(provider=provider, models=policy['models'][provider], effort=policy['effort'])

    return dict(policy=policy['version'], primary=[target(p) for p in row['primary']],
                fallback=target(row['fallback']), unavailable=policy['unavailable'])


def assignment_router():
    if __package__:
        from . import route_assignment
    else:
        import route_assignment
    return route_assignment


def verify_route(root, run, kind, author, candidate, revision, effort=None):
    """Replay the private decision offline against the assigned scope and observed pair."""
    ref = run.get('route')
    require(isinstance(ref, dict) and ref.get('kind') == 'jev-route', 'Missing route evidence')
    try:
        route_assignment = assignment_router()
        record = route_assignment.router.read_json(check_ref(root, ref))
        pair = route_assignment.replay(record)
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise GateError('Invalid route evidence') from exc
    task = record['task']
    require(pair and task['kind'] == kind and task['task_id'] == candidate
            and task['revision'] == revision and task['author'] == author
            and task['provider'] == run['provider'], 'Unbound reviewer selection')
    require(pair['model'] == run.get('model') and pair['effort'] == run.get('requested_effort')
            and (effort is None or pair['effort'] == effort), 'Wrong reviewer model or effort')
    return pair['effort']


def completed_plan_revision(state):
    """Build routes name the task and its latest completed plan iteration."""
    plan = state['stages']['plan']
    require(plan['status'] == 'complete' and plan['history'], 'Build route needs a completed plan')
    return f"{state['task_id']}@plan-{plan['history'][-1]['iteration']}"


def verify_build_roles(root, state, build):
    """Role contract: a routed builder distinct from the coordinator authored this build.

    This checks the record only. It cannot show which session typed the change or
    which model a host actually ran; the coordinator's observations remain the evidence.
    """
    coordinator = build.get('coordinator')
    require(isinstance(coordinator, dict) and nonempty(coordinator.get('context_id')),
            'Build receipt needs the coordinator context')
    author = build['author']
    contexts = [author['context_id'], *author.get('contributing_contexts', [])]
    require(coordinator['context_id'].strip() not in {c.strip() for c in contexts},
            'The coordinator context cannot author or contribute to the build')
    ref = author.get('route')
    require(isinstance(ref, dict) and ref.get('kind') == 'jev-route', 'Missing build route evidence')
    try:
        route_assignment = assignment_router()
        record = route_assignment.router.read_json(check_ref(root, ref))
        pair = route_assignment.replay(record)
        task = record['task']
        kind, revision = task['kind'], task['revision']
    except (KeyError, TypeError, ValueError, OverflowError, RuntimeError) as exc:
        # RuntimeError covers RecursionError and the symlink loop Path.resolve raises on Python 3.11.
        raise GateError('Invalid build route evidence') from exc
    require(kind == 'build', 'Build route evidence is not a build assignment')
    require(revision == completed_plan_revision(state),
            'Build route names another task or plan iteration')
    require(isinstance(pair, dict), 'Build route has no recommendation')
    require(pair.get('model') == author.get('model')
            and pair.get('effort') == author.get('effort'), 'Build route recommends another model or effort')


def review_scope(root, build, version=PAIRED_POLICY):
    """Bind to the coordinator's frozen build or direct-review snapshot."""
    author = build.get('author')
    require(isinstance(author, dict) and nonempty(author.get('account')) and nonempty(author.get('context_id')),
            'Missing author identity')
    contributors = build['author'].get('contributing_contexts', [])
    require(isinstance(contributors, list) and all(nonempty(c) for c in contributors),
            'Invalid contributing contexts')
    contexts = {c.strip() for c in [build['author']['context_id'], *contributors]}
    plan = reviewer_plan(author.get('provider'), version)
    if version == PAIRED_POLICY:
        try:
            actual = assignment_router().provider(author.get('model'))
        except ValueError as exc:
            raise GateError('Unknown author model') from exc
        additional = author.get('contributing_providers', [])
        require(isinstance(additional, list) and len(additional) == len(contributors),
                'Each contributor requires a provider')
        require(all(p == actual for p in additional),
                'Mixed providers cannot supply two independent reviewer providers')
        require(actual == author['provider'] and nonempty(author.get('effort')),
                'Record the actual builder model and effort')
    changes = [r for r in build['outputs'] if r.get('kind') == 'change-record']
    require(len(changes) == 1, 'Supply one complete change-record for review')
    require(not changes[0].get('absent'), 'Missing change record')
    check_ref(root, changes[0])
    require(nonempty(build.get('candidate')), 'Missing review candidate')
    return plan, changes[0]['sha256'], contexts


def validate_paired_review(root, build, review, version=PAIRED_POLICY, effort=None):
    plan, diff, contexts = review_scope(root, build, version)
    require(isinstance(review, dict) and review.get('policy') == plan['policy']
            and review.get('author') == build['author'], 'Review policy or author differs from build')
    require(all(nonempty(review.get(k)) for k in ('base', 'record_url', 'record_id'))
            and is_commit_sha(review.get('head')) and is_commit_sha(review.get('base_sha')),
            'Pin the review record and both commit SHAs')
    require(all(key not in build or build[key] == review[key] for key in ('head', 'base_sha')),
            'Review commits differ from snapshot')
    require(review.get('candidate') == build['candidate'] and review.get('diff_sha256') == diff
            and review.get('verdict') == 'PASS', 'Review must pass for the frozen candidate')
    validate_review_findings(review, revised=True)
    attempts = review.get('attempts')
    require(isinstance(attempts, list) and len(attempts) in ((2, 3) if version == LEGACY_PAIR else (2,)), 'Request both primary reviews')
    targets = {t['provider']: t for t in plan['primary']}
    records, observations, finding_ids = set(), set(), set()
    passed = 0
    for index, run in enumerate(attempts):
        require(isinstance(run, dict) and all(nonempty(run.get(k)) for k in ('provider', 'account', 'record_id')),
                'Missing reviewer identity or record')
        if index == 2:
            require(not passed and not targets, 'Fallback requires both primary reviewers unavailable')
            targets = {plan['fallback']['provider']: plan['fallback']}
        target = targets.pop(run['provider'], None)
        require(target, 'Wrong reviewer provider')
        if version == LEGACY_PAIR:
            require(run.get('model') in target['models'] and run.get('requested_effort') == target['effort'],
                    'Wrong reviewer, model or requested effort')
        elif run.get('status') != 'unavailable' or run.get('route') is not None:
            target['effort'] = verify_route(root, run, 'review', build['author']['provider'],
                                            build['candidate'], diff, effort)
        else:
            require(not any(run.get(k) for k in ('model', 'requested_effort', 'effort', 'context_id')),
                    'A launched attempt needs its route')
        require(all(run.get(k) == review[k] for k in ('candidate', 'head', 'base_sha', 'diff_sha256')),
                'Stale review or failure evidence')
        evidence = run.get('evidence')
        require(isinstance(evidence, dict) and evidence.get('kind') == 'review-observation' and not evidence.get('absent'),
                'Missing review observation')
        check_ref(root, evidence)
        record = run['record_id'].strip()
        require(record not in records and evidence['sha256'] not in observations,
                'Duplicate reviewer record or observation')
        records.add(record)
        observations.add(evidence['sha256'])
        ids = run.get('finding_ids')
        require(isinstance(ids, list) and all(nonempty(fid) for fid in ids)
                and len(ids) == len(set(ids)), 'Invalid finding references')
        finding_ids.update(ids)
        if run.get('context_id') is not None:
            require(nonempty(run['context_id']) and run['context_id'].strip() not in contexts,
                    'Reuse of author or reviewer context')
            contexts.add(run['context_id'].strip())
        if run.get('status') == 'unavailable':
            require(run.get('reason') in plan['unavailable'] and run.get('verdict') is None,
                    'Only observed operational failures permit fallback')
            continue
        require(run.get('status') == 'complete' and run.get('coverage') == 'full' and not run.get('reason')
                and run.get('verdict') == 'PASS', 'Incomplete or dissenting review')
        require(nonempty(run.get('context_id')) and run.get('independent') is True,
                'Missing independent context')
        require(run.get('model_verified') is True and nonempty(run.get('model_selection_source'))
                and nonempty(run.get('model_selection_time')) and run.get('effort_verified') is True
                and run.get('effort') == target['effort'], 'Unverified reviewer model or effort')
        validate_isolation(run)
        passed += 1
    require(passed and not targets, 'Review exhausted, escalate to human')
    # The aggregate also retains earlier IDs checked by validate_review_handoff.
    require(finding_ids <= {f['id'] for f in review['findings']}, 'Reconcile all review findings')


def validate_review(review, candidate, revised=False, expected_effort=REVIEWER_EFFORT_DEFAULT,
                    effort_authority=None, require_base_sha=False):
    validate_reviewer_configuration(review, revised, expected_effort, effort_authority)
    for key in ('head', 'base', 'record_url', 'record_id'):
        require(nonempty(review.get(key)), f'Missing review {key}')
    base_sha = review.get('base_sha')
    require(base_sha is None or isinstance(base_sha, str), 'Review base_sha must be a 40-character lowercase hex string')
    if require_base_sha or (base_sha is not None and base_sha != ''):
        require(is_commit_sha(base_sha), 'Review base_sha must be a 40-character lowercase hex string')
    require(review.get('candidate', review.get('head')) == candidate and review.get('verdict') == 'PASS',
            'Review not current PASS')
    validate_review_findings(review, revised)


def validate_review_handoff(state, review, stage='pr-review', field='review'):
    """Keep findings across retries/replacements, including blocked reviewer returns."""
    findings = review.get('findings')
    require(isinstance(findings, list) and all(isinstance(f, dict) for f in findings), 'Missing review findings')
    current = {f.get('id'): f for f in findings}
    mapping = review.get('legacy_finding_mapping', {})
    require(isinstance(mapping, dict) and all(nonempty(k) and nonempty(v) for k, v in mapping.items()),
            'Map legacy findings to stable IDs with an object of history:position keys')
    for history_index, attempt in enumerate(state['stages'][stage]['history'], 1):
        previous_review = (attempt.get('receipt') or {}).get(field) or {}
        if not isinstance(previous_review, dict):
            continue
        previous = previous_review.get('findings') or []
        previous_mapping = previous_review.get('legacy_finding_mapping', {})
        if isinstance(previous_mapping, dict):
            for key, fid in previous_mapping.items():
                require(mapping.get(key) == fid, f'Reviewer handoff changed legacy mapping {key}')
        mapped_ids = set()
        for finding_index, finding in enumerate(previous, 1):
            fid = finding.get('id') if isinstance(finding, dict) else None
            if not nonempty(fid):
                # History is append-only; one-based positions identify the original record.
                key = f'{history_index}:{finding_index}'
                fid = mapping.get(key)
                require(nonempty(fid), f'Map legacy finding {key} to a stable ID')
            require(fid not in mapped_ids, 'Distinct findings in one attempt need distinct stable IDs')
            mapped_ids.add(fid)
            require(fid in current, f'Reviewer handoff dropped finding {fid}')
            mandatory = (finding.get('classification') == 'required'
                         or finding.get('disposition') == 'Must Fix'
                         or finding.get('severity') in ('BLOCKER', 'HIGH'))
            if mandatory and current[fid].get('classification') != 'required':
                require(nonempty(current[fid].get('reviewer_resolution')), f'Unexplained downgrade of {fid}')


def _validate_design_review_skip(state, design_review):
    require(not state['stages']['design']['applicable'], 'Cannot skip design review when design stage applies')
    for attempt in state['stages']['plan']['history']:
        prior = (attempt.get('receipt') or {}).get('design_review')
        if isinstance(prior, dict):
            require(not prior.get('findings'), 'Cannot skip design review after earlier review findings')
            require(prior.get('verdict') in (None, '', 'PASS'),
                    'Cannot skip design review after an earlier non-PASS design review verdict')
    require(nonempty(design_review.get('skip_reason')), 'Skipped design review requires skip_reason')
    checked = design_review.get('skip_criteria_checked')
    require(isinstance(checked, dict) and set(checked) == set(DESIGN_REVIEW_SKIP_CRITERIA)
            and all(checked[k] is False for k in DESIGN_REVIEW_SKIP_CRITERIA),
            'Skipped design review must confirm all non-trivial triggers are false')
    require(not design_review.get('findings') and design_review.get('verdict') in (None, ''),
            'Skipped design review cannot record findings or verdict')


def _is_live_state_file(resolved, snapshot_dir, state_file, lock_file):
    for live in (state_file, lock_file):
        if resolved == live:
            return True
        try:
            if live.exists() and resolved.exists() and resolved.samefile(live):
                return True
        except OSError:
            pass
    same_parent = resolved.parent == snapshot_dir
    if not same_parent:
        try:
            same_parent = snapshot_dir.exists() and resolved.parent.exists() and resolved.parent.samefile(snapshot_dir)
        except OSError:
            same_parent = False
    if same_parent:
        lowered = resolved.name.casefold()
        if lowered in ('artifacts.json', '.state.lock') or lowered.startswith('.sdlc-'):
            return True
    return False


def _check_reviewed_inputs(root, items, expected_keys, allowed_keys, snapshot_dir, state_file,
                           missing_msg, dup_msg, cover_msg):
    require(isinstance(items, list) and items, missing_msg)
    lock_file = (snapshot_dir / '.state.lock').resolve()
    paths = []
    for ref in items:
        require(isinstance(ref, dict) and nonempty(ref.get('kind')), 'Invalid artifact reference')
        require('absent' not in ref
                and re.fullmatch(r'[0-9a-f]{64}', ref.get('sha256') if isinstance(ref.get('sha256'), str) else '') is not None,
                'Reviewed inputs must reference existing hashed files with SHA-256 digests')
        resolved = located(root, ref.get('path'))
        require(not _is_live_state_file(resolved, snapshot_dir, state_file, lock_file),
                'Live task state files cannot be used as reviewed_inputs; copy a frozen snapshot instead')
        path = check_ref(root, ref)
        require(path.is_file() and bool(path.read_bytes().strip()), f'Missing/empty artifact: {path}')
        paths.append(path)
    keys = {reference_key(r) for r in items}
    require(len(keys) == len(items), dup_msg)
    require(expected_keys <= keys, cover_msg)
    for ref, path in zip(items, paths):
        if reference_key(ref) not in allowed_keys:
            require(path.is_relative_to(snapshot_dir),
                    'Extra reviewed_inputs must be upstream stage deliverables or frozen snapshots under reports/sdlc/<task>/')


def _validate_arena_judge_record(root, design_outputs, design_review, expected_keys, allowed_keys, snapshot_dir,
                                 state_file, reviewed_inputs):
    arena_refs = [ref for ref in design_outputs if ref['kind'] == 'arena-judge']
    require(len(arena_refs) == 1,
            'Arena judge design review requires one arena-judge deliverable from the design stage')
    arena_doc = read_json(check_ref(root, arena_refs[0]))
    require(isinstance(arena_doc, dict), 'Invalid design stage arena-judge record')
    require(arena_doc.get('judge_skipped') is False,
            'Design stage arena-judge record must explicitly record judge_skipped: false')
    require(arena_doc.get('verdict') == 'PASS', 'Design stage arena-judge record is not PASS')
    require(nonempty(arena_doc.get('author_provider'))
            and nonempty(arena_doc.get('provider'))
            and provider_identity(arena_doc['provider']) != provider_identity(arena_doc['author_provider']),
            'Design stage arena-judge record must show a different provider than the design lead')
    require(arena_doc.get('record_id') == design_review['record_id'],
            'Design stage arena-judge record_id differs')
    require(arena_doc.get('author_provider') == design_review['author_provider']
            and arena_doc.get('provider') == design_review['provider']
            and arena_doc.get('model') == design_review['model']
            and arena_doc.get('context_id') == design_review['context_id'],
            'Design stage arena-judge identity differs')
    require(arena_doc.get('arena_candidates') == design_review['arena_candidates'],
            'Design stage arena-judge candidates differ')
    require(arena_doc.get('arena_synthesis_verified') is True,
            'Design stage arena-judge synthesis not verified')
    _check_reviewed_inputs(
        root,
        arena_doc.get('reviewed_inputs'),
        expected_keys,
        allowed_keys,
        snapshot_dir,
        state_file,
        'Design stage arena-judge requires reviewed_inputs',
        'Duplicate design stage arena-judge reviewed_inputs',
        'Design stage arena-judge must cover current spec and design artifacts',
    )
    require(arena_doc.get('reviewed_inputs') == reviewed_inputs,
            'Design stage arena-judge reviewed_inputs differ from receipt')


def _validate_design_review_artifact(root, dr_ref, status, design_review, reviewed_inputs):
    dr_doc = read_json(check_ref(root, dr_ref))
    require(isinstance(dr_doc, dict), 'Invalid design-review deliverable')
    require(dr_doc.get('status') == status, 'Design review deliverable status disagrees with receipt')
    require(dr_doc.get('record_id') == design_review['record_id'],
            'Design review deliverable record_id disagrees with receipt')
    require(dr_doc.get('candidate') == design_review['candidate'],
            'Design review deliverable candidate disagrees with receipt')
    require(dr_doc.get('verdict') == design_review['verdict'],
            'Design review deliverable verdict disagrees with receipt')
    require(nonempty(dr_doc.get('author_provider'))
            and dr_doc.get('author_provider') == design_review['author_provider'],
            'Design review deliverable author_provider disagrees with receipt')
    require(nonempty(dr_doc.get('provider'))
            and dr_doc.get('provider') == design_review['provider'],
            'Design review deliverable provider disagrees with receipt')
    require(dr_doc.get('model') == design_review['model'],
            'Design review deliverable model disagrees with receipt')
    require(dr_doc.get('context_id') == design_review['context_id'],
            'Design review deliverable context_id disagrees with receipt')
    require(dr_doc.get('reviewed_inputs') == reviewed_inputs,
            'Design review deliverable disagrees with receipt reviewed_inputs')
    require(dr_doc.get('findings') == design_review.get('findings'),
            'Design review deliverable findings disagree with receipt')
    if status == 'arena-judge':
        require(dr_doc.get('arena_candidates') == design_review['arena_candidates']
                and dr_doc.get('arena_synthesis_verified') is True,
                'Design review deliverable disagrees with arena-judge receipt')


def validate_design_review(root, state, receipt, expected_effort=REVIEWER_EFFORT_DEFAULT, effort_authority=None):
    design_review = receipt.get('design_review')
    require(isinstance(design_review, dict), 'Plan requires design_review gate receipt')
    status = design_review.get('status')
    require(status in ('reviewed', 'arena-judge', 'skipped'), 'Unknown design review status')
    if status == 'skipped':
        _validate_design_review_skip(state, design_review)
        return
    routed = state.get('reviewer_policy') == PAIRED_POLICY
    if routed:
        require(design_review.get('reviewer_slot') in (1, 2) and 'shared_optional_review' not in design_review,
                'Design review requires a different provider')
        author = design_review.get('author_provider')
        plan = reviewer_plan(author)
        eligible = [r['provider'] for r in plan['primary']]
        require(design_review.get('provider') in eligible
                and isinstance(design_review.get('unavailable_reviewers'), list) and all(
            isinstance(r, dict) and r.get('provider') in eligible and r['provider'] != design_review['provider']
            for r in design_review.get('unavailable_reviewers', [])), 'Wrong design reviewer provider')
        revision = receipt['candidate']
        if status == 'arena-judge':
            design = state['stages']['design']
            require(design['applicable'] and design['status'] == 'complete' and design['history'],
                    'Arena judge requires a completed design')
            revision = design['history'][-1]['receipt']['candidate']
        expected_effort = verify_route(root, design_review, 'design-review', author,
                                       state['task_id'], revision,
                                       expected_effort if effort_authority else None)
    validate_reviewer_configuration(design_review, revised=True, expected_effort=expected_effort,
                                    effort_authority=effort_authority, routed=routed)
    if 'reviewer_policy' in state:
        require(all(provider_identity(r['provider']) != 'xai'
                    for r in [design_review, *design_review['unavailable_reviewers']]),
                'Grok is excluded from review')
    if status == 'arena-judge':
        require(state['stages']['design']['applicable'],
                'Arena judge design review requires an applicable design stage')
        require(design_review.get('reviewer_slot') in (1, 2)
                and provider_identity(design_review['provider']) != provider_identity(design_review['author_provider']),
                'Arena judge must be from a different provider than the design lead')
    require(design_review.get('fresh_context_verified') is True, 'Design review requires verified fresh context')
    require(nonempty(design_review.get('record_id')), 'Missing design review record_id')
    if 'record_url' in design_review and design_review['record_url'] is not None:
        require(nonempty(design_review['record_url']), 'Invalid design review record_url')
    require(design_review.get('candidate') == receipt['candidate'] and design_review.get('verdict') == 'PASS',
            'Design review not current PASS')
    refs = receipt['outputs']
    dr_outputs = [ref for ref in refs if ref['kind'] == 'design-review']
    require(len(dr_outputs) == 1, 'Design review requires one design-review deliverable')
    expected_reviewed = []
    if state['stages']['spec']['applicable']:
        expected_reviewed.extend(state['stages']['spec']['history'][-1]['receipt']['outputs'])
    design_outputs = (state['stages']['design']['history'][-1]['receipt']['outputs']
                      if state['stages']['design']['applicable'] else [])
    if status == 'reviewed':
        expected_reviewed.extend(design_outputs)
        expected_reviewed.extend(ref for ref in refs if ref['kind'] in ('plan', 'user-scenarios'))
    else:
        expected_reviewed.extend(ref for ref in design_outputs if ref['kind'] != 'arena-judge')
        candidates = design_review.get('arena_candidates')
        require(isinstance(candidates, list) and len(candidates) >= 2 and all(nonempty(c) for c in candidates)
                and len(set(candidates)) == len(candidates),
                'Arena judge requires at least two distinct candidates')
        require(design_review.get('arena_synthesis_verified') is True, 'Arena judge requires verified synthesis')
        require(design_review.get('plan_within_arena_scope') is True
                and nonempty(design_review.get('plan_scope_assessor'))
                and nonempty(design_review.get('plan_scope_evidence')),
                'Arena judge reuse requires plan_within_arena_scope with assessor and evidence')
    expected_keys = {reference_key(r) for r in expected_reviewed}
    allowed_keys = expected_keys | {reference_key(r) for r in required_inputs(state, 'plan')}
    snapshot_dir = located(root, f"reports/sdlc/{state['task_id']}")
    state_file = state_path(root, state['task_id'])
    reviewed_inputs = design_review.get('reviewed_inputs')
    _check_reviewed_inputs(
        root,
        reviewed_inputs,
        expected_keys,
        allowed_keys,
        snapshot_dir,
        state_file,
        'Design review requires reviewed_inputs',
        'Duplicate reviewed input references',
        'Design review must cover current spec, design and plan artifacts',
    )
    if status == 'arena-judge':
        _validate_arena_judge_record(
            root, design_outputs, design_review, expected_keys, allowed_keys,
            snapshot_dir, state_file, reviewed_inputs,
        )
    validate_review_findings(design_review, revised=True)
    _validate_design_review_artifact(root, dr_outputs[0], status, design_review, reviewed_inputs)
    validate_review_handoff(state, design_review, stage='plan', field='design_review')


def validate_user_scenarios(data, criteria):
    scenarios = data.get('scenarios') if isinstance(data, dict) else None
    require(isinstance(scenarios, list) and scenarios, 'Planning requires user scenarios')
    ids, covered = set(), set()
    for scenario in scenarios:
        require(isinstance(scenario, dict) and all(nonempty(scenario.get(k)) for k in
                ('id', 'user', 'goal', 'prerequisites', 'expected', 'failure')), 'Incomplete user scenario')
        require(scenario['id'] not in ids, 'Duplicate user scenario ID')
        ids.add(scenario['id'])
        require(isinstance(scenario.get('steps'), list) and scenario['steps']
                and all(nonempty(step) for step in scenario['steps']), 'User scenario needs ordered actions')
        mapped = scenario.get('criteria')
        require(isinstance(mapped, list) and mapped and all(nonempty(c) for c in mapped)
                and set(mapped) <= set(criteria), 'User scenario needs known acceptance criteria')
        covered.update(mapped)
    require(set(criteria) <= covered, 'User scenarios do not cover acceptance criteria')


def validate_documentation(root, data):
    require(isinstance(data, dict) and data.get('checked') is True and nonempty(data.get('summary'))
            and type(data.get('new_feature')) is bool and type(data.get('ux_ui_changed')) is bool
            and isinstance(data.get('updates'), list), 'Missing final documentation/diagram assessment')
    for ref in data['updates']: check_ref(root, ref)
    if data['new_feature'] or data['ux_ui_changed']:
        manual = data.get('manual')
        require(isinstance(manual, dict) and manual.get('render_checked') is True
                and nonempty(manual.get('summary')), 'Screenshot PDF manual needs rendered visual checks')
        check_ref(root, manual.get('source'))
        pdf = check_ref(root, manual.get('pdf'))
        require(pdf.read_bytes().startswith(b'%PDF-'), 'Manual artifact is not a PDF')
        captures = manual.get('screenshots')
        require(isinstance(captures, list) and captures, 'Manual needs actual user scenario screenshots')
        for ref in captures: check_ref(root, ref)


CI_REF_KINDS = ('ci-expectation', 'ci-observation')
CI_PIN_FIELDS = ('repository', 'pr_number', 'event', 'base', 'head', 'base_sha',
                 'tested_merge_sha', 'workflow', 'run_id', 'run_attempt')


def unique_ci_object(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), 'Duplicate JSON key in CI evidence')
    return value


def invalid_ci_constant(_):
    raise GateError('Non-finite JSON value in CI evidence')


def read_ci_ref(root, ref):
    kind = ref['kind']
    path = located(root, ref.get('path'))
    require(is_sha256(ref.get('sha256')), f'Invalid {kind} digest')
    try:
        require(stat.S_ISREG(path.stat().st_mode), f'{kind} must be a regular file')
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode), f'{kind} must be a regular file')
            raw = stream.read()
    except OSError as exc:
        raise GateError(f'Cannot read {kind} evidence') from exc
    require(hashlib.sha256(raw).hexdigest() == ref['sha256'], f'Stale {kind} artifact')
    try:
        value = json.loads(raw, object_pairs_hook=unique_ci_object, parse_constant=invalid_ci_constant)
    except GateError:
        raise
    except (ValueError, RecursionError) as exc:
        raise GateError(f'Malformed {kind} JSON') from exc
    require(isinstance(value, dict), f'{kind} must be a JSON object')
    return value, (info.st_dev, info.st_ino)


def positive_ci_id(value):
    return type(value) is int and value > 0


def validate_ci_pins(record, kind):
    require(all(nonempty(record.get(k)) for k in ('repository', 'base', 'workflow'))
            and record.get('event') == 'pull_request'
            and all(is_commit_sha(record.get(k)) for k in ('head', 'base_sha', 'tested_merge_sha'))
            and all(positive_ci_id(record.get(k)) for k in ('pr_number', 'run_id', 'run_attempt')),
            f'Invalid {kind} pins')
    require(record['tested_merge_sha'] not in (record['head'], record['base_sha']),
            f'{kind} must identify the proposed merge checkout')


def validate_ci_pr(gate, expected, review):
    repository, pr_url = gate.get('repository'), gate.get('pr_url')
    require(nonempty(repository) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository)
            and not {'.', '..'}.intersection(repository.split('/'))
            and repository == expected['repository'] and nonempty(pr_url)
            and re.search(r'[\x00-\x20\x7f]', pr_url) is None, 'CI repository/PR identity differs')
    try:
        pr = urlsplit(pr_url)
    except ValueError as exc:
        raise GateError('CI repository/PR identity differs') from exc
    require(pr.scheme in ('http', 'https') and pr.hostname and pr.username is None
            and pr.path == f"/{repository}/pull/{expected['pr_number']}", 'CI repository/PR identity differs')
    require(all(expected[key] == gate.get(key) == review.get(key) for key in ('head', 'base', 'base_sha')),
            'CI expectation differs from the reviewed head/base')


def validate_ci_checks(expected, observed):
    names = expected.get('required_checks')
    require(isinstance(names, list) and names and all(nonempty(name) for name in names)
            and len(set(names)) == len(names), 'CI expectation requires unique required check names')
    require(observed.get('status') == 'completed' and observed.get('conclusion') == 'success',
            'CI workflow did not complete successfully')
    checks = observed.get('checks')
    require(isinstance(checks, list), 'CI observation requires check results')
    by_name = {}
    for check in checks:
        require(isinstance(check, dict) and nonempty(check.get('name'))
                and nonempty(check.get('status')) and nonempty(check.get('conclusion')), 'Malformed CI check result')
        name = check['name']
        require(name not in by_name, 'Duplicate CI check name')
        require(all(positive_ci_id(check.get(k)) and check[k] == expected[k] for k in ('run_id', 'run_attempt')),
                'CI check belongs to another run or attempt')
        by_name[name] = check
    for name in names:
        check = by_name.get(name)
        require(check is not None and check['status'] == 'completed' and check['conclusion'] == 'success',
                f'Required CI check missing or unsuccessful: {name}')


def ci_workflow_rows(record, kind):
    rows = record.get('workflows')
    require(set(record) == {'workflows'} and isinstance(rows, list) and len(rows) >= 2,
            f'{kind} must contain at least two workflows without flat pins')
    by_path = {}
    run_ids = set()
    for row in rows:
        require(isinstance(row, dict) and 'workflows' not in row, f'Invalid {kind} workflow row')
        validate_ci_pins(row, kind)
        path, run_id = row['workflow'], row['run_id']
        require(re.fullmatch(r'\.github/workflows/[^/\\\s]+\.ya?ml', path) is not None,
                f'Invalid {kind} workflow path')
        require(path not in by_path and run_id not in run_ids, f'Duplicate {kind} workflow path or run ID')
        by_path[path] = row
        run_ids.add(run_id)
    return by_path


def validate_gate_evidence(root, gate, review, ci_required):
    refs = gate.get('evidence')
    require(isinstance(refs, list) and refs, 'Missing gate evidence')
    structured = {}
    other = []
    for ref in refs:
        require(isinstance(ref, dict) and nonempty(ref.get('kind')), 'Invalid artifact reference')
        kind = ref['kind']
        if kind in CI_REF_KINDS:
            require(kind not in structured, f'Duplicate {kind} reference')
            structured[kind] = ref
        else:
            other.append(ref)
    for ref in other:
        check_ref(root, ref)
    if not ci_required and not structured:
        return False
    require(set(structured) == set(CI_REF_KINDS), 'One CI expectation and one CI observation are required')
    expected, expectation_file = read_ci_ref(root, structured['ci-expectation'])
    observed, observation_file = read_ci_ref(root, structured['ci-observation'])
    require(expectation_file != observation_file, 'CI expectation and observation must be distinct files')
    multi = 'workflows' in expected or 'workflows' in observed
    if multi:
        wanted = ci_workflow_rows(expected, 'ci-expectation')
        seen = ci_workflow_rows(observed, 'ci-observation')
        require(wanted.keys() == seen.keys(), 'CI workflow sets differ')
    else:
        validate_ci_pins(expected, 'ci-expectation')
        validate_ci_pins(observed, 'ci-observation')
        wanted, seen = {expected['workflow']: expected}, {expected['workflow']: observed}
    candidate_fields = CI_PIN_FIELDS[:7]
    candidate = tuple(next(iter(wanted.values()))[key] for key in candidate_fields)
    for path, expectation in wanted.items():
        observation = seen[path]
        require(tuple(expectation[key] for key in candidate_fields) == candidate,
                'CI workflows refer to different PRs or tested merge candidates')
        validate_ci_pr(gate, expectation, review)
        for key in CI_PIN_FIELDS:
            require(observation[key] == expectation[key], f'CI observation differs from expectation: {key}')
        validate_ci_checks(expectation, observation)
    return True


def validate_merge_gate(root, gate, review_receipt, enforce_stop_rules=False, ci_required=False):
    require(isinstance(gate, dict), 'Current pre-merge gate receipt required')
    review = review_receipt['review']
    require(gate.get('head') == review['head'] and gate.get('base') == review['base']
            and gate.get('candidate') == review_receipt['candidate'], 'Merge target/head differs from reviewed revision')
    require(all(gate.get(k) is True for k in ('delegated', 'required_ci_passed', 'protections_satisfied',
            'human_requests_resolved', 'remote_state_verified')) and gate.get('production_trigger') == 'none',
            'Merge authority, CI, protections or deployment coupling unresolved')
    require(all(nonempty(gate.get(k)) for k in ('authority_source', 'checked_at', 'remote_record')),
            'Missing current merge observation/authority')
    validate_base_sha_pair(review.get('base_sha'), gate.get('base_sha'), required=enforce_stop_rules)
    validate_residual_risk(gate, required=enforce_stop_rules)
    return validate_gate_evidence(root, gate, review, ci_required)


def validate_premerge_readiness(root, state, gate):
    """Readiness is an observed result, never a grant of main integration authority."""
    require(isinstance(gate, dict), 'Current merge-ready receipt required')
    review_receipt = state['stages']['pr-review']['history'][-1]['receipt']
    review = review_receipt['review']
    require(gate.get('head') == review['head'] and gate.get('base') == review['base']
            and gate.get('candidate') == review_receipt['candidate'], 'Readiness head/base/candidate differs')
    require(all(gate.get(k) is True for k in ('merge_ready', 'push_verified', 'pr_verified', 'mergeable',
            'required_ci_passed', 'protections_satisfied', 'human_requests_resolved', 'remote_state_verified')),
            'PR, push, CI, review requests, protections or mergeability incomplete')
    require(all(gate.get(k) is False for k in ('merge_authorized', 'auto_merge_enabled', 'merge_queue_enqueued')),
            'Pre-merge forbids integration authorization, auto-merge and merge queue')
    require(all(nonempty(gate.get(k)) for k in ('repository', 'pr_url', 'authority_source', 'checked_at',
                                              'remote_record', 'production_trigger')),
            'Missing readiness observation')
    require(gate['production_trigger'] != 'unknown', 'Inspect production coupling before readiness')
    validate_base_sha_pair(review.get('base_sha'), gate.get('base_sha'), required=False)
    validate_residual_risk(gate, required=False)
    authority_ref = gate.get('authority')
    require(isinstance(authority_ref, dict) and authority_ref.get('kind') == 'pre-merge-authority',
            'Missing scoped pre-merge authority reference')
    authority = read_json(check_ref(root, authority_ref))
    require(authority.get('task_id') == state['task_id'] and authority.get('repository') == gate['repository']
            and authority.get('endpoint') == 'pre-merge' and nonempty(authority.get('source'))
            and authority.get('merge_authorized') is False, 'Authority scope differs from task')
    required_actions = {'implement', 'test', 'smoke', 'commit', 'push', 'pr-create', 'pr-update',
                        'ci-read', 'correct', 'transfer-evidence', 'spawn-reviewer'}
    prohibited = {'merge', 'auto-merge', 'merge-queue', 'production-deploy',
                  'permission-escalation', 'credential-transfer'}
    require(isinstance(authority.get('allowed_actions'), list)
            and required_actions <= set(authority['allowed_actions'])
            and not prohibited.intersection(authority['allowed_actions']), 'Incomplete/conflicting action authority')
    require(isinstance(authority.get('prohibited_actions'), list)
            and prohibited <= set(authority['prohibited_actions']), 'Missing prohibited actions')
    require(isinstance(authority.get('materials'), list)
            and set(authority['materials']) == {'code', 'tests', 'sdlc-evidence'}, 'Invalid material transfer scope')
    accounts = authority.get('accounts')
    require(isinstance(accounts, list) and accounts and all(isinstance(a, dict) and nonempty(a.get('id'))
            and nonempty(a.get('provider')) for a in accounts), 'Missing authorized accounts')
    require(len({a['id'] for a in accounts}) == len(accounts), 'Duplicate authorized account IDs')
    authorized = {a['id']: provider_identity(a['provider']) for a in accounts}
    if 'reviewer_policy' in state:
        author = review['author']
        executions = [dict(run, author_account=author['account'], author_provider=author['provider'])
                      for run in review['attempts']]
    else:
        executions = [review]
    if revised_review(state) and has_design_review_gate(state):
        plan_history = state['stages']['plan']['history']
        require(bool(plan_history), 'Missing completed plan design review')
        design_review = plan_history[-1]['receipt'].get('design_review')
        require(isinstance(design_review, dict), 'Missing plan design review receipt')
        if design_review.get('status') in ('reviewed', 'arena-judge'):
            executions.append(design_review)
    if not revised_review(state):
        verifier_receipt = state['stages']['independent-verification']['history'][-1]['receipt']
        verifier = verifier_receipt['verifier']
        config = verifier.get('configuration')
        effort, effort_authority = reviewer_effort_authority(root, state)
        validate_reviewer_configuration(config, expected_effort=effort, effort_authority=effort_authority)
        require(config['context_id'] == verifier['context_id']
                and config['builder_context_id'] == verifier['builder_context_id'], 'Verifier context differs')
        require(provider_identity(config['author_provider']) == provider_identity(review['author_provider'])
                and config['author_account'] == review['author_account'], 'Verification/review author differs')
        executions.append(config)
    for execution in executions:
        require(authorized.get(execution['author_account']) == provider_identity(execution['author_provider'])
                and authorized.get(execution['account']) == provider_identity(execution['provider']),
                'Execution account/provider outside authority')
    for stage in verification_stages(state):
        require(state['stages'][stage]['history'][-1]['receipt']['candidate'] == gate['candidate'],
                'Readiness evidence candidates differ')
    validate_gate_evidence(root, gate, review, ci_required='ci_evidence_gate' in state)


def check_receipt(root, state, stage, receipt):
    require(isinstance(receipt, dict), 'Receipt must be an object')
    require(receipt.get('decision') in ('PROCEED', 'NEEDS_HUMAN', 'BLOCKED'), 'Invalid HOTL decision')
    require(all(nonempty(receipt.get(k)) for k in ('reason', 'authority_source', 'candidate', 'next_action')),
            'Missing decision/authority/candidate context')
    if revised_review(state) and stage == 'pr-review' and receipt.get('review'):
        review = receipt['review']
        require(isinstance(review, dict) and isinstance(review.get('findings'), list), 'Missing review findings')
        ids = [f.get('id') for f in review['findings']]
        require(all(nonempty(i) for i in ids) and len(ids) == len(set(ids)), 'Unique stable finding IDs required')
        validate_review_handoff(state, review)
    if has_design_review_gate(state) and stage == 'plan' and receipt.get('design_review') is not None:
        dr = receipt['design_review']
        require(isinstance(dr, dict), 'Invalid design review record')
        if dr.get('findings') is not None:
            require(isinstance(dr['findings'], list), 'Missing design review findings')
            require(all(isinstance(f, dict) for f in dr['findings']), 'Invalid design review finding')
            ids = [f.get('id') for f in dr['findings']]
            require(all(nonempty(i) for i in ids) and len(ids) == len(set(ids)), 'Unique stable finding IDs required')
            validate_review_handoff(state, dr, stage='plan', field='design_review')
    if receipt['decision'] != 'PROCEED': return
    refs = receipt.get('outputs')
    inputs = receipt.get('inputs')
    assessment = receipt.get('assessment', {})
    require(isinstance(refs, list) and isinstance(inputs, list), 'Missing artifact references')
    require(set(OUTPUTS[stage]) <= {r.get('kind') for r in refs}, 'Missing stage deliverables')
    require(len({reference_key(r) for r in refs}) == len(refs), 'Duplicate output references')
    require({reference_key(r) for r in required_inputs(state, stage)} <= {reference_key(r) for r in inputs},
            'Required upstream revisions were not consumed')
    require(nonempty(assessment.get('assessor')) and nonempty(assessment.get('summary'))
            and isinstance(assessment.get('criteria'), list) and assessment['criteria']
            and set(assessment['criteria']) <= set(state['criteria']), 'Missing content/acceptance assessment')
    for ref in inputs + refs: check_ref(root, ref)
    if stage == 'build' and 'reviewer_policy' in state:
        review_scope(root, receipt, state['reviewer_policy'])
        if has_role_contract(state):
            verify_build_roles(root, state, receipt)
    if revised_review(state) and stage in ('plan', 'self-verification'):
        kind = 'user-scenarios' if stage == 'plan' else 'documentation'
        matches = [ref for ref in refs if ref['kind'] == kind]
        require(len(matches) == 1, f'Missing {kind} deliverable')
        data = read_json(check_ref(root, matches[0]))
        if stage == 'plan': validate_user_scenarios(data, state['criteria'])
        else: validate_documentation(root, data)
    if has_design_review_gate(state) and stage == 'plan':
        effort, effort_authority = reviewer_effort_authority(root, state)
        validate_design_review(root, state, receipt, effort, effort_authority)
    if stage == 'self-verification':
        result_ref = next(r for r in refs if r['kind'] == 'test-results')
        data = read_json(located(root, result_ref['path']))
        validate_results(data, state['change_kind'], receipt['candidate'], state['criteria'])
        for run in data['runs']:
            evidence = located(root, run['evidence'])
            require(evidence.is_file() and evidence.stat().st_size, 'Missing retained test log')
            require(any(r['path'] == run['evidence'] and r['sha256'] == digest(evidence) for r in refs),
                    'Execution log needs a hashed output reference')
    if stage == 'independent-verification':
        verifier = receipt.get('verifier', {})
        require(verifier.get('independent') is True and nonempty(verifier.get('context_id'))
                and nonempty(verifier.get('builder_context_id'))
                and verifier['context_id'] != verifier['builder_context_id']
                and nonempty(verifier.get('checks')), 'Independent verifier evidence missing')
    if stage == 'intent':
        reviewer_effort_authority(root, state, receipt)
    if stage == 'pr-review':
        effort, effort_authority = reviewer_effort_authority(root, state)
        if 'reviewer_policy' in state:
            if state['reviewer_policy'] == LEGACY_PAIR:
                require(effort == 'high', 'Paired reviews require high effort')
            build = state['stages']['build']['history'][-1]['receipt']
            require(build['candidate'] == receipt['candidate'], 'Review candidate differs from build')
            validate_paired_review(root, build, receipt.get('review'), state['reviewer_policy'],
                                   effort if effort_authority else None)
        else:
            validate_review(receipt.get('review'), receipt['candidate'], revised_review(state), effort, effort_authority,
                            require_base_sha=has_merge_stop_gate(state))
    if stage in ('independent-verification', 'pr-review', 'correction', 'merge') and state['mode'] == 'implementation':
        for prior in ('self-verification', 'independent-verification', 'pr-review'):
            if STAGES.index(prior) >= STAGES.index(stage): break
            if not state['stages'][prior]['applicable']: continue
            require(state['stages'][prior]['history'][-1]['receipt']['candidate'] == receipt['candidate'],
                    'Candidate differs from prior verification')
    if stage == 'completion' and state['endpoint'] == 'pre-merge':
        ready_refs = [ref for ref in refs if ref['kind'] == 'merge-ready']
        require(len(ready_refs) == 1, 'Pre-merge completion requires one merge-ready artifact')
        gate = read_json(check_ref(root, ready_refs[0]))
        require(receipt['candidate'] == gate.get('candidate'), 'Completion candidate differs from readiness')
        validate_premerge_readiness(root, state, gate)
    if stage == 'completion':
        require(set(state['criteria']) <= set(assessment['criteria']), 'Completion does not account for all criteria')
        if revised_review(state):
            require(receipt.get('documentation_final_checked') is True
                    and receipt.get('author_changes_remaining') == [],
                    'Final documentation check and author change disposition required')
            require(receipt['candidate'] == state['stages']['pr-review']['history'][-1]['receipt']['candidate'],
                    'Completion differs from reviewed candidate')
    if stage == 'merge':
        require(state['endpoint'] == 'main', 'Only main endpoint can integrate')
        review_receipt = state['stages']['pr-review']['history'][-1]['receipt']
        enforce = has_merge_stop_gate(state)
        ci_bound = validate_merge_gate(root, receipt.get('merge_gate'), review_receipt,
                                       enforce_stop_rules=enforce, ci_required='ci_evidence_gate' in state)
        merge = receipt.get('merge')
        require(isinstance(merge, dict), 'Incomplete merge/main receipt')
        require(merge.get('delegated') is True and merge.get('production_trigger') == 'none'
                and merge.get('protections_satisfied') is True and merge.get('required_ci_passed') is True
                and nonempty(merge.get('base'))
                and merge.get('expected_head') == review_receipt['review']['head']
                and nonempty(merge.get('main_commit')) and nonempty(merge.get('record_url'))
                and merge.get('remote_main_verified') is True, 'Incomplete merge/main receipt')
        if ci_bound:
            require(merge['base'] == review_receipt['review']['base'] and is_commit_sha(merge['main_commit']),
                    'Merge receipt must name the reviewed branch and actual main commit SHA')
        validate_base_sha_pair(review_receipt['review'].get('base_sha'), merge.get('base_sha'), required=enforce)
        merge_risk = merge.get('residual_risk_status')
        if enforce or merge_risk is not None:
            require(merge_risk == 'clear', 'Merge receipt requires clear residual risk status')


def check_completed(root, state, stage):
    record = state['stages'][stage]
    if not record['applicable']: return
    require(record['status'] == 'complete', f'Stage {stage} is not complete ({record["status"]})')
    receipt = record['history'][-1]['receipt']
    check_receipt(root, state, stage, receipt)


def invalidate_after(state, stage):
    for following in STAGES[STAGES.index(stage) + 1:]:
        record = state['stages'][following]
        if record['applicable'] and record['status'] in ('complete', 'running', 'blocked'):
            require(record['status'] != 'running', 'Finish/cancel downstream running attempt before upstream re-entry')
            record['status'] = 'stale'
            record['reason'] = f'Upstream stage {stage} re-entered'


def finding_list(stage, receipt):
    """Findings with a nonempty text ID; never fails on a stored receipt."""
    field = {'pr-review': 'review', 'plan': 'design_review'}.get(stage)
    container = receipt.get(field) if field and isinstance(receipt, dict) else None
    items = container.get('findings') if isinstance(container, dict) else None
    found = {}
    for item in items if isinstance(items, list) else ():
        if isinstance(item, dict) and nonempty(item.get('id')) and item['id'] not in found:
            found[item['id']] = item
    return found


def is_required(finding):
    return finding.get('classification') == 'required'


def is_resolved(finding):
    return finding.get('resolved') is True


def location_files(location):
    """Whole tokens of a location, each cut at its first colon."""
    if not isinstance(location, str):
        return set()
    pieces = re.split(r'[\s,;()\[\]`"\'\u2018\u2019\u201c\u201d]+', location)
    return {piece.split(':', 1)[0] for piece in pieces} - {''}


def source_files(receipt):
    refs = [r for r in receipt.get('outputs', []) if isinstance(r, dict) and r.get('kind') == 'candidate-source'
            and isinstance(r.get('path'), str)] if isinstance(receipt.get('outputs'), list) else []
    return {r['path']: 'absent' if r.get('absent') is True else r.get('sha256') for r in refs}


def spec_artifacts(receipt):
    refs = [r for key in ('inputs', 'outputs') if isinstance(receipt.get(key), list) for r in receipt[key]]
    return {(r['kind'], r.get('sha256')) for r in refs if isinstance(r, dict) and isinstance(r.get('kind'), str)
            and (r['kind'] == 'spec' or r['kind'].startswith('spec-')) and isinstance(r.get('sha256'), (str, type(None)))}


def reviewed_builds(state):
    """Map each pr-review iteration to the receipt of the build it reviewed, or None."""
    builds, reviews = state['stages']['build']['history'], state['stages']['pr-review']['history']
    last, bound = None, {}
    for item in state.get('events', []):
        if not isinstance(item, dict) or item.get('action') != 'iteration-finished':
            continue
        number = item.get('iteration')
        if type(number) is not int or number < 1:
            continue
        if item.get('stage') == 'build' and number <= len(builds):
            receipt = builds[number - 1].get('receipt')
            if isinstance(receipt, dict) and receipt.get('decision') == 'PROCEED':
                last = (number, receipt)
        elif item.get('stage') == 'pr-review' and number <= len(reviews):
            receipt = reviews[number - 1].get('receipt')
            if last and isinstance(receipt, dict) and last[1].get('candidate') == receipt.get('candidate'):
                bound[number] = last
    return bound


def retry_facts(state):
    """The facts of spec R4 for the open failure; a pure function of the state."""
    failure = state.get('open_failure')
    require(has_retry_check(state) and isinstance(failure, dict), 'No failed attempt is open')
    stage = failure['stage']
    record = state['stages'][stage]
    finished = [h for h in record['history'] if 'receipt' in h]
    bound = reviewed_builds(state) if stage == 'pr-review' else {}
    rounds, earlier, previous_build = [], [], None
    for entry in finished:
        receipt = entry['receipt']
        listed = finding_list(stage, receipt)
        seen = {fid for found in earlier for fid in found}
        new = [f for fid, f in listed.items() if fid not in seen]
        reopened = 0
        for fid, f in listed.items():
            before = next((found[fid] for found in reversed(earlier) if fid in found), None)
            reopened += before is not None and is_resolved(before) and not is_resolved(f)
        changed_files, amended = 0, False
        build = bound.get(entry['iteration'])
        if build is not None and previous_build is not None and build[0] != previous_build[0]:
            old, current = source_files(previous_build[1]), source_files(build[1])
            if old and current:
                changed = {path for path in old.keys() | current.keys() if old.get(path) != current.get(path)}
                changed_files = sum(bool(location_files(f.get('location')) & changed) for f in new)
            amended = spec_artifacts(previous_build[1]) != spec_artifacts(build[1])
        if build is not None:
            previous_build = build
        rounds.append(dict(
            iteration=entry['iteration'], decision=receipt.get('decision') if isinstance(receipt, dict) else None,
            findings=len(listed), open_required=sum(is_required(f) and not is_resolved(f) for f in listed.values()),
            new_findings=len(new), new_required=sum(map(is_required, new)), reopened=reopened,
            new_in_changed_files=changed_files, spec_amended=amended))
        earlier.append(listed)
    return dict(version=1, task=state['task_id'], stage=stage, iteration=failure['iteration'],
                decision=failure['decision'], receipt_sha256=failure['receipt_sha256'],
                iterations_used=record['iterations_started'], iteration_limit=record['iteration_limit'],
                rounds=rounds)


def latest_outputs(state, stage):
    """Sorted digests of the authoritative outputs of the stage's latest successful attempt."""
    for entry in reversed(state['stages'][stage]['history']):
        receipt = entry.get('receipt')
        if isinstance(receipt, dict) and receipt.get('decision') == 'PROCEED':
            return authoritative_digests(stage, receipt)
    return []


def authoritative_digests(stage, receipt):
    outputs = receipt.get('outputs')
    return sorted({r['sha256'] for r in outputs if isinstance(r, dict) and r.get('kind') == AUTHORITATIVE[stage]
                   and is_sha256(r.get('sha256'))}) if isinstance(outputs, list) else []


def check_decision_record(root, state, relative):
    """Replay a presented record offline; return its decision and reference. Fixed messages only."""
    try:
        route_assignment = assignment_router()
        path = located(root, relative)
        # A FIFO or device could block the read while the task lock is held.
        require(stat.S_ISREG(path.stat().st_mode), RETRY_INVALID)
        # Read once: the stored digest is of the same bytes that are parsed and replayed.
        raw = path.read_bytes()
        record = json.loads(raw, object_pairs_hook=route_assignment.router.unique_object)
        recommendation = route_assignment.replay(record)
        task = record['task']
        kind, facts = task['kind'], task.get('facts')
        sha = hashlib.sha256(raw).hexdigest()
    except (OSError, KeyError, TypeError, ValueError, OverflowError, RuntimeError):
        # RuntimeError covers RecursionError; GateError is a ValueError. Print no path or exception text.
        raise GateError(RETRY_INVALID) from None
    require(kind == 'retry-decision', RETRY_INVALID)
    require(facts == retry_facts(state), RETRY_STALE)
    decision = recommendation['decision'] if recommendation else 'abstained'
    return decision, dict(kind='retry-decision', path=relative, sha256=sha)


def answer_failure(root, state, stage, resolution, retry_decision):
    """Spec R5: return (retry entry, whether a re-examination starts) or refuse."""
    failure = state.get('open_failure')
    if failure is None:
        require(retry_decision is None, 'retry-decision-invalid: no failed attempt is open')
        return None, False
    decision, reference = None, None
    if retry_decision is not None:
        decision, reference = check_decision_record(root, state, retry_decision)
    entry = dict(answers={k: failure[k] for k in ('stage', 'iteration', 'receipt_sha256')},
                 decision=decision, record=reference)
    if nonempty(resolution):
        return entry, False
    require(decision is not None, RETRY_REQUIRED.format(**failure))
    if decision == 'continue':
        return entry, False
    if decision == 'reexamine':
        require(stage in AUTHORITATIVE, RETRY_REEXAMINE)
        return entry, True
    raise GateError(RETRY_HUMAN)


def begin(root, task, stage, objective, resolution=None, retry_decision=None):
    require(stage in STAGES and nonempty(objective), 'Known stage and objective required')
    with transaction(root, task) as path:
        state = load(root, task)
        record = state['stages'][stage]
        require(record['applicable'], 'Stage excluded by task route; do not expand authority')
        own_human = bool(record['history']) and record['history'][-1].get('receipt', {}).get('decision') == 'NEEDS_HUMAN'
        limit_message = 'iteration-limit-reached: every attempt the task records for this stage is used'
        retry, reexamine, human_ends = None, False, False
        if not has_retry_check(state):
            require(retry_decision is None, 'retry-decision-invalid: this task has no retry check')
            if own_human:
                require(nonempty(resolution), 'Human decision unresolved; record actual resolution before continuing')
            require(record['status'] != 'running', 'Attempt already running; reconcile/finish it first')
            require(record['iterations_started'] < record['iteration_limit'], limit_message)
        else:
            # Spec R3.4: the first failing check gives the message; nothing is written before all pass.
            require(record['status'] != 'running', 'Attempt already running; reconcile/finish it first')
            require(record['iterations_started'] < record['iteration_limit'], limit_message)
            retry, reexamine = answer_failure(root, state, stage, resolution, retry_decision)
            if 'reexamination' in state and stage not in AUTHORITATIVE:
                require(nonempty(resolution), RETRY_REEXAMINE)
                human_ends = True
            if own_human:
                require(nonempty(resolution), 'Human decision unresolved; record actual resolution before continuing')
        for prior in predecessors(state, stage): check_completed(root, state, prior)
        invalidate_after(state, stage)
        record['iterations_started'] += 1
        record['status'], record['reason'] = 'running', ''
        entry = {'iteration': record['iterations_started'], 'started_at': timestamp(),
                 'objective': objective, 'resolution': resolution, 'inputs': required_inputs(state, stage)}
        record['history'].append(entry)
        event(state, 'iteration-started', stage, iteration=record['iterations_started'])
        if retry is not None:
            state.pop('open_failure')
            entry['retry'] = retry
            event(state, 'retry-answered', stage, answers=retry['answers'], decision=retry['decision'])
            if reexamine and 'reexamination' not in state:
                state['reexamination'] = dict(answers=retry['answers'], outputs={
                    s: latest_outputs(state, s) for s in AUTHORITATIVE})
        if human_ends:
            state.pop('reexamination')
            event(state, 'reexamination-ended', stage, by='human')
        atomic_json(path, state)
    return record


def finish(root, task, stage, receipt):
    require(stage in STAGES, 'Unknown stage')
    with transaction(root, task) as path:
        state = load(root, task)
        record = state['stages'][stage]
        require(record['status'] == 'running', 'No running attempt to finish')
        require(receipt.get('iteration') == record['iterations_started'], 'Receipt belongs to another attempt')
        if receipt.get('decision') == 'PROCEED':
            for prior in predecessors(state, stage): check_completed(root, state, prior)
        check_receipt(root, state, stage, receipt)
        record['history'][-1].update({'finished_at': timestamp(), 'receipt': receipt})
        record['status'] = 'complete' if receipt['decision'] == 'PROCEED' else 'blocked'
        record['reason'] = receipt['reason']
        if record['status'] == 'blocked' and record['iterations_started'] == record['iteration_limit']:
            record['reason'] = 'iteration-limit-reached'
        if stage == 'pr-review' and (receipt['decision'] != 'PROCEED' or receipt.get('review', {}).get('findings')):
            state['stages']['correction'].update({'applicable': True, 'status': 'pending',
                                                  'reason': 'Review finding/verification dispositions required'})
        event(state, 'iteration-finished', stage, iteration=record['iterations_started'],
              decision=receipt['decision'], reason=record['reason'])
        if has_retry_check(state):
            if receipt['decision'] in FAILED:
                state['open_failure'] = dict(stage=stage, iteration=record['iterations_started'],
                                             decision=receipt['decision'], receipt_sha256=receipt_digest(receipt))
            pending = state.get('reexamination')
            if pending and receipt['decision'] == 'PROCEED' and stage in AUTHORITATIVE:
                current = authoritative_digests(stage, receipt)
                if current and not set(current) & set(pending['outputs'][stage]):
                    state.pop('reexamination')
                    event(state, 'reexamination-ended', stage, by='revision')
        atomic_json(path, state)
    return record


def skip(root, task, stage, reason):
    require(nonempty(reason) and stage in STAGES, 'Known stage and exclusion reason required')
    with transaction(root, task) as path:
        state = load(root, task)
        allowed = {'design', 'correction'}
        if state['mode'] != 'implementation': allowed.add('independent-verification')
        if state['change_kind'] == 'non-executable': allowed.add('test-design')
        require(stage in allowed, 'Cannot skip a mandatory stage')
        require(stage != 'correction' or not state['stages'][stage]['applicable'], 'Review dispositions require correction record')
        require(state['stages'][stage]['status'] != 'running', 'Cannot skip a running attempt')
        invalidate_after(state, stage)
        state['stages'][stage].update({'applicable': False, 'status': 'not-applicable', 'reason': reason})
        event(state, 'stage-excluded', stage, reason=reason)
        atomic_json(path, state)
    return state['stages'][stage]


def validate(root, task, stage=None, checkpoint=None, gate=None):
    state = load(root, task)
    require(bool(stage) != bool(checkpoint), 'Choose a stage or checkpoint')
    if stage:
        require(stage in STAGES, 'Unknown stage')
        selected = predecessors(state, stage) + [stage]
    else:
        require(checkpoint in ('pre-commit', 'pre-merge', 'completion'), 'Unknown checkpoint')
        if checkpoint == 'pre-commit':
            require(state['mode'] == 'implementation', 'No implementation commit in this route')
            selected = list(STAGES[:STAGES.index('self-verification') + 1])
        elif checkpoint == 'pre-merge':
            require(state['mode'] == 'implementation' and state['endpoint'] in ('main', 'pre-merge'), 'Integration/readiness endpoint not selected')
            selected = list(STAGES[:STAGES.index('merge')])
        else: selected = list(STAGES)
    for item in selected: check_completed(root, state, item)
    if checkpoint == 'pre-merge':
        review_receipt = state['stages']['pr-review']['history'][-1]['receipt']
        reviewed = review_receipt['candidate']
        if state['endpoint'] == 'pre-merge':
            validate_premerge_readiness(root, state, gate)
        else:
            validate_merge_gate(root, gate, review_receipt, enforce_stop_rules=has_merge_stop_gate(state),
                                ci_required='ci_evidence_gate' in state)
        for item in verification_stages(state):
            require(state['stages'][item]['history'][-1]['receipt']['candidate'] == reviewed,
                    'Verification and review attest different candidates')
    return {'valid': True, 'task_id': task, 'stage': stage, 'checkpoint': checkpoint,
            'scope': 'Local structure, recorded configuration and digest freshness only; verify authority, meaning and remote state separately.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    for name in ('init', 'begin', 'finish', 'skip', 'validate', 'inspect', 'upgrade-review-workflow', 'retry-facts'):
        p = subs.add_parser(name)
        p.add_argument('--root', required=True, type=Path)
        p.add_argument('--task', required=True)
        if name == 'upgrade-review-workflow': p.add_argument('--source', required=True)
        if name == 'init':
            p.add_argument('--mode', choices=MODES, required=True)
            p.add_argument('--change-kind', choices=KINDS, required=True)
            p.add_argument('--endpoint', choices=ENDPOINTS, default='local')
            p.add_argument('--criteria', nargs='+', required=True)
        if name in ('begin', 'finish', 'skip'): p.add_argument('--stage', choices=STAGES, required=True)
        if name == 'begin':
            p.add_argument('--objective', required=True)
            p.add_argument('--resolution', help='Actual human decision and its source, answering an earlier failure')
            p.add_argument('--retry-decision', help='Repository-relative retry-decision route record answering the open failure')
        if name == 'finish': p.add_argument('--receipt', type=Path, required=True)
        if name == 'skip': p.add_argument('--reason', required=True)
        if name == 'validate':
            p.add_argument('--gate', type=Path, help='Current merge-gate JSON required for pre-merge')
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--stage', choices=STAGES)
            group.add_argument('--checkpoint', choices=('pre-commit', 'pre-merge', 'completion'))
    args = parser.parse_args()
    try:
        if args.command == 'init': result = initialize(args.root, args.task, args.mode, args.change_kind, args.endpoint, args.criteria)
        elif args.command == 'upgrade-review-workflow': result = upgrade_review_workflow(args.root, args.task, args.source)
        elif args.command == 'begin': result = begin(args.root, args.task, args.stage, args.objective, args.resolution,
                                                     args.retry_decision)
        elif args.command == 'retry-facts': result = retry_facts(load(args.root, args.task))
        elif args.command == 'finish': result = finish(args.root, args.task, args.stage, read_json(args.receipt))
        elif args.command == 'skip': result = skip(args.root, args.task, args.stage, args.reason)
        elif args.command == 'validate': result = validate(args.root, args.task, args.stage, args.checkpoint, read_json(args.gate) if args.gate else None)
        else: result = inspect(args.root, args.task)
        print(json.dumps({'event': args.command, 'result': result}, indent=2))
    except (GateError, OSError, TypeError, KeyError, AttributeError) as exc:
        print(json.dumps({'event': args.command, 'error': str(exc)}), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
