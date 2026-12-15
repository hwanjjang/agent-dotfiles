"""Capture explicit usage boundaries or export a private text-cost manifest."""
import argparse
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

if __package__:
    from . import execution_report, text_cost
else:
    import execution_report
    import text_cost


class UsageError(ValueError):
    pass


def check(condition):
    if not condition:
        raise UsageError('Check session identity, finalized boundaries, counters and supported rates.')


def counts(data, *keys):
    values = [data.get(key) for key in keys]
    check(all(type(v) is int and v >= 0 for v in values))
    return values


def bucket(uncached, read, output, short=0, long=0):
    return dict(uncached=uncached, read=read, output=output, write_short=short, write_long=long)


def claude_bucket(usage):
    raw, read, written, out = counts(usage, 'input_tokens', 'cache_read_input_tokens',
                                     'cache_creation_input_tokens', 'output_tokens')
    short, long = counts(usage['cache_creation'], 'ephemeral_5m_input_tokens',
                         'ephemeral_1h_input_tokens')
    check(short + long == written)
    return bucket(raw, read, out, short, long)


def claude(events, sid, model):
    requests = {}
    messages = {}
    last = None
    for event in events:
        if event['type'] != 'assistant':
            continue
        msg = event['message']
        rid, mid = event.get('requestId'), msg.get('id')
        check(event['sessionId'] == sid and msg['model'] == model and rid and mid
              and not event.get('isSidechain') and not event.get('isApiErrorMessage'))
        check(messages.setdefault(mid, rid) == rid)
        entry = (mid, claude_bucket(msg['usage']))
        check(requests.setdefault(rid, entry) == entry)
        last = msg.get('stop_reason')
    check(last == 'end_turn')
    return [item for _, item in requests.values()]


CODEX_COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens',
                  'reasoning_output_tokens', 'cache_write_input_tokens', 'total_tokens')


def codex_bucket(info, previous, total):
    check(info.get('last_usage_includes_reasoning') is True)
    last = counts(info['last_token_usage'], *CODEX_COUNTERS)
    check([p + n for p, n in zip(previous, last)] == total)
    raw, read, out, reasoning, write, combined = last
    check(read <= raw and reasoning <= out and not write and raw + out == combined)
    return bucket(raw - read, read, out)


def codex(events, sid, model):
    previous = [0] * len(CODEX_COUNTERS)
    result = []
    identified = matched = in_turn = False
    before = 0
    for event in events:
        kind = event['type']
        payload = event.get('payload')
        if kind == 'session_meta':
            check(not identified and payload['id'] == sid)
            identified = True
        elif kind == 'turn_context':
            check(in_turn and payload['model'] == model)
            matched = True
        elif kind == 'event_msg':
            tag = payload['type']
            if tag == 'task_started':
                check(identified and not in_turn)
                before = len(result)
                in_turn, matched = True, False
            elif tag == 'task_complete':
                check(in_turn and matched and len(result) > before)
                in_turn = matched = False
            elif tag == 'turn_aborted':
                raise ValueError('Aborted turn')
            elif tag == 'token_count' and payload.get('info') is not None:
                info = payload['info']
                total = counts(info['total_token_usage'], *CODEX_COUNTERS)
                if total == previous:
                    continue
                check(matched)
                result.append(codex_bucket(info, previous, total))
                previous = total
    check(not in_turn and result)
    return result


def gemini_counters(report, sid, model, reasoning):
    """ccusage 20.1.3 Antigravity session totals include thoughts in totalTokens only."""
    check(model.startswith('gemini-') and model not in text_cost.CARD['long_prompt'])
    check(type(reasoning) is int and reasoning >= 0)
    matches = [row for row in report['sessions'] if row['sessionId'] == sid]
    check(len(matches) == 1 and matches[0]['modelsUsed'] == [model])
    raw, read, visible, write, total = counts(matches[0], 'inputTokens', 'cacheReadTokens',
                                             'outputTokens', 'cacheCreationTokens', 'totalTokens')
    check(not write and raw + read + visible + reasoning == total)
    return [raw, read, visible, reasoning, write, total]


def gemini_bucket(counters):
    raw, read, visible, reasoning, _, _ = counters
    return bucket(raw, read, visible + reasoning)


def antigravity(report, sid, model, reasoning):
    return [gemini_bucket(gemini_counters(report, sid, model, reasoning))]


def decode(data):
    return json.loads(data, object_pairs_hook=execution_report.records.unique)


