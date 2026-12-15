"""Standard API text-token equivalents, independent of reported charges."""
from decimal import Decimal
import json
from pathlib import Path
import re

CARD = json.loads((Path(__file__).resolve().parent.parent / 'assets/text-rates.json').read_bytes(),
                  parse_float=Decimal)
LAUNCHERS = {'gpt': {'codex'}, 'claude': {'claude', 'antigravity'}, 'gemini': {'antigravity'}}


def estimate(model, requests):
    """Input buckets are mutually exclusive. Output includes billed reasoning exactly once."""
    client, _, name = model.partition('/')
    if (name not in CARD['rates'] or client not in LAUNCHERS.get(name.split('-')[0], set())
            or not isinstance(requests, list) or not requests):
        raise ValueError('Unsupported model or missing per-request usage')
    total = Decimal(0)
    for request in requests:
        if (not isinstance(request, dict) or request.keys() != set(CARD['columns'])
                or any(type(v) is not int or not 0 <= v <= 10**10 for v in request.values())
                or not any(request.values())):
            raise ValueError('Expected disjoint text token counts')
        counts = [request[k] for k in CARD['columns']]
        rates = CARD['rates'][name]
        rule = CARD['long_prompt'].get(name)
        if rule and sum(counts[:-1]) > rule['above']:
            rates = rule['rates']
        for count, rate in zip(counts, rates, strict=True):
            if count:
                if rate is None:
                    raise ValueError('Unsupported cache operation')
                total += count * rate
    return total / 1_000_000


def overhead(value):
    tokens = []
    if isinstance(value, dict) and set(value) == {'other_usd', 'jev_input_tokens'}:
        tokens = value['jev_input_tokens']
        value = value['other_usd']
    if (not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,12})?', value)
            or not isinstance(tokens, list) or any(type(v) is not int or not 0 < v <= 10**10 for v in tokens)):
        raise ValueError('Invalid overhead')
    return Decimal(value) + sum(tokens) * CARD['jev']['input'] / 1_000_000


def validate(data, rows):
    if (not isinstance(data, dict) or set(data) != {'attempts', 'overhead_usd'}
            or not all(isinstance(x, dict) for x in data.values())
            or not data['attempts'].keys() <= rows['execution'].keys()):
        raise ValueError('Invalid estimate manifest')
    owners = {}
    for kind in ('execution', 'stage'):
        for r in rows[kind].values():
            if owners.setdefault(r['task'], r['origin']) != r['origin']:
                raise ValueError('Ambiguous task origin')
    for task, value in data['overhead_usd'].items():
        if task not in owners:
            raise ValueError('Unknown task')
        overhead(value)


def rollup(data, items, tasks, counts):
    missing = sum(e['id'] not in data['attempts'] for e in items)
    fees = data['overhead_usd']
    unknown = sum(t not in fees for t in tasks)
    known = sum((estimate(e['model'], data['attempts'][e['id']])
                 for e in items if e['id'] in data['attempts']), Decimal(0))
    ratio = None
    if (counts['accepted'] and not counts['invalid_tasks'] and not counts['unverified']
            and not missing and not unknown):
        ratio = str((known + sum(overhead(fees[t]) for t in tasks)) / counts['accepted'])
    return dict(estimated_per_accepted_usd=ratio, missing_usage=missing, missing_overhead=unknown,
                rate_date=CARD['as_of'],
                known_token_estimate_usd=str(known) if missing < len(items) else None)
