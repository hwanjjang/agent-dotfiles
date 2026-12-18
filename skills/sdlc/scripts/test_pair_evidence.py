import copy
import unittest
from datetime import date

import pair_evidence as evidence
import route_assignment as route
from test_grouped_routing import task, response
from test_route_assignment import six_tier_task


def fixture():
    t = task()
    first = t['candidates'][1]
    other = dict(first, model='claude/claude-sonnet-5-5')
    t['candidates'].append(other)
    panel = dict(source='https://example.org/bench', revision='abc', unit='prompt',
                 results=[dict(model=row['model'], effort='medium', score=s, usd=p,
                               fallback='unspecified')
                          for row, s, p in [(first, 71, .1), (other, 85, .3)]])
    t.update(pool='all-pairs-v1', evidence=dict(version=1, role='build', domain='logic',
             as_of='2026-12-14', expires='2027-01-01', external=[panel]))
    return t


class EvidenceTests(unittest.TestCase):
    def test_external_local_only_and_scoped(self):
        t = fixture()
        self.assertNotIn('evidence', route.prepare(t)['state'])
        self.assertEqual(route.decide(t, response(1))['model'], 'claude/claude-sonnet-5-5')
        self.assertEqual(route.decide(t, response(1, domain='visual'))['model'], 'codex/gpt-6.1-terra')
        self.assertEqual(route.decide(t, response(0))['effort'], 'low')
        self.assertEqual(route.decide(t, response(3))['model'], 'codex/gpt-6.3-astra')
        t['candidates'][-1]['remainingPct'] = 0
        self.assertEqual(route.decide(t, response(1))['model'], 'codex/gpt-6.1-terra')

    def test_six_tier_evidence_stays_within_ordinary_eligible_options(self):
        t = fixture()
        t.update(pool='all-pairs-v2')
        t['candidates'][2:4] = []
        self.assertEqual(route.decide(t, response(1))['model'], 'claude/claude-sonnet-5-5')
        t['candidates'].pop()
        self.assertEqual(route.decide(t, response(1))['model'], 'codex/gpt-6.1-terra')
        for context in (dict(unresolved_tier=4), dict(evaluation_tier=6)):
            upper = six_tier_task('build', **context)
            upper['evidence'] = t['evidence']
            with self.assertRaises(ValueError):
                route.prepare(upper)

    def test_internal_results_outrank_index_and_hold(self):
        t = fixture()
        items = [dict(model=r['model'], effort='medium', outcomes={'a': True, 'b': False}, total=p)
                 for r, p in zip(t['evidence']['external'][0]['results'], [1, 2])]
        t['evidence']['local'] = dict(tier=2, revision='frozen', results=items)
        self.assertEqual(route.decide(t, response(1))['model'], 'codex/gpt-6.1-terra')
        items[0]['outcomes']['a'] = False
        self.assertEqual(route.decide(t, response(1))['model'], 'claude/claude-sonnet-5-5')
        items[1]['outcomes']['a'] = False
        self.assertIsNone(route.decide(t, response(1)))
        items[1]['outcomes'].pop('b')
        with self.assertRaises(ValueError):
            route.prepare(t)

    def test_no_stale_or_ambiguous_evidence(self):
        t = fixture()
        t["evidence"]["version"] = 2
        evidence.fresh(t, date(2026, 12, 15))
        with self.assertRaises(ValueError):
            evidence.fresh(t, date(2027, 1, 2))
        for field, value in [('version', 3), ('role', 'review'), ('domain', 'bad')]:
            bad = copy.deepcopy(t)
            bad['evidence'][field] = value
            with self.assertRaises(ValueError):
                route.prepare(bad)
        t['evidence']['external'][0]['results'][0]['usd'] = float('nan')
        with self.assertRaises(ValueError):
            route.prepare(t)

    def test_cost_guard_and_legacy_replay(self):
        t = fixture()
        with self.assertRaises(ValueError):
            evidence.fresh(t, date(2026, 12, 15))
        t['evidence']['version'] = 2
        evidence.fresh(t, date(2026, 12, 15))
        challenger = t['evidence']['external'][0]['results'][1]
        def selected():
            return route.decide(t, response(1))['model']
        self.assertEqual(selected(), 'codex/gpt-6.1-terra')
        challenger.update(score=71, usd=.08)
        self.assertEqual(selected(), 'claude/claude-sonnet-5-5')
        challenger['score'] = 70
        self.assertEqual(selected(), 'codex/gpt-6.1-terra')
        challenger.update(score=90, fallback='on')
        self.assertEqual(selected(), 'codex/gpt-6.1-terra')
        challenger.update(score=90, fallback='off')
        self.assertEqual(selected(), 'claude/claude-sonnet-5-5')

    def test_duplicate_source_and_future_date(self):
        t = fixture()
        t['evidence']['version'] = 2
        with self.assertRaises(ValueError):
            evidence.fresh(t, date(2026, 12, 11))
        t['evidence']['external'] *= 2
        with self.assertRaises(ValueError):
            route.prepare(t)
