"""Versioned pair ratings and assignment limits, available to standalone replay."""

if __package__:
    from .model_effort_router import require
else:
    from model_effort_router import require

POOL = 'all-pairs-v1'
SIX_TIER_POOL = 'all-pairs-v2'
TRANSITION_KEYS = {'unresolved_tier', 'evaluation_tier'}
LOCAL_KEYS = TRANSITION_KEYS | {'evaluation_model', 'builder_provider'}
BUILDER_PROVIDERS = ('openai', 'anthropic', 'google', 'none')

# Provisional low, medium and high bands. These are capability hypotheses.
BANDS = {
    'gpt-6-luna': (1, 1, 2), 'claude-haiku-5-5': (1, 1, 2),
    'gpt-6.1-terra': (1, 2, 3), 'claude-sonnet-5-5': (1, 2, 3),
    'gemini-4-hydrogen': (1, 2, 3),
    'gpt-6.2-sol': (2, 3, 4), 'gemini-4-neon': (2, 3, 4),
    'claude-opus-5-5': (2, 3, 4), 'gpt-6.3-astra': (2, 3, 4),
    'claude-fable-5-2': (2, 3, 4), 'gemini-4-carbon': (2, 3, 4),
}
EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent']

STANDARD_FOUR = {'gpt-6.2-sol', 'claude-opus-5-5', 'gemini-4-neon'}
EVALUATION_RELEASES = {'astra': 'gpt-6.3-astra', 'fable': 'claude-fable-5-2'}
RESERVED_EFFORT = {5: 'xhigh', 6: 'max'}


def rate(model, effort, *, six_tier=False):
    band = BANDS.get(model.split('/')[1])
    if band is None or effort not in EFFORTS:
        return None
    rank = EFFORTS.index(effort)
    if six_tier and band[-1] == 4:
        return (*band, 5, 6, 6, 6)[rank]
    return band[min(2, rank)]


def target_tier(task, *, fresh=False):
    """Validate local controls and resolve the host's explicit transition."""
    keys = TRANSITION_KEYS & task.keys()
    if 'evaluation_model' in task:
        pin = task['evaluation_model']
        require('evaluation_tier' in keys and isinstance(pin, str) and pin in EVALUATION_RELEASES,
                'Use --evaluation-model astra or fable with --evaluation-tier')
    build_retry = task.get('kind') == 'build' and 'unresolved_tier' in keys
    if 'builder_provider' in task:
        require(build_retry and task['builder_provider'] in BUILDER_PROVIDERS,
                'Use a declared builder provider only on an unresolved build retry')
    if not keys:
        return None
    require(task.get('pool') == SIX_TIER_POOL and task.get('simulation', False) is False
            and len(keys) == 1, 'Use one tier modifier with the six-tier pool outside simulation')
    if 'unresolved_tier' in keys:
        prior = task['unresolved_tier']
        require(type(prior) is int and prior in (4, 5, 6), 'Invalid unresolved tier')
        require(prior < 6, 'Unresolved tier 6: stop and reassess the specification')
        # Older records bind the candidate order without a provider declaration.
        require(not fresh or not build_retry or 'builder_provider' in task,
                'Declare --builder-provider for retained changes or none for a clean build retry')
        return prior + 1
    tier = task['evaluation_tier']
    require(type(tier) is int and tier in RESERVED_EFFORT, 'Invalid evaluation tier')
    return tier


def matches_evaluation(task, model):
    pin = task.get('evaluation_model')
    return pin is None or model.split('/')[1] == EVALUATION_RELEASES[pin]


def matches_builder(task, provider):
    return task.get('builder_provider') in (None, 'none', provider)


def assignable(model, effort, tier, target):
    """Apply the exhaustive upper-pair lists after rating the pair."""
    release = model.split('/')[1]
    if target is not None:
        return tier == target and release in EVALUATION_RELEASES.values() and effort == RESERVED_EFFORT[target]
    return tier < 4 or (tier == 4 and release in STANDARD_FOUR and effort == 'high')
