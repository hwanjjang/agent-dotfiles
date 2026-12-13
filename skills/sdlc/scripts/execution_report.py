"""Report execution outcomes per model and effort from a local record snapshot."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

if __package__:
    from . import execution_records as records
else:
    import execution_records as records

USAGE = 'usage: execution_report.py SNAPSHOT'
# Not taken from the module docstring, which Python drops at optimization level 2.
DESCRIPTION = 'Report execution outcomes per model and effort from a local record snapshot.'
KINDS = {'executions': 'execution', 'evaluations': 'evaluation', 'stages': 'stage'}
ORIGINS = ('live', 'pilot', 'synthetic')
FIELDS = ('model', 'effort', 'category', 'stage', 'mode')
LIMIT = 16384
UUID = re.compile('[0-9a-f]{8}(?:-?[0-9a-f]{4}){3}-?[0-9a-f]{12}')


class Inconsistent(Exception):
    """The snapshot cannot be analyzed; the only argument is a reason code."""


def entries(path):
    with os.scandir(path) as found:
        return sorted(found, key=lambda entry: entry.name)


def load(snapshot):
    """Return the validated rows per kind and the digest of the files they came from."""
    try:
        # Without "." and ".." a link passed as link/. is seen as a link. The given path
        # must still name that directory, because ".." after a link leads elsewhere.
        given, snapshot = snapshot, os.path.abspath(snapshot)
        if os.path.islink(snapshot) or not os.path.samefile(given, snapshot):
            raise Inconsistent('layout')
        directories = entries(snapshot)
        if ([d.name for d in directories] != sorted(KINDS)
                or not all(d.is_dir(follow_symlinks=False) for d in directories)):
            raise Inconsistent('layout')
        files = [(d.name, f) for d in directories for f in entries(d.path)]
        if not all(f.is_file(follow_symlinks=False)
                   and f.stat(follow_symlinks=False).st_size <= LIMIT for _, f in files):
            raise Inconsistent('layout')
    except OSError:
        raise Inconsistent('layout') from None

    rows = {kind: {} for kind in KINDS.values()}
    lines = []
    for directory, file in files:
        try:
            data = Path(file.path).read_bytes()
            row = json.loads(data, object_pairs_hook=records.unique)
            records.validate(row)
            records.require(data == records.encode(row) and file.name == row['id'] + '.json'
                            and row['kind'] == KINDS[directory])
            # A model name is printed as a group field, so it must not carry a record ID.
            records.require(row['kind'] != 'execution' or not UUID.search(row['model']))
        except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
            raise Inconsistent('record') from None
        rows[row['kind']][row['id']] = row
        lines.append(f'{directory}/{file.name} {hashlib.sha256(data).hexdigest()}\n')
    if len(set().union(*rows.values())) != len(files):
        raise Inconsistent('duplicate-id')
    return rows, hashlib.sha256(''.join(sorted(lines)).encode('ascii')).hexdigest()


def chains(members, field):
    """Return the members as root-first chains along field, or None for a fork or a cycle."""
    following = {}
    for row in members:
        if field in row:
            if row[field] in following:
                return None
            following[row[field]] = row
    found = []
    for row in members:
        if field not in row:
            chain = [row]
            while chain[-1]['id'] in following:
                chain.append(following[chain[-1]['id']])
            found.append(chain)
    return found if sum(map(len, found)) == len(members) else None


def link(rows):
    """Return each comparison as its attempts in order, paired with their outcomes."""
    executions, evaluations = rows['execution'], rows['evaluation']

    def check(condition, reason):
        if not condition:
            raise Inconsistent(reason)

    def grouped(items, field):
        groups = {}
        for identity in sorted(items):
            groups.setdefault(items[identity][field], []).append(items[identity])
        return groups

    check(all(e['execution'] in executions for e in evaluations.values()), 'orphan-evaluation')
    for row in executions.values():
        if 'retry_of' in row:
            target = executions.get(row['retry_of'])
            check(target and all(target[k] == row[k] for k in ('task', 'comparison', 'origin')),
                  'retry-link')
    comparisons = grouped(executions, 'comparison').values()
    for members in comparisons:
        check(len({(row['task'], row['origin']) for row in members}) == 1, 'comparison-scope')
    attempts = [chains(members, 'retry_of') for members in comparisons]
    check(all(found and len(found) == 1 for found in attempts), 'retry-chain')
    for row in evaluations.values():
        if 'supersedes' in row:
            target = evaluations.get(row['supersedes'])
            check(target and target['execution'] == row['execution'], 'supersession-link')
    history = {identity: chains(members, 'supersedes')
               for identity, members in grouped(evaluations, 'execution').items()}
    check(None not in history.values(), 'supersession-chain')
    check(all(len(found) == 1 for found in history.values()), 'evaluation-conflict')

    def outcome(row):
        return history[row['id']][0][-1]['outcome'] if row['id'] in history else 'unverified'

    return [[(row, outcome(row)) for row in found[0]] for found in attempts]


def count(values, names):
    values = list(values)
    return {name: values.count(name) for name in names}


def measure(comparisons):
    """Return the metrics object of the given comparisons."""
    attempts = sorted((row for chain in comparisons for row, _ in chain),
                      key=lambda row: row['id'])
    durations = [row['duration_ms'] for row in attempts if type(row.get('duration_ms')) is int]
    basis = count((row['cost_basis'] for row in attempts), ('billed', 'estimate', 'unknown'))
    outcomes = ('accepted', 'rejected', 'unverified')
    final = count((chain[-1][1] for chain in comparisons), outcomes)
    total = per_accepted = None
    if attempts and len(attempts) in (basis['billed'], basis['estimate']):
        try:
            cost = math.fsum(row['cost_usd'] for row in attempts)
        except OverflowError:
            cost = math.inf
        if not math.isfinite(cost):
            raise Inconsistent('cost-overflow')
        total = round(cost, 6)
        if final['accepted']:
            per_accepted = round(cost / final['accepted'], 6)
    return dict(
        tasks=len({chain[0][0]['task'] for chain in comparisons}),
        comparisons=len(comparisons), attempts=len(attempts),
        retries=len(attempts) - len(comparisons),
        status=count((row['status'] for row in attempts),
                     ('completed', 'failed', 'cancelled', 'blocked')),
        first=count((chain[0][1] for chain in comparisons), outcomes), final=final,
        duration_ms=dict(known=len(durations), missing=len(attempts) - len(durations),
                         total=sum(durations)),
        cost=dict(basis=basis,
                  usage=count((row['usage'] for row in attempts),
                              ('attempt', 'snapshot', 'unknown')),
                  missing=basis['unknown'], total_usd=total, per_accepted_usd=per_accepted))


def report(snapshot):
    """Return the format 1 report of a consistent snapshot, or raise Inconsistent."""
    rows, digest = load(snapshot)
    comparisons = link(rows)
    origins = {}
    for origin in ORIGINS:
        groups = {}
        for chain in comparisons:
            first = chain[0][0]
            if first['origin'] == origin:
                groups.setdefault(tuple(first[field] for field in FIELDS), []).append(chain)
        origins[origin] = dict(
            summary=measure([chain for found in groups.values() for chain in found]),
            groups=[dict(zip(FIELDS, key), **measure(groups[key])) for key in sorted(groups)])
    return dict(format=1, input_sha256=digest,
                records={directory: len(rows[kind]) for directory, kind in KINDS.items()},
                origins=origins)


def write(stream, text):
    """Write one message and flush it; tell whether all of it left the process."""
    if stream is None:  # The caller closed that descriptor.
        return False
    try:
        stream.write(text + '\n')
        stream.flush()
    except (OSError, ValueError):
        # Python flushes once more at exit. Point the descriptor at the null device, so that
        # what is left in the buffer goes nowhere instead of failing a second time.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())
        except (OSError, ValueError):
            pass
        return False
    return True


def deliver(text):
    """Return the exit status for a result that goes to standard output."""
    if write(sys.stdout, text):
        return 0
    write(sys.stderr, 'Output incomplete: writing to standard output failed.')
    return 1


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    if arguments in (['-h'], ['--help']):
        return deliver(f'{USAGE}\n\n{DESCRIPTION}')
    separated = arguments[:1] == ['--']
    paths = arguments[1:] if separated else arguments
    if len(paths) != 1 or not separated and paths[0].startswith('-'):
        # Fixed text only, so no argument is ever repeated in the output.
        write(sys.stderr, USAGE)
        return 2
    try:
        result = report(paths[0])
    except Inconsistent as stop:
        write(sys.stderr, f'Snapshot inconsistent: {stop}. Reconcile before analysis.')
        return 2
    return deliver(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    # The same bytes whatever encoding or newline convention the environment sets.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding='utf-8', newline='\n')
    sys.exit(main())
