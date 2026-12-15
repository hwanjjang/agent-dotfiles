"""Explicit, private SDLC reporting. See references/execution-records.md."""
import argparse
import base64
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid

if __package__:
    from . import sdlc_state as state
else:
    import sdlc_state as state

PREFIX = 'model-effort-router/v1'
TOKEN_FIELDS = {'input_tokens', 'output_tokens', 'cached_tokens', 'reasoning_tokens',
                'cache_write_tokens'}
aws_run = subprocess.run


def require(condition):
    if not condition:
        raise ValueError('Invalid private record, store or destination conflict')


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def encode(row):
    return json.dumps(row, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def opaque(value):
    require(isinstance(value, str) and str(uuid.UUID(value)) == value
            and uuid.UUID(value).version in (4, 5))
    return value


def keys(row, required, optional=()):
    require(isinstance(row, dict) and set(required) <= row.keys() <= set(required) | set(optional))


def valid_time(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z', value))
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def validate(row):
    common = {'version', 'kind', 'id', 'at'}
    require(isinstance(row, dict) and type(row.get('version')) is int and row['version'] == 1)
    opaque(row['id'])
    valid_time(row['at'])
    if row['kind'] == 'evaluation':
        keys(row, common | {'execution', 'outcome', 'method'}, {'supersedes'})
        require(opaque(row['execution']) != row['id'])
        require(row['outcome'] in ('accepted', 'rejected', 'unverified'))
        require(row['method'] in ('test', 'review', 'user', 'integration', 'manual'))
        if 'supersedes' in row:
            require(opaque(row['supersedes']) not in (row['execution'], row['id']))
        return
    common.update(('task', 'stage', 'origin'))
    opaque(row['task'])
    require(row['origin'] in ('live', 'pilot', 'synthetic'))
    require(row['stage'] in state.STAGES + ('design-review',))
    if row['kind'] == 'stage':
        keys(row, common | {'decision', 'iteration'})
        require(row['decision'] in ('PROCEED', 'BLOCKED', 'NEEDS_HUMAN'))
        require(type(row['iteration']) is int and 1 <= row['iteration'] <= max(state.LIMITS))
        return
    require(row['kind'] == 'execution')
    keys(row, common | {'comparison', 'category', 'status', 'model', 'effort', 'mode',
                        'artifact', 'usage', 'cost_usd', 'cost_basis'},
         TOKEN_FIELDS | {'duration_ms', 'retry_of', 'route_digest', 'iteration'})
    opaque(row['comparison'])
    require(row['status'] in ('completed', 'failed', 'cancelled', 'blocked'))
    require(row['category'] in ('feature', 'bug', 'test', 'docs', 'refactor', 'operations',
                                'analysis', 'review', 'other'))
    require(row['model'] == 'unknown' or re.fullmatch(
        r'(?:claude|codex|antigravity)/(?:gpt-|claude-|gemini-)[a-z0-9][a-z0-9._-]{0,80}', row['model']))
    require(row['effort'] in ('unknown', 'off', 'minimal', 'low', 'medium', 'high',
                              'xhigh', 'max', 'ultra', 'persistent'))
    require(row['mode'] in ('unknown', 'auto', 'full-access', 'bypassPermissions', 'plan', 'default'))
    require(row['usage'] in ('unknown', 'snapshot', 'attempt'))
    for k in TOKEN_FIELDS | {'duration_ms'}:
        if row.get(k) is not None:
            require(type(row[k]) is int and 0 <= row[k] < 2**63)
            require(k == 'duration_ms' or row['usage'] != 'unknown')
    cost = row['cost_usd']
    if row['cost_basis'] == 'unknown':
        require(cost is None)
    else:
        require(row['cost_basis'] in ('estimate', 'billed') and type(cost) in (float, int)
                and math.isfinite(cost) and cost >= 0)
    for k in ('artifact', 'route_digest'):
        if row.get(k) is not None:
            require(re.fullmatch('[0-9a-f]{64}', row[k]))
    if 'iteration' in row:
        require(type(row['iteration']) is int and 1 <= row['iteration'] <= max(state.LIMITS))
    if 'retry_of' in row:
        require(opaque(row['retry_of']) != row['id'])


def stage_row(manifest, root, task, stage, iteration):
    keys(manifest, {'version', 'task', 'origin'})
    namespace = uuid.UUID(opaque(manifest['task']))
    require(stage in state.STAGES and type(iteration) is int and iteration > 0)
    saved = state.load(root, task)
    history = saved['stages'][stage]['history']
    require(iteration <= len(history))
    item = history[iteration-1]
    receipt = item.get('receipt')
    require(item['iteration'] == iteration and isinstance(receipt, dict)
            and receipt['iteration'] == iteration and item.get('finished_at'))
    identity = encode([task, saved['created_at'], stage, iteration]).decode()
    return dict(manifest, kind='stage', id=str(uuid.uuid5(namespace, identity)), stage=stage,
                iteration=iteration, at=item['finished_at'].replace('+00:00', 'Z'),
                decision=receipt['decision'])


def private(path, directory=False):
    require(path.is_absolute() and path.resolve(strict=True) == path)
    require(not any((p / '.git').exists() for p in (path, *path.parents)))
    info = path.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077)
    require(path.is_dir() if directory else path.is_file() and info.st_nlink == 1)


def read(path):
    private(path)
    require(path.stat().st_size <= 16384)
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def destination(store):
    cfg = read(store / 'destination.json')
    keys(cfg, {'bucket', 'owner', 'region', 'profile'})
    for key, pattern in [('bucket', '[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]'),
                         ('owner', '[0-9]{12}'), ('region', '[a-z][a-z0-9-]{4,40}'),
                         ('profile', '[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}')]:
        require(re.fullmatch(pattern, cfg[key]))
    return cfg


def deliver(store, cfg, data):
    row = json.loads(data, object_pairs_hook=unique)
    validate(row)
    require(data == encode(row))
    key = f"{PREFIX}/{row['kind']}s/{row['id']}.json"
    checksum = base64.b64encode(hashlib.sha256(data).digest()).decode()
    common = ['--bucket', cfg['bucket'], '--expected-bucket-owner', cfg['owner'],
              '--key', key, '--region', cfg['region'], '--profile', cfg['profile'],
              '--output', 'json', '--no-cli-pager']
    env = dict(os.environ, AWS_IGNORE_CONFIGURED_ENDPOINT_URLS='true',
               AWS_CLI_AUTO_PROMPT='off', AWS_MAX_ATTEMPTS='2')
    env.pop('TYPESAFE_API_KEY', None)

    def aws(action, *args):
        return aws_run(['aws', 's3api', action, *common, *args], timeout=20, check=True,
                       env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL).stdout

    with tempfile.NamedTemporaryFile(dir=store) as body:
        body.write(data)
        body.flush()
        try:
            aws('put-object', '--body', body.name, '--content-type', 'application/json',
                '--if-none-match', '*', '--server-side-encryption', 'aws:kms',
                '--checksum-sha256', checksum)
        except subprocess.SubprocessError:
            # A duplicate or timeout may already have committed the exact bytes.
            pass
    head = json.loads(aws('head-object', '--checksum-mode', 'ENABLED'))
    require(isinstance(head, dict) and head.get('ChecksumSHA256') == checksum
            and head.get('ServerSideEncryption') == 'aws:kms')


def check_append(conn, row):
    """The comparison, including the submitted execution, must be one complete chain."""
    predecessors = {row['id']: row.get('retry_of')}
    for body, in conn.execute('SELECT body FROM events'):
        item = json.loads(body, object_pairs_hook=unique)
        if item.get('comparison') == row['comparison']:
            require(all(item[k] == row[k] for k in ('task', 'origin', 'stage')))
            predecessors[item['id']] = item.get('retry_of')
    tails = predecessors.keys() - predecessors.values()
    require(len(tails) == 1)
    cursor, = tails
    # Visit every execution exactly once, ending at the root.
    while cursor is not None:
        require(cursor in predecessors)
        cursor = predecessors.pop(cursor)
    require(not predecessors)


def table_exists(conn, table):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (table,)).fetchone() is not None


