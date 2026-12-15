import os
import subprocess
import sys
from pathlib import Path

import test_execution_report as fixtures
import task_outcomes as outcomes


class Costs(fixtures.SnapshotCase):
    def test_rollup_charges_failed_tasks_and_all_roles_once(self):
        first = self.execution(status='failed')
        self.evaluation(first, 'rejected')
        self.evaluation(self.retry(first))
        self.evaluation(self.execution(task=first['task'], stage='pr-review'))
        self.evaluation(self.execution(), 'rejected')
        self.stage(task=first['task'])
        result = outcomes.report(self.snapshot)['synthetic']
        self.assertEqual((result['accepted'], result['rejected'], result['attempts']), (1, 1, 4))
        self.assertEqual(result['recorded_per_accepted_usd'], 1)
        self.assertEqual(result['invalid_tasks'], 0)

    def test_old_broken_group_cannot_generate_savings(self):
        a = self.execution()
        self.execution(task=a['task'], comparison=a['comparison'])
        self.evaluation(self.execution(origin='live'))
        result = outcomes.report(self.snapshot)
        self.assertEqual(result['synthetic']['invalid_tasks'], 1)
        self.assertIsNone(result['synthetic']['recorded_per_accepted_usd'])
        self.assertEqual(result['live']['accepted'], 1)

    def test_unknown_cost_snapshot_or_missing_outcome_blocks_comparison(self):
        self.evaluation(self.execution(usage='snapshot'))
        self.evaluation(self.execution(cost_usd=None, cost_basis='unknown'))
        self.execution()
        r = outcomes.report(self.snapshot)['synthetic']
        self.assertEqual(r['unverified'], 1)
        self.assertEqual(r['missing_cost'], 1)
        self.assertIsNone(r['recorded_per_accepted_usd'])

    def test_mixed_cost_bases_block_comparison_with_complete_outcomes(self):
        self.evaluation(self.execution())
        self.evaluation(self.execution(cost_basis='billed'))
        result = outcomes.report(self.snapshot)['synthetic']
        self.assertEqual(result['accepted'], 2)
        self.assertEqual(result['missing_cost'], 0)
        self.assertEqual(result['cost_bases'], ['billed', 'estimate'])
        self.assertIsNone(result['recorded_per_accepted_usd'])

    def test_coverage_reasons_use_usage_first_and_measured_bases(self):
        self.execution(usage='unknown', cost_usd=None, cost_basis='unknown')
        self.execution(usage='snapshot', cost_usd=None, cost_basis='unknown')
        self.execution(usage='snapshot', cost_basis='billed')
        self.execution(cost_usd=None, cost_basis='unknown')
        self.execution(cost_usd=0)
        self.execution(origin='pilot', cost_basis='billed')
        result = outcomes.report(self.snapshot)
        coverage = result['synthetic']['coverage']
        self.assertEqual((coverage['measured'], coverage['missing']), (1, 4))
        self.assertEqual(coverage['reasons'], {
            'usage-unavailable': 'Check finalized boundaries and counters.',
            'snapshot-only': 'Supply finalized attempt usage.',
            'cost-unavailable': 'Check rate support.',
        })
        self.assertEqual(result['synthetic']['missing_cost'], 3)
        self.assertEqual(result['pilot']['coverage'], dict(measured=1, missing=0, reasons={}))
        self.execution(cost_basis='billed')
        coverage = outcomes.report(self.snapshot)['synthetic']['coverage']
        self.assertEqual((coverage['measured'], coverage['missing']), (2, 4))
        self.assertEqual(coverage['reasons']['mixed-cost-basis'], 'Compare costs on a common basis.')

    def test_multiple_assessments_and_correction(self):
        e = self.execution()
        self.evaluation(e)
        review = self.evaluation(e, 'rejected', method='review')
        self.assertEqual(outcomes.report(self.snapshot)['synthetic']['rejected'], 1)
        self.evaluation(e, method='review', supersedes=review['id'])
        self.assertEqual(outcomes.report(self.snapshot)['synthetic']['accepted'], 1)

    def test_stage_only_task_and_failed_review_block_success(self):
        self.stage()
        self.evaluation(self.execution(status='failed'))
        r = outcomes.report(self.snapshot)['synthetic']
        self.assertEqual((r['unverified'], r['accepted']), (2, 0))
        self.assertIsNone(r['recorded_per_accepted_usd'])


class Diagnostics(fixtures.SnapshotCase):
    def audit_cli(self, *args, stderr=subprocess.PIPE):
        script = Path(outcomes.__file__).resolve()
        return subprocess.run([sys.executable, '-B', str(script), *map(str, args)],
                              stdout=subprocess.PIPE, stderr=stderr, timeout=60, cwd=self.root)

    def test_bad_arguments_do_not_repeat_private_values(self):
        private_path = self.root / 'private-sentinel'
        missing = self.audit_cli()
        self.assertEqual((missing.returncode, missing.stdout), (2, b''))
        self.assertTrue(missing.stderr.startswith(b'usage: task_outcomes.py '))
        for args in ((self.snapshot, private_path), (self.snapshot, f'--unknown={private_path}')):
            with self.subTest(args=args):
                done = self.audit_cli(*args)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (2, b'', missing.stderr))

    def test_failed_diagnostics_keep_input_error_status(self):
        link = self.root / 'snapshot-link'
        link.symlink_to(self.snapshot, target_is_directory=True)
        manifest = self.root / 'invalid-estimate.json'
        manifest.write_text('[')
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            for args in ((self.snapshot, '--unknown'), (link,), (self.snapshot, '--estimates', manifest)):
                with self.subTest(args=args):
                    done = self.audit_cli(*args, stderr=write_end)
                    self.assertEqual((done.returncode, done.stdout), (2, b''))
        finally:
            os.close(write_end)
