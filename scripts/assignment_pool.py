"""Audit every configured launcher/model/effort before grouped routing."""
import argparse
import json
from pathlib import Path

from skills.sdlc.scripts import route_assignment as route, text_cost
from . import paseo_pair_catalog as catalog

VERSION = route.grouped.POOL
# Provisional capability bands for low, medium and high-or-higher effort.
# These are hypotheses to test against matched outcomes, never success rates.
BANDS = {
    'gpt-6-luna': (1, 1, 2), 'claude-haiku-5-5': (1, 1, 2),
    'gpt-6.1-terra': (1, 2, 3), 'claude-sonnet-5-5': (1, 2, 3),
    'gemini-4-hydrogen': (1, 2, 3),
    'gpt-6.2-sol': (2, 3, 4), 'gemini-4-neon': (2, 3, 4),
    'claude-opus-5-5': (2, 3, 4), 'gpt-6.3-astra': (2, 3, 4),
    'claude-fable-5-2': (2, 3, 4), 'gemini-4-carbon': (2, 3, 4),
}
EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent']


def reason(row, effort, review, author, vendor, reserve, explore):
    if not effort:
        return 'unresolved'
    if not review and row.get('reviewOnly') and not explore:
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


def audit(rows, kind, author=None, provider=None, reserve=0, explore=False):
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
            why = reason(row, effort, review, author, provider, reserve, explore)
            if why:
                excluded.append(dict(model=name, effort=effort, reason=why))
                continue
            band = BANDS[name.split('/')[1]][min(2, EFFORTS.index(effort))]
            allowed.append(dict(model=name, effort=effort, tier=band,
                                remainingPct=row['remainingPct'], supported_efforts=row['efforts']))
    return dict(pool=VERSION, kind=kind, author=author, provider=provider,
                reserve_pct=reserve, simulation=explore,
                candidates=sorted(allowed, key=preference), excluded=excluded)


def check(config, task):
    if task.get('pool') != VERSION or task.get('simulation', False):
        raise ValueError('Unknown pool or simulation')
    reserve = task.get('reserve_pct', 0)
    fresh = audit(catalog.snapshot(config), task['kind'], task.get('author'),
                  task.get('provider'), reserve)['candidates']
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
    parser.add_argument('--task', type=Path, help='Fill a candidate-free assignment instead of printing the audit')
    args = parser.parse_args()
    try:
        rows = catalog.snapshot(route.router.read_json(args.config))
        result = audit(rows, args.kind, args.author, args.provider, args.reserve, args.explore_review_only)
        if args.task:
            task = route.router.read_json(args.task)
            if (not isinstance(task, dict) or result['simulation'] or task.get('kind') != args.kind
                    or task.get('author') != args.author or task.get('provider') != args.provider
                    or {'strategy', 'pool', 'reserve_pct', 'simulation', 'candidates'} & task.keys()):
                raise ValueError('Expected a matching candidate-free brief')
            task.update(strategy=route.grouped.STRATEGY, pool=VERSION,
                        reserve_pct=args.reserve, candidates=result['candidates'])
            route.prepare(task)
            result = task
        print(json.dumps(result))
    except (KeyError, ValueError, TypeError, OSError, OverflowError):
        parser.error('Check inventory and role constraints')


if __name__ == '__main__':
    main()
