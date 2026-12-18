"""Audit every configured launcher/model/effort before grouped routing."""
import argparse
import json
from pathlib import Path

from skills.sdlc.scripts import route_assignment as route, routing_tiers, text_cost
from . import paseo_pair_catalog as catalog

VERSION = routing_tiers.POOL
BANDS, EFFORTS = routing_tiers.BANDS, routing_tiers.EFFORTS
_UNSET = object()


def reason(row, effort, review, author, vendor, reserve, explore, *, reserved=False):
    if not effort:
        return 'unresolved'
    if not review and row.get('reviewOnly') and not (explore or reserved):
        return 'review-only'
    if not review and row.get('explicitBuilderOnly'):
        return 'manual-only'
    name = row['model']
    family = route.provider(name)
    if review and family == author:
        return 'author'
    if review and family != vendor:
        return 'other-reviewer'
    if not catalog.mode_allowed(row):
        return 'mode'
    quota = row.get('remainingPct')
    if not route.router.number(quota) or not 0 <= quota <= 100:
        return 'unknown-quota'
    if not quota:
        return 'no-quota'
    if quota < reserve:
        return 'reserve'
    if name.split('/')[1] not in BANDS:
        return 'unrated-release'
    if effort not in EFFORTS:
        return 'unrated-effort'


def preference(row):
    # Fixed reference workload. No claim about the tokens an actual job will use.
    rate = text_cost.estimate(row['model'], [dict(uncached=1000, read=0,
                              write_short=0, write_long=0, output=200)])
    effort = EFFORTS.index(row['effort'])
    # Flat per-token prices do not price the extra reasoning tokens. Keep
    # above-budget efforts available as fallbacks within the same band.
    excess = max(0, effort - min(row['tier'] - 1, 2))
    return row['tier'], excess, rate, effort, row['model']


def audit(rows, kind, author=None, provider=None, reserve=0, explore=False, *,
          six_tier=False, unresolved_tier=_UNSET, evaluation_tier=_UNSET,
          evaluation_model=_UNSET, builder_provider=_UNSET):
    version = routing_tiers.SIX_TIER_POOL if six_tier else VERSION
    local = {key: value for key, value in (
        ('unresolved_tier', unresolved_tier), ('evaluation_tier', evaluation_tier),
        ('evaluation_model', evaluation_model), ('builder_provider', builder_provider),
    ) if value is not _UNSET}
    target = routing_tiers.target_tier(dict(local, kind=kind, pool=version, simulation=explore), fresh=True)
    review = kind in ('review', 'design-review')
    if kind not in route.grouped.ROLES or not route.router.number(reserve) or not 0 <= reserve <= 100:
        raise ValueError('Invalid role or quota reserve')
    if review and (author not in route.FAMILIES or provider not in route.FAMILIES or author == provider):
        raise ValueError('Resolve independent reviewer provider')
    seen, allowed, excluded = set(), [], []
    for row in rows:
        name = row['model']
        if name in seen or len(set(row['efforts'])) != len(row['efforts']):
            raise ValueError('Duplicate catalog entry')
        seen.add(name)
        for effort in row['efforts'] or [None]:
            why = reason(row, effort, review, author, provider, reserve, explore,
                         reserved=target is not None)
            if why is None:
                band = routing_tiers.rate(name, effort, six_tier=six_tier)
                if six_tier and not routing_tiers.assignable(name, effort, band, target):
                    why = 'outside-tier-route'
                elif not routing_tiers.matches_evaluation(local, name):
                    why = 'evaluation-model'
                elif not routing_tiers.matches_builder(local, route.provider(name)):
                    why = 'builder-provider'
            if why:
                excluded.append(dict(model=name, effort=effort, reason=why))
                continue
            allowed.append(dict(model=name, effort=effort, tier=band,
                                remainingPct=row['remainingPct'], supported_efforts=row['efforts']))
    # Keep provisional ordering within each release. Replay uses the stored order.
    allowed.sort(key=preference)
    if target is not None:
        astra = routing_tiers.EVALUATION_RELEASES['astra']
        allowed.sort(key=lambda row: row['model'].split('/')[1] != astra)
    return dict(pool=version, kind=kind, author=author, provider=provider,
                reserve_pct=reserve, simulation=explore, candidates=allowed, excluded=excluded, **local)


