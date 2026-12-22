"""Opt-in role-aware grouping. No host, network, state or credential access."""
import math

if __package__:
    from . import pair_evidence, routing_tiers
    from . import model_effort_router as router
else:
    import pair_evidence
    import routing_tiers
    import model_effort_router as router

require = router.require
STRATEGY = 'grouped-v1'
POOL = routing_tiers.POOL
ROLES = {'build': 'builder', 'plan': 'planner', 'investigation': 'researcher',
         'review': 'code reviewer', 'design-review': 'design reviewer'}
QUESTIONS = {
    'domain': dict(type='choice',
                   instructions='Select the primary technical focus of the deliverable. Prefer the most '
                                'specific deliverable, independent of size and potential impact.',
                   criteria=dict(logic='Feature, API, storage, integration, platform or runtime logic',
                                 visual='Rendering, layout, typography, graphics or presentation',
                                 repair='Debugging a failure, fixing recovery, race, incorrect data or an intermittent fault',
                                 test='Tests, fixtures or verification tooling as the primary output',
                                 docs='Documentation, wording, decision note or instructions as the main deliverable')),
    'depth': dict(type='score',
                  instructions='Rate the reasoning and implementation depth required to pass the checks. '
                               'Ignore the impact of failure. Use the simplest adequate level supported by the brief.',
                  criteria=['Direct edit of text, constant, label or one known mapping',
                            'Local code change following an existing pattern, simple tests',
                            'A bounded feature or diagnosis with multiple edge cases and interactions',
                            'Complex interactions across components, concurrency, migration or recovery requiring careful reasoning',
                            'Novel system design or deep investigation across many subsystems with unresolved tradeoffs']),
    'risk': dict(type='score',
                 instructions='Assess credible impact of a wrong implementation on the described task, '
                              'independently of coding difficulty. Avoid speculative consequences.',
                 criteria=['Low. Reversible cosmetic change, documentation or local test only',
                           'Moderate. User-visible incorrect data or recoverable malfunction with bounded effect',
                           'High. Persistent data loss or corruption, broad outage, compromised privacy, missed critical alerts, or irreversible changes'])
}


BUILD_DEPTH = [
    'Direct substitution or pure transformation with a fully specified rule and no interaction or design choice',
    'Local implementation following a known pattern with limited validation or integration',
    'Choose a bounded algorithm or reconcile interacting edge cases and compatibility constraints',
    'Maintain invariants across state transitions, strict resource bounds or interacting components',
    'Resolve unfamiliar system-wide tradeoffs or multiple competing invariants across subsystems']


ROLE_DEPTH = {
    'investigation': [
        'Locate one explicit fact in a known source',
        'Trace one path and confirm it with an existing check',
        'Reconcile multiple sources or reproduce a bounded failure',
        'Discriminate between competing causes across components',
        'Resolve contradictory evidence across systems with no reliable reproduction'],
    'plan': [
        'Restate one predetermined change and its check',
        'Map a familiar change to local steps and tests',
        'Choose a bounded design covering edge cases and compatibility',
        'Sequence dependent components with migration or recovery constraints',
        'Resolve competing system designs with unresolved cross-system tradeoffs'],
    'design-review': [
        'Verify a single explicit plan requirement',
        'Check a familiar handoff against a local contract',
        'Challenge design assumptions with boundary cases and counterexamples',
        'Trace conflicting contracts or failure paths across components',
        'Assess novel system-wide tradeoffs under incompatible constraints'],
    'review': [
        'Verify one stated fact directly in a diff',
        'Classify supplied findings against a clear local contract',
        'Independently discover defects and counterexamples in a bounded change',
        'Trace regressions across components, timing or recovery paths',
        'Establish system-wide invariants across unfamiliar interacting subsystems']
}


def eligible(task):
    """Input order is the caller's provisional preference within each tier."""
    reserve = task.get('reserve_pct', 0)
    require(router.number(reserve) and 0 <= reserve <= 100, 'Invalid quota reserve')
    six_tier = task.get('pool') == routing_tiers.SIX_TIER_POOL
    target = routing_tiers.target_tier(task)
    rows = []
    for row in task['candidates']:
        tier, remaining = row.get('tier'), row.get('remainingPct')
        require(type(tier) is int and 1 <= tier <= (6 if six_tier else 4), 'Invalid group')
        if six_tier:
            model, effort = row['model'], row['effort']
            # Preserve the original constraints for saved 5.5 pools. Live
            # preflight rebuilds the catalog from active releases only.
            release = model.split('/')[1]
            if release == 'claude-opus-5-5':
                valid = target is None and (effort, tier) in (
                    ('low', 2), ('medium', 3), ('high', 4))
            elif release == 'claude-sonnet-5-5':
                valid = (target is None and effort in routing_tiers.EFFORTS
                         and tier == {'low': 1, 'medium': 2}.get(effort, 3))
            else:
                valid = (tier == routing_tiers.rate(model, effort, six_tier=True)
                         and routing_tiers.assignable(model, effort, tier, target))
            require(valid, 'Pair is outside the six-tier route')
        require(remaining is None or router.number(remaining) and 0 <= remaining <= 100,
                'Invalid quota')
        efforts = row.get('supported_efforts')
        require(isinstance(efforts, list) and all(map(router.text, efforts)), 'Missing effort inventory')
        if remaining and remaining >= reserve and row['effort'] in efforts:
            rows.append(row)
    require(rows, 'No available group')
    return rows


