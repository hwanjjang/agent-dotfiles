"""Reviewed, role-specific prior comparisons for the opt-in grouped pilot."""
from datetime import date
from fractions import Fraction

if __package__:
    from . import routing_tiers
    from .model_effort_router import number, require, text
else:
    import routing_tiers
    from model_effort_router import number, require, text


def key(row):
    return row['model'], row['effort']


def fresh(task, today=None):
    if 'evidence' in task:
        data = task['evidence']
        require(data['version'] == 2, 'Score-first evidence is replay only')
        require(date.fromisoformat(data['as_of']) <= (today or date.today())
                <= date.fromisoformat(data['expires']), 'Refresh evidence before dispatch')


def validate(task, domains, measured):
    if 'evidence' not in task:
        return
    require(routing_tiers.target_tier(task) is None, 'Prior evidence panels are for ordinary routes')
    data = task['evidence']
    fields = {'version', 'role', 'domain', 'as_of', 'expires', 'external'}
    require(task.get('pool') in (routing_tiers.POOL, routing_tiers.SIX_TIER_POOL)
            and not measured and isinstance(data, dict)
            and set(data) in (fields, fields | {'local'}) and type(data['version']) is int
            and data['version'] in (1, 2) and data['role'] == task['kind'] and data['domain'] in domains
            and date.fromisoformat(data['as_of']) <= date.fromisoformat(data['expires'])
            and isinstance(data['external'], list) and (data['external'] or 'local' in data),
            'Invalid evidence binding')
    sources = set()
    for panel in data['external']:
        require(set(panel) == {'source', 'revision', 'unit', 'results'}
                and text(panel['source']) and panel['source'].startswith('https://')
                and panel['source'] not in sources and panel['unit'] in ('task', 'prompt')
                and text(panel['revision']), 'Invalid benchmark source')
        sources.add(panel['source'])
        for item in distinct(panel):
            require(set(item) == {'model', 'effort', 'score', 'usd', 'fallback'}
                    and item['fallback'] in ('on', 'off', 'unspecified')
                    and number(item['score']) and 0 <= item['score'] <= 100
                    and number(item['usd']) and item['usd'] > 0, 'Invalid external metric')
    if 'local' in data:
        panel = data['local']
        require(set(panel) == {'tier', 'revision', 'results'} and text(panel['revision'])
                and type(panel['tier']) is int and 1 <= panel['tier'] <= 4,
                'Missing local evaluation protocol')
        cases = None
        for item in distinct(panel):
            require(set(item) == {'model', 'effort', 'outcomes', 'total'}
                    and number(item['total']) and item['total'] > 0, 'Missing complete cost')
            results = item['outcomes']
            require(isinstance(results, dict) and results
                    and all(text(k) and type(v) is bool for k, v in results.items())
                    and (cases is None or cases == results.keys()), 'Unmatched local cases')
            cases = results.keys()


def distinct(panel):
    seen = set()
    require(isinstance(panel['results'], list) and len(panel['results']) >= 2,
            'Expected a comparison')
    for row in panel['results']:
        require(isinstance(row, dict) and all(map(text, key(row))) and key(row) not in seen,
                'Duplicate or missing pair')
        seen.add(key(row))
        yield row


def select(task, domain, floor, rows):
    """Compare only eligible pairs. Return the provisional default outside coverage."""
    default = min(rows, key=lambda row: row['tier'])
    data = task.get('evidence')
    if not data or data['domain'] != domain:
        return key(default)
    eligible = {key(row) for row in rows}
    local = data.get('local')
    if local and local['tier'] == floor:
        matched = [r for r in local['results'] if key(r) in eligible]
        ranked = []
        for row in matched:
            passed = sum(row['outcomes'].values())
            if passed:
                ranked.append((-passed, Fraction(str(row['total'])) / passed, key(row)))
        if matched and not ranked:
            return None
        if len(matched) >= 2:
            return min(ranked)[2]
    # Compare a common external workload within the provisional tier and effort budget.
    # An alternative launcher or an automatic model fallback is a separate configuration.
    limits = ('low', 'medium', 'high')
    peers = {key(r) for r in rows if r['tier'] == default['tier']
             and r['effort'] in limits[:default['tier']]}
    if key(default) in peers:
        for panel in data['external']:
            options = [r for r in panel['results'] if key(r) in peers and r['fallback'] != 'on']
            if len(options) >= 2 and any(key(r) == key(default) for r in options):
                if data['version'] == 1:  # Historical replay only.
                    return key(min(options, key=lambda r: (-r['score'], r['usd'], key(r))))
                baseline = next(r for r in options if key(r) == key(default))
                peers = [r for r in options if r['score'] >= baseline['score']
                         and r['usd'] <= baseline['usd']]
                return key(min(peers, key=lambda r: (r['usd'], -r['score'], r is not baseline, key(r))))
    return key(default)