def source_path(pair, source):
    launcher, model = pair.split('/')
    fields = {'session_id', 'path'}
    if launcher == 'antigravity':
        fields.add('reasoning_tokens')
    check(isinstance(source, dict) and source.keys() == fields
          and isinstance(source['session_id'], str) and source['session_id']
          and isinstance(source['path'], str))
    path = Path(source['path'])
    check(path.is_file())
    return launcher, model, source['session_id'], path


def collect(pair, source):
    launcher, model, sid, path = source_path(pair, source)
    with path.open('rb') as stream:
        if launcher == 'antigravity':
            return antigravity(decode(stream.read()), sid, model, source['reasoning_tokens'])
        return {'codex': codex, 'claude': claude}[launcher](map(decode, stream), sid, model)


def session_hash(launcher, sid):
    return hashlib.sha256(execution_report.records.encode([launcher, sid])).hexdigest()


def observed_effort(data, effort):
    return all(data.get(key) in (None, effort) for key in ('effort', 'reasoning_effort'))


def claude_user_content(event):
    content = event['message']['content']
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}]
    check(isinstance(content, list) and content and all(
        isinstance(item, dict) and isinstance(item.get('type'), str)
        and (item['type'] != 'text' or isinstance(item.get('text'), str))
        for item in content))
    return content


def claude_abort(event, content):
    return (event.get('subtype') in ('turn_aborted', 'api_error')
            or event.get('isApiErrorMessage')
            or (event['type'] == 'result' and event.get('subtype') != 'success')
            or any(item['type'] == 'text' and item['text'].startswith('[Request interrupted by user')
                   for item in content))


def claude_entry(message):
    return (message['id'], message['model'], message.get('stop_reason'), message['usage'])


def claude_slice(events, sid, model, effort, start, *, suffix=b''):
    requests, messages = {}, {}
    claimed = set()
    result = []
    identified = clean = awaiting_tool = False
    for index, event in enumerate(events):
        if index == start:
            check(identified and clean)
        inside = index >= start
        if 'sessionId' in event:
            check(event['sessionId'] == sid)
            identified = True
        kind = event['type']
        check(isinstance(kind, str) and kind and (not inside or not event.get('isSidechain')))
        content = claude_user_content(event) if kind == 'user' else []
        if claude_abort(event, content):
            check(not inside)
            clean = kind == 'user' or event.get('subtype') == 'turn_aborted'
            awaiting_tool = False
        elif kind == 'system' and event.get('subtype') == 'init':
            check(identified and index == 0)
            clean = True
        elif kind == 'user':
            if inside and awaiting_tool:
                check(any(item['type'] == 'tool_result' for item in content))
            clean = awaiting_tool = False
        elif kind == 'assistant':
            msg = event['message']
            rid, mid = event.get('requestId'), msg.get('id')
            check(event.get('sessionId') == sid and not event.get('isSidechain')
                  and all(isinstance(key, str) and key for key in (rid, mid)))
            check(messages.setdefault(mid, rid) == rid)
            ending = msg.get('stop_reason')
            if inside:
                check(msg['model'] == model and observed_effort(event, effort)
                      and observed_effort(msg, effort) and ending in ('end_turn', 'tool_use'))
            entry = claude_entry(msg)
            if rid in requests:
                check(requests[rid] == entry)
                continue
            check(not inside or not awaiting_tool)
            requests[rid] = entry
            clean = ending == 'end_turn'
            awaiting_tool = ending == 'tool_use'
            if inside:
                claimed.add(rid)
                result.append(claude_bucket(msg['usage']))
    check(identified and clean)

    # A writer may have appended another fragment after the captured boundary.
    # Validate the final line even without a newline so torn records fail closed.
    for line in suffix.splitlines():
        event = decode(line)
        if event.get('type') != 'assistant':
            continue
        rid, msg = event.get('requestId'), event.get('message')
        mid = msg.get('id') if isinstance(msg, dict) else None
        known_request = messages.get(mid) if isinstance(mid, str) else None
        claimed_request = isinstance(rid, str) and rid in claimed
        if claimed_request or known_request in claimed:
            check(claimed_request and known_request == rid
                  and event.get('sessionId') == sid and not event.get('isSidechain')
                  and not claude_abort(event, []) and observed_effort(event, effort)
                  and observed_effort(msg, effort) and requests[rid] == claude_entry(msg))
    return result