def require_control_capacity(task, candidates):
    if not candidates:
        route.require('evaluation_model' not in task, 'No eligible pair for the evaluation model at this tier')
        route.require(task.get('builder_provider') in (None, 'none'),
                      'No eligible pair for the retained builder provider at this tier')


def check(config, task):
    version = task.get('pool')
    if version not in (VERSION, routing_tiers.SIX_TIER_POOL) or task.get('simulation', False) is not False:
        raise ValueError('Unknown pool or simulation')
    reserve = task.get('reserve_pct', 0)
    routing_tiers.target_tier(task, fresh=True)
    local = {key: task[key] for key in routing_tiers.LOCAL_KEYS & task.keys()}
    fresh = audit(catalog.snapshot(config), task['kind'], task.get('author'),
                  task.get('provider'), reserve, six_tier=version == routing_tiers.SIX_TIER_POOL,
                  **local)['candidates']
    require_control_capacity(task, fresh)
    prepared = task['candidates']
    fields = ('model', 'effort', 'tier', 'supported_efforts')

    def projection(rows):
        for row in rows:
            percent = row.get('remainingPct')
            if not route.router.number(percent) or not 0 < percent <= 100 or percent < reserve:
                raise ValueError('Refresh the complete ordered candidate pool')
        return [tuple(row[key] for key in fields) for row in rows]

    if not fresh or projection(fresh) != projection(prepared):
        raise ValueError('Refresh the complete ordered candidate pool')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('kind', choices=route.grouped.ROLES)
    parser.add_argument('--author', choices=route.FAMILIES)
    parser.add_argument('--provider', choices=route.FAMILIES)
    parser.add_argument('--reserve', type=float, default=0)
    parser.add_argument('--explore-review-only', action='store_true')
    parser.add_argument('--six-tier', action='store_true', help='Use the all-pairs-v2 policy')
    transition = parser.add_mutually_exclusive_group()
    transition.add_argument('--unresolved-tier', type=int, choices=(4, 5, 6), default=argparse.SUPPRESS,
                            help='Host attests the executed tier of the unresolved prior attempt')
    transition.add_argument('--evaluation-tier', type=int, choices=(5, 6), default=argparse.SUPPRESS,
                            help='Target an exact reserved tier for a separate evaluation')
    parser.add_argument('--evaluation-model', choices=routing_tiers.EVALUATION_RELEASES,
                        default=argparse.SUPPRESS, help='Pin an eligible release for --evaluation-tier')
    parser.add_argument('--builder-provider', choices=routing_tiers.BUILDER_PROVIDERS, default=argparse.SUPPRESS,
                        help='Verified vendor of all retained changes or none for a clean build retry')
    parser.add_argument('--task', type=Path, help='Fill a candidate-free assignment instead of printing the audit')
    args = parser.parse_args()
    context = {key: vars(args)[key] for key in routing_tiers.LOCAL_KEYS & vars(args).keys()}
    try:
        version = routing_tiers.SIX_TIER_POOL if args.six_tier else VERSION
        routing_tiers.target_tier(dict(context, kind=args.kind, pool=version,
                                       simulation=args.explore_review_only), fresh=True)
        rows = catalog.snapshot(route.router.read_json(args.config))
        result = audit(rows, args.kind, args.author, args.provider, args.reserve, args.explore_review_only,
                       six_tier=args.six_tier, **context)
        if args.task:
            task = route.router.read_json(args.task)
            if (not isinstance(task, dict) or result['simulation'] or task.get('kind') != args.kind
                    or task.get('author') != args.author or task.get('provider') != args.provider
                    or ({'strategy', 'pool', 'reserve_pct', 'simulation', 'candidates'}
                        | routing_tiers.LOCAL_KEYS) & task.keys()):
                raise ValueError('Expected a matching candidate-free brief')
            require_control_capacity(context, result['candidates'])
            task.update(strategy=route.grouped.STRATEGY, pool=result['pool'],
                        reserve_pct=args.reserve, candidates=result['candidates'], **context)
            route.prepare(task)
            result = task
        print(json.dumps(result))
    except route.router.Abstain as exc:
        parser.error(str(exc) if args.six_tier or context else 'Check inventory and role constraints')
    except (KeyError, ValueError, TypeError, OSError, OverflowError):
        parser.error('Check inventory and role constraints')


if __name__ == '__main__':
    main()
