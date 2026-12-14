"""Build a private text-cost manifest from explicit single-attempt session sources."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import execution_report, text_cost
else:
    import execution_report
    import text_cost


def check(condition):
    if not condition:
        raise ValueError('Incomplete or inconsistent session usage')


def counts(data, *keys):
    values = [data.get(key) for key in keys]
    check(all(type(v) is int and v >= 0 for v in values))
    return values


def bucket(uncached, read, output, short=0, long=0):
    return dict(uncached=uncached, read=read, output=output, write_short=short, write_long=long)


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
        usage = msg['usage']
        raw, read, written, out = counts(usage, 'input_tokens', 'cache_read_input_tokens',
                                         'cache_creation_input_tokens', 'output_tokens')
        short, long = counts(usage['cache_creation'], 'ephemeral_5m_input_tokens',
                             'ephemeral_1h_input_tokens')
        check(short + long == written)
        entry = (mid, bucket(raw, read, out, short, long))
        check(requests.setdefault(rid, entry) == entry)
        last = msg.get('stop_reason')
    check(last == 'end_turn')
    return [item for _, item in requests.values()]


def codex(events, sid, model):
    keys = ('input_tokens', 'cached_input_tokens', 'output_tokens',
            'reasoning_output_tokens', 'cache_write_input_tokens', 'total_tokens')
    previous = [0] * len(keys)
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
                total = counts(info['total_token_usage'], *keys)
                if total == previous:
                    continue
                check(matched and info.get('last_usage_includes_reasoning') is True)
                last = counts(info['last_token_usage'], *keys)
                check([p + n for p, n in zip(previous, last)] == total)
                raw, read, out, reasoning, write, combined = last
                check(read <= raw and reasoning <= out and not write and raw + out == combined)
                result.append(bucket(raw - read, read, out))
                previous = total
    check(not in_turn and result)
    return result


def antigravity(report, sid, model, reasoning):
    """ccusage 20.1.3 Antigravity session totals include thoughts in totalTokens only."""
    check(model.startswith('gemini-') and model not in text_cost.CARD['long_prompt'])
    check(type(reasoning) is int and reasoning >= 0)
    matches = [row for row in report['sessions'] if row['sessionId'] == sid]
    check(len(matches) == 1 and matches[0]['modelsUsed'] == [model])
    raw, read, visible, write, total = counts(matches[0], 'inputTokens', 'cacheReadTokens',
                                             'outputTokens', 'cacheCreationTokens', 'totalTokens')
    check(not write and raw + read + visible + reasoning == total)
    return [bucket(raw, read, visible + reasoning)]


def decode(data):
    return json.loads(data, object_pairs_hook=execution_report.records.unique)


def convert(executions, sources):
    attempts = {}
    seen = set()
    check(isinstance(sources, dict) and sources and sources.keys() <= executions.keys())
    for key, source in sources.items():
        pair = executions[key]['model']
        launcher, model = pair.split('/')
        sid = source['session_id']
        check(isinstance(sid, str) and sid and sid not in seen)
        seen.add(sid)
        fields = {'session_id', 'path'}
        if launcher == 'antigravity':
            fields.add('reasoning_tokens')
        check(source.keys() == fields and isinstance(source['path'], str))
        path = Path(source['path'])
        check(path.is_file())
        with path.open('rb') as stream:
            if launcher == 'antigravity':
                items = antigravity(decode(stream.read()), sid, model, source['reasoning_tokens'])
            else:
                items = {'codex': codex, 'claude': claude}[launcher](map(decode, stream), sid, model)
        text_cost.estimate(pair, items)
        attempts[key] = items
    return dict(attempts=attempts, overhead_usd={})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('sources', type=Path)
    args = parser.parse_args()
    try:
        rows, _ = execution_report.load(args.snapshot)
        output = convert(rows['execution'], decode(args.sources.read_bytes()))
    except (execution_report.Inconsistent, ValueError, TypeError, KeyError, AttributeError,
            OverflowError, RecursionError, OSError):
        parser.error('Check snapshot, session bindings, supported formats and usage completeness')
    print(json.dumps(output, sort_keys=True))


if __name__ == '__main__':
    main()
