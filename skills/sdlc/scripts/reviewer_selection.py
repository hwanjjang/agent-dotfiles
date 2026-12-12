"""Resolve paired reviewers offline or check a direct code review snapshot."""
import argparse
import json
from pathlib import Path
import re
import sys

import sdlc_state as state


def attribution(review, task):
    """Render the publication-safe fields of an already checked review."""
    rows = [('builder', review['author'])]
    rows.extend(('reviewer', r) for r in review['attempts'] if r['status'] == 'complete')
    result = []
    for role, run in rows:
        values = dict(task=task, role=role, model=run['model'], effort=run['effort'], head=review['head'])
        state.require(all(isinstance(v, str) and re.fullmatch(r'[a-zA-Z0-9_./#-]+', v)
                          for v in values.values()), 'Use safe public attribution fields')
        result.append('AI-Execution: ' + ' '.join(f'{k}={v}' for k, v in values.items()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('plan').add_argument('author')
    check = commands.add_parser('check')
    check.add_argument('--historical-v1', action='store_true', help='Audit an archived v1 review only')
    check.add_argument('--attribution', metavar='TASK', help='Render checked v2 execution lines')
    check.add_argument('--root', type=Path, required=True)
    check.add_argument('--snapshot', type=Path, required=True)
    check.add_argument('--review', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == 'plan':
            result = state.reviewer_plan(args.author)
        else:
            snapshot = state.read_json(args.snapshot)
            review = state.read_json(args.review)
            if not all(state.is_commit_sha(snapshot.get(key)) for key in ('head', 'base_sha')):
                raise state.GateError('Pin both commits in the direct review snapshot')
            state.validate_paired_review(args.root, snapshot, review,
                                         state.LEGACY_PAIR if args.historical_v1 else state.PAIRED_POLICY)
            if args.attribution is not None:
                state.require(not args.historical_v1, 'Archived reviews have incomplete attribution')
                print('\n'.join(attribution(review, args.attribution)))
                return 0
            result = {'valid': True, 'candidate': review['candidate'], 'scope': 'recorded evidence only'}
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