def codex_slice(events, sid, model, effort, start):
    previous = [0] * len(CODEX_COUNTERS)
    baseline = previous
    delta = previous.copy()
    identified = in_turn = matched = counted = False
    turn_id = None
    result = []
    for index, event in enumerate(events):
        if index == start:
            check(identified and not in_turn)
            baseline = previous
        inside = index >= start
        kind, payload = event['type'], event.get('payload')
        if kind == 'session_meta':
            check(not identified and payload['id'] == sid)
            identified = True
        elif kind == 'turn_context':
            check(in_turn and payload.get('turn_id') == turn_id and bool(payload['model']))
            check(not inside or (payload['model'] == model and observed_effort(payload, effort)))
            matched = True
        elif kind == 'event_msg':
            tag = payload['type']
            if tag == 'task_started':
                check(identified and not in_turn)
                turn_id = payload.get('turn_id')
                in_turn, matched, counted = True, False, False
            elif tag in ('task_complete', 'turn_aborted'):
                check(in_turn and payload.get('turn_id') == turn_id)
                check((not inside and tag == 'turn_aborted')
                      or (tag == 'task_complete' and matched and counted))
                in_turn = False
            elif tag == 'token_count' and payload.get('info') is not None:
                info = payload['info']
                total = counts(info['total_token_usage'], *CODEX_COUNTERS)
                if total == previous:
                    continue
                check(in_turn and matched)
                request = codex_bucket(info, previous, total)
                if inside:
                    result.append(request)
                    last = counts(info['last_token_usage'], *CODEX_COUNTERS)
                    delta = [p + n for p, n in zip(delta, last, strict=True)]
                previous, counted = total, True
    check(identified and not in_turn)
    if start < len(events):
        check(previous == [p + n for p, n in zip(baseline, delta, strict=True)])
    return result


def prefix_proof(data, offset):
    check(type(offset) is int and 0 < offset <= len(data) and data[offset-1] == 10)
    return hashlib.sha256(memoryview(data)[:offset]).hexdigest()


NATIVE_READERS = {'claude': claude_slice, 'codex': codex_slice}


def native_events(data, before, after):
    lead = data[:before].splitlines()
    return list(map(decode, lead + data[before:after].splitlines())), len(lead)


def capture_checkpoint(pair, source):
    launcher, model, sid, path = source_path(pair, source)
    check(model in text_cost.CARD['rates']
          and launcher in text_cost.LAUNCHERS[model.split('-')[0]])
    if launcher == 'antigravity':
        vector = gemini_counters(decode(path.read_bytes()), sid, model, source['reasoning_tokens'])
        return dict(version=1, model=pair, session_hash=session_hash(launcher, sid),
                    anchor=[vector[-1], vector])
    data = path.read_bytes()
    digest = prefix_proof(data, len(data))
    events, start = native_events(data, len(data), len(data))
    NATIVE_READERS[launcher](events, sid, model, None, start)
    return dict(version=1, model=pair, session_hash=session_hash(launcher, sid),
                anchor=[len(data), digest], path=str(path.resolve()))


def checkpoint(path, pair):
    row = execution_report.records.read(Path(path))
    launcher = pair.split('/')[0]
    fields = {'version', 'model', 'session_hash', 'anchor'}
    if launcher != 'antigravity':
        fields.add('path')
    check(isinstance(row, dict) and row.keys() == fields and type(row['version']) is int
          and row['version'] == 1 and row['model'] == pair)
    check(isinstance(row['session_hash'], str) and len(row['session_hash']) == 64
          and all(c in '0123456789abcdef' for c in row['session_hash']))
    check(isinstance(row['anchor'], list) and len(row['anchor']) == 2
          and type(row['anchor'][0]) is int and 0 <= row['anchor'][0] < 2**63)
    if launcher == 'antigravity':
        coordinate, vector = row['anchor']
        check(isinstance(vector, list) and len(vector) == 6
              and all(type(n) is int and n >= 0 for n in vector))
        check(vector[-1] == coordinate == sum(vector[:-1]) and vector[-2] == 0)
    else:
        check(isinstance(row['path'], str) and Path(row['path']).is_absolute())
    return row


@dataclass(frozen=True)
class Slice:
    session_hash: str
    model: str
    before: list
    after: list
    data: bytes | None

    def proves(self, other_model, other):
        offset, proof = other
        if self.data is not None:
            return prefix_proof(self.data, offset) == proof
        return self.model == other_model and all(
            ordered_vectors(anchor, other) for anchor in (self.before, self.after))


def ordered_vectors(left, right):
    if left[0] == right[0]:
        return left[1] == right[1]
    if left[0] > right[0]:
        left, right = right, left
    return all(a <= b for a, b in zip(left[1], right[1], strict=True))


