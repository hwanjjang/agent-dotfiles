from decimal import Decimal
import unittest
import text_cost as cost
import test_execution_report as fixtures
import task_outcomes


def request(**changes):
    return dict(dict(uncached=1000, read=100, write_short=0, write_long=0, output=20), **changes)


class TokenCost(unittest.TestCase):
    def test_provider_categories(self):
        self.assertEqual(cost.estimate('codex/gpt-6.1-terra', [request()]), Decimal('0.001105'))
        self.assertEqual(cost.estimate('antigravity/gemini-4-neon', [request()]), Decimal('0.003315'))
        self.assertEqual(cost.estimate('claude/claude-fable-5-2',
                                       [request(write_long=100)]), Decimal('.01042'))

    def test_long_prompt_per_request_includes_cache(self):
        p = request(uncached=0, read=100000, output=0)
        self.assertEqual(cost.estimate('claude/claude-haiku-5-5', [p, p]), Decimal('.002'))
        self.assertEqual(cost.estimate('claude/claude-haiku-5-5',
                                      [dict(p, write_short=1)]), Decimal('.005000625'))

    def test_unknown_ambiguous_and_mixed_fields_fail(self):
        for req in [request(read=True), request(read=-1), request(reasoning=2),
                    request(write_short=1), {}, request(output=1.5)]:
            with self.assertRaises(ValueError):
                cost.estimate('antigravity/gemini-4-carbon', [req])
        for model in ['codex/gpt-7-sol', 'claude/gpt-6-luna']:
            with self.assertRaises(ValueError):
                cost.estimate(model, [request()])


class Estimates(fixtures.SnapshotCase):
    def test_overhead_and_failures_no_mixing(self):
        e = self.execution(usage='snapshot', cost_basis='unknown', cost_usd=None)
        f = self.retry(e)
        self.evaluation(f)
        inputs = dict(attempts={i['id']: [request()] for i in (e, f)},
                      overhead_usd={e['task']: '0.001'})
        r = task_outcomes.report(self.snapshot, inputs)['synthetic']
        self.assertEqual(Decimal(r['estimated_per_accepted_usd']), Decimal('.005420'))
        self.assertIsNone(r['recorded_per_accepted_usd'])
        inputs['overhead_usd'].clear()
        self.assertIsNone(task_outcomes.report(self.snapshot, inputs)['synthetic']['estimated_per_accepted_usd'])
        inputs['attempts'].pop(e['id'])
        self.assertEqual(task_outcomes.report(self.snapshot, inputs)['synthetic']['missing_usage'], 1)
        inputs['attempts']['ghost'] = [request()]
        with self.assertRaises(ValueError):
            task_outcomes.report(self.snapshot, inputs)

    def test_reported_charge_is_not_replaced_or_added(self):
        e = self.execution(cost_basis='billed', cost_usd=1.25)
        self.evaluation(e)
        estimates = dict(attempts={e['id']: [request()]}, overhead_usd={e['task']: '0'})
        r = task_outcomes.report(self.snapshot, estimates)['synthetic']
        self.assertEqual(r['recorded_per_accepted_usd'], 1.25)
        self.assertEqual(Decimal(r['estimated_per_accepted_usd']), Decimal('.002210'))
        self.assertEqual(r['missing_usage'], 0)

    def test_jev_input_is_charged_once_per_call_including_abstention(self):
        e = self.execution()
        self.evaluation(e)
        costs = dict(attempts={e['id']: [request()]}, overhead_usd={
            e['task']: dict(other_usd='0.001', jev_input_tokens=[700, 300])})
        result = task_outcomes.report(self.snapshot, costs)['synthetic']
        self.assertEqual(Decimal(result['estimated_per_accepted_usd']), Decimal('.003252'))
        costs['overhead_usd'][e['task']]['jev_input_tokens'] = [None]
        with self.assertRaises(ValueError):
            task_outcomes.report(self.snapshot, costs)

    def test_no_request_data_is_unknown(self):
        self.evaluation(self.execution(usage='snapshot'))
        r = task_outcomes.report(self.snapshot, dict(attempts={}, overhead_usd={}))['synthetic']
        self.assertIsNone(r['known_token_estimate_usd'])
        self.assertIsNone(r['estimated_per_accepted_usd'])