def request(task, measured):
    available = eligible(task)
    pair_evidence.validate(task, QUESTIONS['domain']['criteria'], measured)
    if measured:
        router.validate(dict(task, candidates=available))
    work = task['kind']
    state = {key: task[key] for key in ('summary', 'checks', 'scope')}
    state['work'] = work
    questions = QUESTIONS.copy()
    if work != 'build':
        role = ROLES[work]
        questions['depth'] = dict(QUESTIONS['depth'],
            instructions=f'Rate the reasoning the {role} needs to meet the checks. Ignore failure impact.',
            criteria=['Check or locate one explicit fact', 'Follow a familiar local pattern with clear requirements',
                      'Reconcile several cases, constraints or sources',
                      'Resolve competing requirements, cross-component interactions or recovery paths',
                      'Resolve novel system-wide tradeoffs with conflicting evidence'])
    if work == 'build' and task.get('rubric') == 'build-v1':
        questions['depth'] = dict(questions['depth'], criteria=BUILD_DEPTH.copy(),
            instructions='Rate the most demanding reasoning needed for a correct implementation and checks. '
                         'Consider unresolved decisions, interactions and complexity bounds. '
                         'Do not infer simplicity from brevity, file count or labels. Ignore failure impact.')
    elif 'rubric' in task:
        require(task['rubric'] == 'role-v1' and work in ROLE_DEPTH, 'Unsupported role rubric')
        questions['depth'] = dict(questions['depth'], criteria=ROLE_DEPTH[work].copy())
    if 'handoff' in task:
        handoff = task['handoff']
        require(isinstance(handoff, dict) and set(handoff) == {'settled', 'remaining'}
                and all(map(router.text, handoff.values())), 'Invalid role handoff')
        state['handoff'] = handoff.copy()
        depth = questions['depth']
        questions['depth'] = dict(depth, instructions=depth['instructions'] +
            ' Rate the remaining work for this role. Include implementing and verifying settled '
            'decisions where required. Exclude decisions already made by another role.')
    return dict(model='jev-1.14.0', state=state, questions=questions)


def minimum(body, result):
    require(isinstance(result, dict) and result.get('model') == body['model']
            and isinstance(result.get('answers'), dict)
            and result['answers'].keys() == body['questions'].keys(), 'Unexpected Jev result')
    answers = result['answers']
    for name, question in body['questions'].items():
        item = answers[name]
        require(isinstance(item, dict) and item.get('type') == question['type'], 'Invalid axis')
        p, confidence = item.get('probabilities'), item.get('confidence')
        criteria = question['criteria']
        keys = set(criteria) if name == 'domain' else set(map(str, range(len(criteria))))
        require(router.number(confidence) and 0 <= confidence <= 1 and isinstance(p, dict)
                and p.keys() == keys and all(router.number(v) and 0 <= v <= 1 for v in p.values())
                and math.isclose(sum(p.values()), 1, abs_tol=1e-5), 'Invalid axis distribution')
        if name == 'domain':
            choice = item.get('choice')
            require(router.text(choice) and choice in p and p[choice] == max(p.values()),
                    'Invalid primary domain')
        else:
            score = item.get('score')
            require(router.number(score) and 0 <= score <= len(criteria)-1
                    and math.isclose(score, sum(int(i)*v for i, v in p.items()), abs_tol=.07),
                    'Invalid depth or risk score')
    # Provisional policy. Moderate impact alone does not raise the tier.
    depth = answers['depth']
    risk = answers['risk']['probabilities']
    domain = answers['domain']['choice']
    work = body['state']['work']
    tier = min(4, 1 + int(depth['score'] + .5))
    if work in ('plan', 'design-review', 'review') or domain == 'repair':
        tier = max(2, tier)
    if risk['2'] >= .35 or depth['probabilities']['3'] + depth['probabilities']['4'] >= .5:
        tier = max(3, tier)
    # Keep ambiguous work out of the cheapest group.
    if depth['probabilities']['0'] < .8:
        tier = max(2, tier)
    return tier


def effective_floor(task, body, response):
    floor = minimum(body, response)
    return routing_tiers.target_tier(task) or floor


def choose(task, body, response):
    floor = effective_floor(task, body, response)
    rows = [r for r in eligible(task) if r['tier'] >= floor]
    if not rows:
        return None
    if 'assigned' in rows[0]:
        return router.choose(dict(task, candidates=rows), ['match'] * len(rows), task.get('gap_pp', 0))
    pair = pair_evidence.select(task, response['answers']['domain']['choice'], floor, rows)
    return dict(model=pair[0], effort=pair[1]) if pair else None