def collect_slice(pair, effort, source):
    before, after = (checkpoint(source[key], pair) for key in ('before', 'after'))
    launcher, model = pair.split('/')
    identity = after['session_hash']
    first, last = before['anchor'], after['anchor']
    check(identity == before['session_hash'] and first[0] < last[0])
    data = None
    if launcher == 'antigravity':
        check(model.startswith('gemini-') and model not in text_cost.CARD['long_prompt']
              and ordered_vectors(first, last))
        requests = [gemini_bucket([b - a for a, b in zip(first[1], last[1], strict=True)])]
    else:
        data = Path(after['path']).read_bytes()
        check(all(prefix_proof(data, anchor[0]) == anchor[1] for anchor in (first, last)))
        events, start = native_events(data, first[0], last[0])
        if launcher == 'codex':
            identities = [event['payload']['id'] for event in events if event['type'] == 'session_meta']
        else:
            identities = {event['sessionId'] for event in events if 'sessionId' in event}
        check(len(identities) == 1)
        sid = next(iter(identities))
        check(isinstance(sid, str) and sid and session_hash(launcher, sid) == identity)
        if launcher == 'claude':
            requests = claude_slice(events, sid, model, effort, start, suffix=data[last[0]:])
        else:
            requests = codex_slice(events, sid, model, effort, start)
    return requests, Slice(identity, pair, first, last, data)


def with_estimate(row, requests):
    cost = float(text_cost.estimate(row['model'], requests))
    totals = {key: sum(item[key] for item in requests) for key in text_cost.CARD['columns']}
    written = totals['write_short'] + totals['write_long']
    measured = {key: value for key, value in row.items()
                if key not in execution_report.records.TOKEN_FIELDS}
    return dict(measured, usage='attempt', cost_basis='estimate', cost_usd=cost,
                input_tokens=totals['uncached'] + totals['read'] + written,
                cached_tokens=totals['read'], cache_write_tokens=written,
                output_tokens=totals['output'])


def convert(executions, sources):
    attempts = {}
    seen = set()
    check(isinstance(sources, dict) and sources and sources.keys() <= executions.keys())
    for key, source in sources.items():
        pair = executions[key]['model']
        sid = source['session_id']
        check(isinstance(sid, str) and sid and sid not in seen)
        seen.add(sid)
        items = collect(pair, source)
        text_cost.estimate(pair, items)
        attempts[key] = items
    return dict(attempts=attempts, overhead_usd={})


def export_bound(executions, store):
    records = execution_report.records
    records.private(store, directory=True)
    db = store / 'outbox.sqlite3'
    records.private(db)
    attempts = {}
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as conn:
        conn.execute('BEGIN')
        for table in ('session_bindings', 'session_slices'):
            if not records.table_exists(conn, table):
                continue
            for identity, buckets, body in conn.execute(
                    f'SELECT execution, requests, body FROM {table} LEFT JOIN events ON id = execution'):
                if identity in executions:
                    row = executions[identity]
                    requests = decode(buckets)
                    check(identity not in attempts
                          and body == records.encode(row) == records.encode(with_estimate(row, requests)))
                    attempts[identity] = requests
    return dict(attempts=attempts, overhead_usd={})


def checkpoint_command(argv):
    records = execution_report.records
    parser = records.PrivateArgumentParser(prog='session_usage.py checkpoint', allow_abbrev=False)
    parser.add_argument('--model', required=True)
    parser.add_argument('--session-source', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        output = capture_checkpoint(args.model, records.read(args.session_source))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, OSError):
        parser.exit(2, 'Check session identity, finalized boundaries, counters and supported rates.\n')
    print(json.dumps(output, sort_keys=True))


def main():
    argv = sys.argv[1:]
    options = argv[:argv.index('--')] if '--' in argv else argv
    if argv[:1] == ['checkpoint'] and any(
            arg.partition('=')[0] in ('--model', '--session-source') for arg in options[1:]):
        checkpoint_command(argv[1:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('sources', type=Path, nargs='?')
    parser.add_argument('--store', type=Path, help='Export the outbox bindings for this snapshot')
    args = parser.parse_args()
    if (args.sources is None) == (args.store is None):
        parser.error('Choose a sources manifest or --store')
    try:
        rows, _ = execution_report.load(args.snapshot)
        if args.store is not None:
            output = export_bound(rows['execution'], args.store)
        else:
            output = convert(rows['execution'], decode(args.sources.read_bytes()))
    except (execution_report.Inconsistent, ValueError, TypeError, KeyError, AttributeError,
            OverflowError, RecursionError, OSError, sqlite3.Error):
        parser.error('Check snapshot, session bindings, supported formats and usage completeness')
    print(json.dumps(output, sort_keys=True))


if __name__ == '__main__':
    main()
