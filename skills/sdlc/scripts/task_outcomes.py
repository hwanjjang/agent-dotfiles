"""Offline audit of recorded costs and quality at task scope, separate from format 1."""
import argparse
from collections import defaultdict
import json
import math
import sys
from pathlib import Path

if __package__:
    from . import execution_report as report_v1, text_cost
else:
    import execution_report as report_v1, text_cost


def consensus(values):
    if 'rejected' in values:
        return 'rejected'
    if values and all(value == 'accepted' for value in values):
        return 'accepted'
    return 'unverified'


def evaluate(attempts, assessments, stages):
    """Independent evaluations must agree on a pass. Only explicit supersession retires one."""
    final = []
    for members in attempts.values():
        chains = report_v1.chains(members, 'retry_of')
        if not chains or len(chains) != 1 or len({m['stage'] for m in members}) != 1:
            return 'invalid_tasks'
        for item in chains[0]:
            history = report_v1.chains(assessments[item['id']], 'supersedes')
            if history is None:
                return 'invalid_tasks'
            outcome = consensus([chain[-1]['outcome'] for chain in history])
        if outcome == 'accepted' and item['status'] != 'completed':
            outcome = 'unverified'
        final.append(outcome)
    for events in stages.values():
        last = max(event['iteration'] for event in events)
        if any(e['decision'] != 'PROCEED' for e in events if e['iteration'] == last):
            final.append('unverified')
    return consensus(final)


def audit(rows, estimates=None):
    if estimates is not None:
        text_cost.validate(estimates, rows)
    executions = rows['execution']
    owners = defaultdict(set)
    tasks = defaultdict(lambda: defaultdict(list))
    stages = defaultdict(lambda: defaultdict(list))
    assessments = defaultdict(list)
    invalid = set()
    for item in executions.values():
        key = (item['origin'], item['task'])
        owners[item['comparison']].add(key)
        tasks[key][item['comparison']].append(item)
        if 'retry_of' in item:
            prev = executions.get(item['retry_of'])
            if not prev or prev['comparison'] != item['comparison']:
                invalid.add(key)
    for keys in owners.values():
        if len(keys) > 1:
            invalid.update(keys)
    for event in rows['stage'].values():
        stages[event['origin'], event['task']][event['stage']].append(event)
    for item in rows['evaluation'].values():
        ref = item['execution']
        if ref not in executions:
            raise report_v1.Inconsistent('orphan-evaluation')
        if 'supersedes' in item:
            prev = rows['evaluation'].get(item['supersedes'])
            if not prev or prev['execution'] != ref:
                raise report_v1.Inconsistent('supersession-link')
        assessments[ref].append(item)

    results = {}
    for origin in report_v1.ORIGINS:
        keys = sorted(k for k in tasks.keys() | stages.keys() if k[0] == origin)
        outcomes = ['invalid_tasks' if k in invalid else evaluate(tasks[k], assessments, stages[k])
                    for k in keys]
        counts = report_v1.count(outcomes, ('accepted', 'rejected', 'unverified', 'invalid_tasks'))
        items = [e for e in executions.values() if e['origin'] == origin]
        bases = {e['cost_basis'] for e in items}
        cost = None
        if (counts['accepted'] and not counts['invalid_tasks'] and not counts['unverified']
                and len(bases) == 1 and 'unknown' not in bases
                and all(e['usage'] == 'attempt' for e in items)):
            try:
                cost = math.fsum(e['cost_usd'] for e in items) / counts['accepted']
            except OverflowError:
                raise report_v1.Inconsistent('cost-overflow') from None
        results[origin] = dict(**counts, tasks=len(keys), attempts=len(items),
                               missing_cost=sum(e['cost_basis'] == 'unknown' for e in items),
                               missing_evaluation=sum(not assessments[e['id']] for e in items),
                               cost_bases=sorted(bases), recorded_per_accepted_usd=cost,
                               coverage=report_v1.records.usage_coverage(items))
        if estimates is not None:
            results[origin].update(text_cost.rollup(estimates, items, [t for _, t in keys], counts))
    return results


def report(snapshot, estimates=None):
    rows, digest = report_v1.load(snapshot)
    return dict(input_sha256=digest, **audit(rows, estimates))


class AuditArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        report_v1.write(2, self.format_usage().rstrip('\n'))
        raise SystemExit(2)


if __name__ == '__main__':
    parser = AuditArgumentParser(prog='task_outcomes.py', description=__doc__)
    parser.add_argument('snapshot')
    parser.add_argument('--estimates', type=Path)
    args = parser.parse_args()
    try:
        estimates = None
        if args.estimates:
            estimates = json.loads(args.estimates.read_bytes(), object_pairs_hook=report_v1.records.unique)
            if not isinstance(estimates, dict):
                raise ValueError('Invalid manifest')
        result = report(args.snapshot, estimates)
    except (ValueError, OSError, RecursionError):
        report_v1.write(2, 'Check text usage, rate coverage and overhead manifest.')
        sys.exit(2)
    except report_v1.Inconsistent as exc:
        report_v1.write(2, f'Snapshot inconsistent: {exc}. Reconcile before analysis.')
        sys.exit(2)
    sys.exit(report_v1.deliver(json.dumps(result, sort_keys=True, indent=2)))