class SessionEvidenceError(ValueError):
    pass


class SessionConflict(ValueError):
    pass


def prepare_session(row, path):
    # The offline converter also uses the v1 record validator.
    if __package__:
        from . import session_usage
    else:
        import session_usage

    require(row['kind'] == 'execution' and row['usage'] == row['cost_basis'] == 'unknown')
    source = read(path)
    claim = None
    if isinstance(source, dict) and source.keys() == {'before', 'after'}:
        try:
            requests, claim = session_usage.collect_slice(row['model'], row['effort'], source)
            measured = session_usage.with_estimate(row, requests)
        except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError, RecursionError):
            raise SessionEvidenceError from None
        identity = claim.session_hash
    else:
        requests = session_usage.collect(row['model'], source)
        measured = session_usage.with_estimate(row, requests)
        identity = session_usage.session_hash(row['model'].split('/')[0], source['session_id'])
    return measured, (identity, encode(requests), claim)


def create_session_bindings(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS session_bindings (execution TEXT PRIMARY KEY, '
                 'session_hash TEXT NOT NULL UNIQUE, requests BLOB NOT NULL)')


def install_slice_guard(conn):
    create_session_bindings(conn)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS reject_whole_session_with_slices
        BEFORE INSERT ON session_bindings
        WHEN EXISTS (SELECT 1 FROM session_slices WHERE session_hash = NEW.session_hash)
        BEGIN
            SELECT RAISE(ABORT, 'Session claim conflict');
        END
    """)


def bind_session(conn, execution, binding, replay):
    identity, requests, claim = binding
    if claim is None:
        if not replay and table_exists(conn, 'session_slices') and conn.execute(
                'SELECT 1 FROM session_slices WHERE session_hash=?', (identity,)).fetchone():
            raise SessionConflict
        create_session_bindings(conn)
        if not replay:
            conn.execute('INSERT OR IGNORE INTO session_bindings VALUES (?, ?, ?)',
                         (execution, identity, requests))
        require(conn.execute('SELECT session_hash, requests FROM session_bindings WHERE execution=?',
                             (execution,)).fetchone() == (identity, requests))
        return

    if not table_exists(conn, 'session_slices'):
        conn.execute('CREATE TABLE session_slices (execution TEXT PRIMARY KEY, '
                     'session_hash TEXT NOT NULL, model TEXT NOT NULL, start INTEGER NOT NULL, '
                     'end INTEGER NOT NULL, start_proof BLOB NOT NULL, end_proof BLOB NOT NULL, '
                     'requests BLOB NOT NULL)')
        conn.execute('CREATE INDEX session_slices_hash ON session_slices(session_hash)')
        install_slice_guard(conn)
    start, start_proof = claim.before
    end, end_proof = claim.after
    values = (identity, claim.model, start, end, encode(start_proof), encode(end_proof), requests)
    if replay:
        found = conn.execute('SELECT session_hash, model, start, end, start_proof, end_proof, '
                             'requests FROM session_slices WHERE execution=?', (execution,)).fetchone()
        if found != values:
            raise SessionConflict
        return
    if conn.execute('SELECT 1 FROM session_bindings WHERE session_hash=?', (identity,)).fetchone():
        raise SessionConflict
    claims = conn.execute(
        'SELECT model, start, end, start_proof, end_proof FROM session_slices WHERE session_hash=?',
        (identity,)).fetchall()
    for model, old_start, old_end, left, right in claims:
        try:
            proven = claim.proves(model, [old_start, json.loads(left)]) and claim.proves(
                model, [old_end, json.loads(right)])
        except ValueError:
            raise SessionConflict from None
        if not proven:
            raise SessionConflict
    if any(start < old_end and old_start < end for _, old_start, old_end, _, _ in claims):
        raise SessionConflict
    conn.execute('INSERT INTO session_slices VALUES (?, ?, ?, ?, ?, ?, ?, ?)', (execution, *values))


def bind_evaluation(conn, row, evidence, *, replay):
    def target(identity):
        found = conn.execute('SELECT body FROM events WHERE id=?', (identity,)).fetchone()
        require(found is not None)
        return json.loads(found[0], object_pairs_hook=unique)

    require(target(row['execution'])['kind'] == 'execution')
    if 'supersedes' in row:
        predecessor = row['supersedes']
        previous = target(predecessor)
        require(previous['kind'] == 'evaluation' and previous['execution'] == row['execution'])
        if not replay:
            require(not any(json.loads(body, object_pairs_hook=unique).get('supersedes') == predecessor
                            for body, in conn.execute('SELECT body FROM events')))
    conn.execute('CREATE TABLE IF NOT EXISTS evaluation_evidence (evaluation TEXT PRIMARY KEY, '
                 'evidence_sha256 TEXT NOT NULL)')
    conn.execute('INSERT OR IGNORE INTO evaluation_evidence VALUES (?, ?)', (row['id'], evidence))
    require(conn.execute('SELECT evidence_sha256 FROM evaluation_evidence WHERE evaluation=?',
                         (row['id'],)).fetchone() == (evidence,))


def enqueue(conn, row, *, session=None, evidence=None):
    data = encode(row)
    existing = conn.execute('SELECT body FROM events WHERE id=?', (row['id'],)).fetchone()
    require(existing is None or existing == (data,))
    replay = existing is not None
    if not replay and row['kind'] == 'execution':
        check_append(conn, row)
    if session is not None:
        bind_session(conn, row['id'], session, replay)
    if evidence is not None:
        bind_evaluation(conn, row, evidence, replay=replay)
    if not replay:
        conn.execute('INSERT INTO events(id,body) VALUES (?,?)', (row['id'], data))


def finish_execution(row, started_at):
    require(row is not None and row['kind'] == 'execution'
            and row['usage'] == row['cost_basis'] == 'unknown')
    elapsed = valid_time(row['at']) - valid_time(started_at)
    require(elapsed >= timedelta(0))
    duration = elapsed // timedelta(milliseconds=1)
    require('duration_ms' not in row or row['duration_ms'] == duration)
    return dict(row, duration_ms=duration)


def usage_coverage(attempts):
    reasons = {}
    bases = set()
    measured = missing = 0
    for row in attempts:
        if row['usage'] == 'unknown':
            reasons['usage-unavailable'] = 'Check finalized boundaries and counters.'
        elif row['usage'] == 'snapshot':
            reasons['snapshot-only'] = 'Supply finalized attempt usage.'
        elif row['cost_basis'] == 'unknown':
            reasons['cost-unavailable'] = 'Check rate support.'
        else:
            bases.add(row['cost_basis'])
            measured += 1
            continue
        missing += 1
    if len(bases) > 1:
        reasons['mixed-cost-basis'] = 'Compare costs on a common basis.'
    return dict(measured=measured, missing=missing, reasons=reasons)


def finish_coverage(conn, row):
    attempts = []
    for body, in conn.execute('SELECT body FROM events'):
        event = json.loads(body, object_pairs_hook=unique)
        if (event['kind'] == 'execution' and event['task'] == row['task']
                and event['origin'] == row['origin']):
            validate(event)
            attempts.append(event)
    return usage_coverage(attempts)


def process(store, event=None, *, stage=None, offline=False, limit=4, strict_chain=False,
            session_source=None, evaluation_evidence=None, started_at=None, evaluation=None):
    private(store, directory=True)
    cfg = destination(store)
    require(type(limit) is int and 1 <= limit <= 32)
    row = None
    if event is not None:
        row = read(event)
        if stage:
            row = stage_row(row, *stage)
        else:
            require(isinstance(row, dict) and row.get('kind') in ('execution', 'evaluation'))
        validate(row)
    finishing = started_at is not None
    assessment = None
    if finishing:
        row = finish_execution(row, started_at)
        offline = True
        require((evaluation is None) == (evaluation_evidence is None))
        if evaluation is not None:
            assessment = read(evaluation)
            validate(assessment)
            require(assessment['kind'] == 'evaluation' and assessment['execution'] == row['id'])
            require(valid_time(assessment['at']) >= valid_time(row['at']))
    else:
        require(evaluation is None)
    session = evidence = None
    if session_source is not None:
        require(row is not None)
        row, session = prepare_session(row, session_source)
        validate(row)
    if evaluation_evidence is not None:
        subject = assessment if finishing else row
        require(subject is not None and subject['kind'] == 'evaluation')
        private(evaluation_evidence)
        require(evaluation_evidence.stat().st_size > 0)
        with evaluation_evidence.open('rb') as stream:
            evidence = hashlib.file_digest(stream, 'sha256').hexdigest()
    require(not strict_chain or (row is not None and row['kind'] == 'execution'))

    db = store / 'outbox.sqlite3'
    try:
        db.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        pass
    private(db)
    with closing(sqlite3.connect(db, timeout=5)) as conn:
        with conn:
            conn.execute('CREATE TABLE IF NOT EXISTS target (id INTEGER PRIMARY KEY, config BLOB)')
            conn.execute('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, body BLOB, '
                         'sent INTEGER DEFAULT 0, tries INTEGER DEFAULT 0)')
            # This write serializes lineage, bindings and canonical event writes.
            conn.execute('INSERT OR IGNORE INTO target VALUES (1, ?)', (encode(cfg),))
            require(conn.execute('SELECT config FROM target WHERE id=1').fetchone()[0] == encode(cfg))
            if table_exists(conn, 'session_slices'):
                install_slice_guard(conn)
            if row:
                enqueue(conn, row, session=session, evidence=None if finishing else evidence)
            if assessment is not None:
                enqueue(conn, assessment, evidence=evidence)
            if finishing:
                coverage = finish_coverage(conn, row)

        sent = 0
        if not offline:
            batch = conn.execute('SELECT id,body FROM events WHERE sent=0 ORDER BY tries,rowid LIMIT ?',
                                 (limit,)).fetchall()
            for identity, body in batch:
                try:
                    require(json.loads(body)['id'] == identity)
                    deliver(store, cfg, body)
                except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
                    with conn:
                        conn.execute('UPDATE events SET tries=tries+1 WHERE id=?', (identity,))
                else:
                    with conn:
                        conn.execute('UPDATE events SET sent=1 WHERE id=?', (identity,))
                    sent += 1
        pending = conn.execute('SELECT count(*) FROM events WHERE sent=0').fetchone()[0]
        summary = dict(id=row['id'] if row else None, delivered=sent, pending=pending)
        if finishing:
            summary.update(duration_ms=row['duration_ms'], usage=row['usage'],
                           assessment=assessment['outcome'] if assessment is not None else 'pending',
                           coverage=coverage)
        return summary


class PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, 'Invalid arguments. Use --help for accepted commands and options.\n')


def main():
    parser = PrivateArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('command', choices=('record', 'stage', 'flush', 'finish'))
    parser.add_argument('--store', type=Path, required=True)
    parser.add_argument('--event', type=Path)
    parser.add_argument('--started-at', help='Required UTC start time for finish')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--strict-chain', action='store_true',
                        help='Legacy execution-only option. Every new execution is checked.')
    parser.add_argument('--session-source', type=Path, help='Reviewed local dedicated source or checkpoint pair')
    parser.add_argument('--evaluation', type=Path, help='Explicit evaluation record for finish')
    parser.add_argument('--evaluation-evidence', type=Path, help='Private evidence supporting an explicit evaluation')
    parser.add_argument('--limit', type=int, default=4)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--task')
    parser.add_argument('--stage')
    parser.add_argument('--iteration', type=int)
    a = parser.parse_args()
    binding = (a.root, a.task, a.stage, a.iteration)
    finishing = a.command == 'finish'
    try:
        require(bool(a.event) == (a.command != 'flush'))
        require(all(v is not None for v in binding) if a.command == 'stage'
                else all(v is None for v in binding))
        require(not a.offline or a.command != 'flush')
        if finishing:
            # argparse otherwise keeps the last value when an option repeats.
            options = [arg.partition('=')[0] for arg in sys.argv[1:] if arg.startswith('--')]
            present = set(options)
            allowed = {'--store', '--event', '--started-at', '--session-source',
                       '--evaluation', '--evaluation-evidence'}
            require(a.started_at is not None and len(options) == len(present) and present <= allowed)
        else:
            require(a.started_at is None and a.evaluation is None)
            require(a.command == 'record' or (a.session_source is None and a.evaluation_evidence is None))
        summary = process(a.store, a.event, stage=binding if a.command == 'stage' else None,
                          offline=a.offline, limit=a.limit, strict_chain=a.strict_chain,
                          session_source=a.session_source, evaluation_evidence=a.evaluation_evidence,
                          started_at=a.started_at, evaluation=a.evaluation)
    except SessionEvidenceError:
        print('Check session identity, finalized boundaries, counters and supported rates. '
              'Correct the evidence or record unknown usage.', file=sys.stderr)
        return 2
    except SessionConflict:
        print('Session claim conflict. Reconcile the existing claim before recording.', file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, KeyError, ValueError, TypeError, AttributeError, OverflowError, RecursionError):
        print('Check private inputs, committed history, store permissions and identity conflicts.',
              file=sys.stderr)
        return 2
    print(json.dumps(summary))
    return 1 if summary['pending'] and not (a.offline or finishing) else 0


if __name__ == '__main__':
    sys.exit(main())
