"""Resolve paired reviewers offline or check a direct code review snapshot."""
import argparse
import json
from pathlib import Path
import sys

import sdlc_state as state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('plan').add_argument('author')
    check = commands.add_parser('check')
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
            state.validate_paired_review(args.root, snapshot, review)
            result = {'valid': True, 'candidate': review['candidate'], 'scope': 'recorded evidence only'}
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
