import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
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

    def test_six_tier_automatic_pairs_are_exhaustive_for_each_role(self):
        models = {
            'openai': [('codex/gpt-6.2-sol', 'full-access'),
                       ('codex/gpt-6.3-astra', 'full-access')],
            'anthropic': [('claude/claude-opus-5-6', 'bypassPermissions'),
                          ('claude/claude-fable-5-2', 'bypassPermissions')],
            'google': [('antigravity/gemini-4-neon', 'full-access'),
                       ('antigravity/gemini-4-carbon', 'full-access')],
        }
        rows = [entry(name, pool.EFFORTS, modeCeiling=mode)
                for family in models.values() for name, mode in family]
        general = {(family[0][0], 'high', 4) for family in models.values()}

        def upper(audit):
            return {(r['model'], r['effort'], r['tier']) for r in audit['candidates'] if r['tier'] >= 4}

        for role in pool.route.grouped.ROLES:
            review = role in ('review', 'design-review')
            for vendor in models if review else [None]:
                author = next(v for v in models if v != vendor) if review else None
                args = rows, role, author, vendor
                with self.subTest(role=role, vendor=vendor):
                    expected = {(models[vendor][0][0], 'high', 4)} if review else general
                    self.assertEqual(upper(pool.audit(*args, six_tier=True)), expected)
                    self.assertTrue(upper(pool.audit(*args)) - expected)
                    for tier, effort in ((5, 'xhigh'), (6, 'max')):
                        expected = {(family[1][0], effort, tier) for key, family in models.items()
                                    if key != 'google' and (not review or vendor == key)}
                        for options in (dict(unresolved_tier=tier - 1), dict(evaluation_tier=tier)):
                            if role == 'build' and 'unresolved_tier' in options:
                                options['builder_provider'] = 'none'
                            actual = pool.audit(*args, six_tier=True, **options)
                            self.assertEqual(upper(actual), expected)
                            self.assertEqual(len(actual['candidates']), len(expected))

    def test_upper_audit_does_not_relax_admission_or_skip_a_tier(self):
        astra = entry('codex/gpt-6.3-astra', ('xhigh', 'max'), reviewOnly=True)
        options = dict(six_tier=True, unresolved_tier=4, reserve=5, builder_provider='none')
        accepted = pool.audit([astra], 'build', **options)
        self.assertEqual([r['effort'] for r in accepted['candidates']], ['xhigh'])
        for change in (dict(modeCeiling='auto'), dict(remainingPct=4),
                       dict(explicitBuilderOnly=True), dict(efforts=['max'])):
            self.assertFalse(pool.audit([dict(astra, **change)], 'build', **options)['candidates'])
        review = pool.audit([astra], 'review', 'openai', 'anthropic',
                            six_tier=True, unresolved_tier=4, reserve=5)
        self.assertFalse(review['candidates'])
        with self.assertRaisesRegex(ValueError, 'reassess'):
            pool.audit([astra], 'build', six_tier=True, unresolved_tier=6)
        for bad in (dict(unresolved_tier=4), dict(six_tier=True, unresolved_tier=4.0),
                    dict(six_tier=True, evaluation_tier=True),
                    dict(six_tier=True, unresolved_tier=4, evaluation_tier=5),
                    dict(six_tier=True, evaluation_tier=5, explore=True)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pool.audit([astra], 'build', **bad)

    def test_upper_preference_only_ranks_eligible_reserved_pairs(self):
        astra = entry('codex/gpt-6.3-astra', ('xhigh', 'max'), reviewOnly=True)
        fable = entry('claude/claude-fable-5-2', ('xhigh', 'max'), modeCeiling='bypassPermissions')
        for tier, effort in ((5, 'xhigh'), (6, 'max')):
            for modifier in (dict(unresolved_tier=tier - 1), dict(evaluation_tier=tier)):
                def candidates(rows):
                    return [(row['model'], row['effort']) for row in
                            pool.audit(rows, 'plan', six_tier=True, reserve=5, **modifier)['candidates']]

                expected = [(astra['model'], effort), (fable['model'], effort)]
                self.assertEqual(candidates([fable, astra]), expected)
                self.assertEqual(candidates([astra, fable]), expected)
                for blocked in (dict(remainingPct=4), dict(modeCeiling='auto'),
                                dict(explicitBuilderOnly=True), dict(efforts=[])):
                    self.assertEqual(candidates([dict(astra, **blocked), fable]), expected[1:])
                    self.assertEqual(candidates([dict(astra, **blocked)]), [])
                self.assertEqual(candidates([astra]), expected[:1])

    def test_upper_controls_filter_by_release_and_actual_provider(self):
        astra = entry('codex/gpt-6.3-astra', ('xhigh', 'max'))
        fable = entry('claude/claude-fable-5-2', ('xhigh', 'max'), modeCeiling='bypassPermissions')
        alias = entry('antigravity/claude-fable-5-2', ('xhigh', 'max'), reviewOnly=True)
        rows = [fable, astra, alias]
        for tier, effort in ((5, 'xhigh'), (6, 'max')):
            for release, expected in [('astra', [astra]), ('fable', [alias, fable])]:
                audit = pool.audit(rows, 'investigation', six_tier=True,
                                  evaluation_tier=tier, evaluation_model=release)
                self.assertEqual([(r['model'], r['effort']) for r in audit['candidates']],
                                 [(r['model'], effort) for r in expected])
                self.assertIn('evaluation-model', {r['reason'] for r in audit['excluded']})
            for vendor, expected in [('openai', [astra]), ('anthropic', [alias, fable]),
                                     ('google', []), ('none', [astra, alias, fable])]:
                audit = pool.audit(rows, 'build', six_tier=True,
                                  unresolved_tier=tier - 1, builder_provider=vendor)
                self.assertEqual([r['model'] for r in audit['candidates']], [r['model'] for r in expected])
                if vendor != 'none':
                    self.assertIn('builder-provider', {r['reason'] for r in audit['excluded']})
            for role in ('review', 'design-review'):
                audit = pool.audit(rows, role, 'anthropic', 'openai', six_tier=True,
                                  evaluation_tier=tier, evaluation_model='fable')
                self.assertEqual(audit['candidates'], [])
                self.assertIn('author', {r['reason'] for r in audit['excluded']})

    def test_upper_control_scope_and_types(self):
        for kind, context in (
            ('build', dict(unresolved_tier=4)),
            ('build', dict(unresolved_tier=4, builder_provider=None)),
            ('build', dict(unresolved_tier=4, builder_provider='mixed')),
            ('build', dict(unresolved_tier=4, builder_provider=['openai'])),
            ('build', dict(unresolved_tier=4, builder_provider='antigravity')),
            ('build', dict(evaluation_tier=5, builder_provider='none')),
            ('build', dict(builder_provider='none')),
            ('plan', dict(unresolved_tier=4, builder_provider='none')),
            ('plan', dict(unresolved_tier=4, evaluation_model='astra')),
            ('plan', dict(evaluation_model='fable')),
            ('plan', dict(evaluation_tier=6, evaluation_model=None)),
            ('plan', dict(evaluation_tier=6, evaluation_model='opus')),
            ('plan', dict(evaluation_tier=6, evaluation_model=['fable'])),
            ('plan', dict(evaluation_tier=5, evaluation_model='fable', explore=True)),
        ):
            with self.subTest(kind=kind, context=context), self.assertRaises(ValueError):
                pool.audit([], kind, six_tier=True, **context)

    def test_cli_prepares_versioned_task_and_refresh_checks_exact_pool(self):
        astra = entry('codex/gpt-6.3-astra', ('xhigh', 'max'), reviewOnly=True)
        brief = dict(kind='plan', task_id='example', revision='r1', summary='Plan a local fixture',
                     checks=['Identify the checks'], scope='task')
        argv = ['assignment_pool', 'synthetic.json', 'plan', '--task', 'brief.json']

        def run(flags, payload=brief):
            out, err = io.StringIO(), io.StringIO()
            with patch('sys.argv', argv + flags), patch.object(pool.route.router, 'read_json',
                   side_effect=[{}, dict(payload)]), redirect_stdout(out), redirect_stderr(err):
                pool.main()
            return json.loads(out.getvalue())

        with patch.object(catalog, 'snapshot', return_value=[astra]) as snapshot:
            task = run(['--six-tier', '--unresolved-tier', '4'])
            self.assertEqual((task['pool'], task['unresolved_tier']), ('all-pairs-v2', 4))
            self.assertEqual([r['effort'] for r in task['candidates']], ['xhigh'])
            pool.check({}, task)
            flags = ['--six-tier', '--evaluation-tier', '5', '--evaluation-model']
            pinned = run(flags + ['astra'])
            self.assertEqual(pinned['evaluation_model'], 'astra')
            pool.check({}, pinned)
            with self.assertRaises(SystemExit):
                run(flags + ['fable'])
            snapshot.return_value = [dict(astra, efforts=['max'])]
            with self.assertRaises(ValueError):
                pool.check({}, task)
            snapshot.return_value = [astra]
            for flags, payload in (
                (['--unresolved-tier', '4'], brief),
                (['--six-tier', '--unresolved-tier', '4', '--evaluation-tier', '5'], brief),
                (['--six-tier', '--evaluation-tier', '5'], dict(brief, unresolved_tier=4)),
                (['--six-tier', '--evaluation-tier', '5'], dict(brief, evaluation_model=None)),
                (['--six-tier', '--unresolved-tier', '4'], dict(brief, builder_provider='none')),
            ):
                with self.subTest(flags=flags, payload=payload), self.assertRaises(SystemExit):
                    run(flags, payload)

    @patch.object(catalog, "paseo")
    def test_no_silent_loss_of_unresolved_family(self, run):
        run.return_value = []
        rows = catalog.snapshot({"workers": [{"model": "codex/gpt-6-luna"}]})
        self.assertEqual(pool.audit(rows, "build")["excluded"][0]["reason"], "unresolved")


class ClaudeReleaseTests(unittest.TestCase):
    def test_only_current_releases_are_admitted(self):
        efforts = ['low', 'medium', 'high', 'xhigh', 'max']
        for family, expected in [('opus', [2, 3, 4, 5, 6]), ('sonnet', [1, 2, 3, 3, 3])]:
            old = f'claude/claude-{family}-5-5'
            new = f'claude/claude-{family}-5-6'
            for effort in efforts:
                self.assertIsNone(pool.routing_tiers.rate(old, effort, six_tier=True))
            self.assertEqual([pool.routing_tiers.rate(new, e, six_tier=True)
                              for e in efforts], expected)
            rows = [entry(name, efforts, modeCeiling='bypassPermissions') for name in (old, new)]
            choices = pool.audit(rows, 'plan', six_tier=True)['candidates']
            self.assertEqual({r['model'] for r in choices}, {new})
            self.assertEqual({r['effort'] for r in choices},
                             set(efforts[:3] if family == 'opus' else efforts))
