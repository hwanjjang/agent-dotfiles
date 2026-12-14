import unittest
from unittest.mock import patch
from scripts import assignment_pool as pool, paseo_pair_catalog as catalog


def entry(model, efforts=('low', 'medium', 'high'), **other):
    return dict(dict(model=model, efforts=list(efforts), remainingPct=30,
                     modeCeiling='full-access', reviewOnly=False), **other)


class AssignmentPool(unittest.TestCase):
    def setUp(self):
        self.rows = [entry('codex/gpt-6-luna'), entry('codex/gpt-6.1-terra'),
                     entry('antigravity/gemini-4-neon'),
                     entry('claude/claude-fable-5-2', modeCeiling='bypassPermissions', reviewOnly=True)]

    def test_both_pools_and_review_vendor(self):
        active = pool.audit(self.rows, 'plan')
        self.assertEqual(len(active['candidates']), 9)
        self.assertEqual(len(active['excluded']), 3)
        self.assertEqual(active['excluded'][0]['reason'], 'review-only')
        self.assertEqual(len(pool.audit(self.rows, 'plan', explore=True)['candidates']), 12)
        review = pool.audit(self.rows, 'review', 'openai', 'anthropic')
        self.assertEqual(len(review['candidates']), 3)
        self.assertEqual(review['candidates'][0]['model'], 'claude/claude-fable-5-2')
        with self.assertRaises(ValueError):
            pool.audit(self.rows, 'review', 'anthropic', 'anthropic')

    def test_exclusions_and_coverage(self):
        self.rows[0]['remainingPct'] = 0
        self.rows[1]['modeCeiling'] = 'auto'
        self.rows[2]['remainingPct'] = None
        self.rows.append(entry('codex/gpt-7-sol'))
        self.rows.append(entry('codex/gpt-6.2-sol', efforts=[]))
        a = pool.audit(self.rows, 'build')
        self.assertEqual(a['candidates'], [])
        self.assertEqual({r['reason'] for r in a['excluded']},
                         {'no-quota', 'unknown-quota', 'mode', 'review-only', 'unrated-release', 'unresolved'})
        with self.assertRaises(ValueError):
            pool.audit(self.rows * 2, 'build')

    def test_missing_pair_is_visible_at_refresh(self):
        a = pool.audit(self.rows, 'build', reserve=5)
        task = dict(kind='build', strategy='grouped-v1', pool=pool.VERSION,
                    candidates=a['candidates'], reserve_pct=5)
        with patch.object(catalog, 'snapshot', return_value=self.rows):
            catalog.validate({}, task)
            with self.assertRaises(ValueError):
                catalog.validate({}, dict(task, candidates=task['candidates'][1:]))
            task['candidates'][0]['tier'] = 4
            with self.assertRaises(ValueError):
                catalog.validate({}, task)

    def test_reserved_manual_and_effort(self):
        rows = [entry('codex/gpt-6-luna', remainingPct=4),
                entry('codex/gpt-6.1-terra', explicitBuilderOnly=True),
                entry('codex/gpt-6.2-sol', efforts=['mystery'])]
        self.assertEqual({r['reason'] for r in pool.audit(rows, 'build', reserve=5)['excluded']},
                         {'reserve', 'manual-only', 'unrated-effort'})

    def test_cold_start_effort_and_minimum_tier(self):
        rows = self.rows + [entry("claude/claude-haiku-5-5", modeCeiling="bypassPermissions")]
        choices = pool.audit(rows, "build")["candidates"]
        self.assertEqual(choices[0]["effort"], "low")
        self.assertEqual(next(x for x in choices if x["tier"] == 2)["effort"], "medium")
        self.assertIn("high", {x["effort"] for x in choices if x["tier"] == 2})
        self.assertEqual(choices, pool.audit(list(reversed(rows)), "build")["candidates"])

    @patch.object(catalog, "paseo")
    def test_no_silent_loss_of_unresolved_family(self, run):
        run.return_value = []
        rows = catalog.snapshot({"workers": [{"model": "codex/gpt-6-luna"}]})
        self.assertEqual(pool.audit(rows, "build")["excluded"][0]["reason"], "unresolved")
