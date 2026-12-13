"""Exercise the offline execution outcome report on built snapshots."""
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest import mock
from pathlib import Path

import execution_records as records
import execution_report

SCRIPT = Path(__file__).with_name('execution_report.py')
EXAMPLE = Path(__file__).resolve().parent.parent / 'references' / 'execution-report-example'
USAGE = 'usage: execution_report.py SNAPSHOT\n'
HELP = (USAGE + '\nReport execution outcomes per model and effort from a local record snapshot.\n')
UNWRITTEN = b'Output incomplete: writing to standard output failed.\n'
AT = '2026-12-13T01:23:00Z'
DIRECTORIES = ('executions', 'evaluations', 'stages')


def metrics(**changed):
    """Return the metrics of no comparison, with the given fields replaced."""
    value = dict(
        tasks=0, comparisons=0, attempts=0, retries=0,
        status=dict(completed=0, failed=0, cancelled=0, blocked=0),
        first=dict(accepted=0, rejected=0, unverified=0),
        final=dict(accepted=0, rejected=0, unverified=0),
        duration_ms=dict(known=0, missing=0, total=0),
        cost=dict(basis=dict(billed=0, estimate=0, unknown=0),
                  usage=dict(attempt=0, snapshot=0, unknown=0),
                  missing=0, total_usd=None, per_accepted_usd=None))
    def merge(target, source):
        for key, new in source.items():
            if isinstance(target[key], dict):
                merge(target[key], new)
            else:
                target[key] = new
    merge(value, changed)
    return value


class SnapshotCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.snapshot = self.root / 'snapshot'
        self.ids = []
        self.empty()

    def empty(self):
        if self.snapshot.exists():
            shutil.rmtree(self.snapshot)
        for name in DIRECTORIES:
            (self.snapshot / name).mkdir(parents=True)

    def uid(self):
        self.ids.append(str(uuid.uuid4()))
        return self.ids[-1]

    def put(self, row, directory=None, name=None, data=None):
        path = self.snapshot / (directory or row['kind'] + 's') / (name or row['id'] + '.json')
        path.write_bytes(records.encode(row) if data is None else data)
        return row

    def make_execution(self, **fields):
        row = dict(version=1, kind='execution', id=self.uid(), task=self.uid(),
                   comparison=self.uid(), stage='build', category='feature', origin='synthetic',
                   status='completed', at=AT, model='codex/gpt-6.2-sol', effort='high',
                   mode='full-access', artifact=None, usage='attempt', cost_usd=0.25,
                   cost_basis='estimate')
        row.update(fields)
        return row

    def execution(self, **fields):
        return self.put(self.make_execution(**fields))

    def retry(self, first, **fields):
        return self.execution(**dict(task=first['task'], comparison=first['comparison'],
                                     origin=first['origin'], retry_of=first['id']) | fields)

    def make_evaluation(self, execution, outcome='accepted', **fields):
        row = dict(version=1, kind='evaluation', id=self.uid(), at=AT, execution=execution['id'],
                   outcome=outcome, method='test')
        row.update(fields)
        return row

    def evaluation(self, execution, outcome='accepted', **fields):
        return self.put(self.make_evaluation(execution, outcome, **fields))

    def stage(self, **fields):
        row = dict(version=1, kind='stage', id=self.uid(), task=self.uid(), stage='build',
                   origin='synthetic', at=AT, decision='PROCEED', iteration=1)
        row.update(fields)
        return self.put(row)

    def cli(self, *args, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              capture_output=True, timeout=60, cwd=self.root, env=env)

    def refuse(self, reason, snapshot=None):
        done = self.cli(snapshot or self.snapshot)
        self.assertEqual((done.returncode, done.stdout), (2, b''))
        error = done.stderr.decode()
        self.assertEqual(error, f'Snapshot inconsistent: {reason}. Reconcile before analysis.\n')
        for private in (str(self.root), *self.ids):
            self.assertNotIn(private, error)

    def each(self, reason, *conditions):
        """Refuse one freshly built snapshot per condition."""
        for build in conditions:
            with self.subTest(condition=build.__name__):
                self.empty()
                other = build()
                self.refuse(reason, other if isinstance(other, (Path, str)) else None)

    def report(self):
        return execution_report.report(self.snapshot)

    def synthetic(self):
        return self.report()['origins']['synthetic']


class UsageTests(SnapshotCase):
    def test_wrong_arguments_print_only_the_fixed_usage_line(self):
        extra = self.root / 'second-path'
        for args in ([], [self.snapshot, extra], ['--unexpected-option'],
                     ['--unexpected-option', self.snapshot], [f'--snapshot={extra}'],
                     ['--unexpected-option', '-h'], ['-h', extra], [self.snapshot, '--help'],
                     ['--'], ['--', self.snapshot, extra], ['-snapshot']):
            with self.subTest(args=args):
                done = self.cli(*args)
                self.assertEqual((done.returncode, done.stdout, done.stderr.decode()),
                                 (2, b'', USAGE))

    def test_separator_allows_a_path_that_starts_with_a_hyphen(self):
        self.snapshot.rename(self.root / '-snapshot')
        for args in (['--', '-snapshot'], ['--', self.root / '-snapshot']):
            with self.subTest(args=args):
                done = self.cli(*args)
                self.assertEqual((done.returncode, done.stderr), (0, b''))
                self.assertEqual(json.loads(done.stdout)['format'], 1)

    def test_help_prints_the_usage_line_and_one_description_line(self):
        for flag in ('-h', '--help'):
            for options in ([], ['-OO']):
                with self.subTest(flag=flag, options=options):
                    done = subprocess.run([sys.executable, *options, str(SCRIPT), flag],
                                          capture_output=True, timeout=60)
                    self.assertEqual((done.returncode, done.stdout.decode(), done.stderr),
                                     (0, HELP, b''))


class EmptySnapshotTests(SnapshotCase):
    def test_empty_snapshot_reports_zero_counts_for_every_origin(self):
        done = self.cli(self.snapshot)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        self.assertTrue(done.stdout.endswith(b'}\n'))
        self.assertEqual(json.loads(done.stdout), dict(
            format=1, input_sha256=hashlib.sha256(b'').hexdigest(),
            records=dict(evaluations=0, executions=0, stages=0),
            origins={origin: dict(summary=metrics(), groups=[])
                     for origin in ('live', 'pilot', 'synthetic')}))


class RefusalTests(SnapshotCase):
    def test_layout(self):
        def missing_snapshot():
            return self.root / 'absent'

        def snapshot_is_a_file():
            path = self.root / 'file'
            path.write_bytes(b'')
            return path

        def snapshot_is_a_symlink():
            link = self.root / 'link'
            link.symlink_to(self.snapshot, target_is_directory=True)
            return link

        def snapshot_is_a_symlink_with_a_trailing_separator():
            link = self.root / 'slash-link'
            link.symlink_to(self.snapshot, target_is_directory=True)
            return f'{link}/'

        def snapshot_is_a_symlink_followed_by_a_dot():
            link = self.root / 'dot-link'
            link.symlink_to(self.snapshot, target_is_directory=True)
            return f'{link}/.'

        def snapshot_is_a_symlink_reached_back_from_a_child():
            link = self.root / 'child-link'
            link.symlink_to(self.snapshot, target_is_directory=True)
            return f'{link}/executions/..'

        def parent_component_after_a_symlink_names_another_snapshot():
            # The system resolves via/.. to the parent of the link's target, not to the root.
            other = self.root / 'other'
            for name in ('child', 'snapshot/executions', 'snapshot/evaluations',
                         'snapshot/stages'):
                (other / name).mkdir(parents=True)
            (self.root / 'via').symlink_to(other / 'child', target_is_directory=True)
            return f"{self.root / 'via'}/../snapshot"

        def parent_component_after_a_missing_directory():
            return f"{self.root / 'missing'}/../snapshot"

        def missing_directory():
            (self.snapshot / 'stages').rmdir()

        def extra_top_level_entry():
            (self.snapshot / 'notes.txt').write_bytes(b'')

        def symlinked_directory():
            real = self.root / 'real-stages'
            real.mkdir()
            (self.snapshot / 'stages').rmdir()
            (self.snapshot / 'stages').symlink_to(real, target_is_directory=True)

        def symlinked_record_file():
            row = self.execution()
            path = self.snapshot / 'executions' / f"{row['id']}.json"
            outside = self.root / 'outside.json'
            path.replace(outside)
            path.symlink_to(outside)

        def oversized_file():
            row = self.make_execution()
            self.put(row, data=records.encode(row) + b' ' * 16384)

        def nested_directory():
            (self.snapshot / 'executions' / 'nested').mkdir()

        self.each('layout', missing_snapshot, snapshot_is_a_file, snapshot_is_a_symlink,
                  snapshot_is_a_symlink_with_a_trailing_separator,
                  snapshot_is_a_symlink_followed_by_a_dot,
                  snapshot_is_a_symlink_reached_back_from_a_child,
                  parent_component_after_a_symlink_names_another_snapshot,
                  parent_component_after_a_missing_directory,
                  missing_directory, extra_top_level_entry, symlinked_directory,
                  symlinked_record_file, oversized_file, nested_directory)

    def test_empty_path_is_not_the_current_directory(self):
        done = subprocess.run([sys.executable, str(SCRIPT), ''], capture_output=True, timeout=60,
                              cwd=self.snapshot)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (
            2, b'', b'Snapshot inconsistent: layout. Reconcile before analysis.\n'))

    def test_removed_working_directory_is_a_layout_refusal(self):
        gone = self.root / 'gone'
        gone.mkdir()
        child = ('import os, subprocess, sys\n'
                 'os.chdir(sys.argv[1])\n'
                 'os.rmdir(sys.argv[1])\n'
                 'sys.exit(subprocess.run([sys.executable, sys.argv[2], "snapshot"]).returncode)\n')
        done = subprocess.run([sys.executable, '-c', child, str(gone), str(SCRIPT)],
                              capture_output=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (
            2, b'', b'Snapshot inconsistent: layout. Reconcile before analysis.\n'))

    def test_other_spellings_of_a_real_snapshot_are_read(self):
        (self.root / 'parent-link').symlink_to(self.root, target_is_directory=True)
        for path in (f"{self.root / 'parent-link'}/snapshot", 'snapshot', './snapshot//',
                     f'{self.snapshot}/executions/../../snapshot'):
            with self.subTest(path=path):
                done = self.cli(path)
                self.assertEqual((done.returncode, done.stderr), (0, b''))
                self.assertEqual(json.loads(done.stdout)['records'],
                                 dict(executions=0, evaluations=0, stages=0))

    def test_record(self):
        def invalid_json():
            self.put(self.make_execution(), data=b'{')

        def not_utf8():
            self.put(self.make_execution(), data=b'\xff')

        def not_an_object():
            self.put(self.make_execution(), data=b'[]')

        def duplicate_key():
            row = self.make_execution()
            self.put(row, data=records.encode(row)[:-1] + b',"version":1}')

        def schema_violation():
            self.execution(effort='enormous')

        def missing_field():
            row = self.make_execution()
            del row['id']
            self.put(row, name=f'{self.uid()}.json')

        def trailing_newline():
            row = self.make_execution()
            self.put(row, data=records.encode(row) + b'\n')

        def name_differs_from_id():
            self.put(self.make_execution(), name=f'{self.uid()}.json')

        def model_name_embeds_an_identifier():
            row = self.make_execution()
            self.put(dict(row, model='codex/gpt-' + row['task']))

        def model_name_embeds_an_identifier_without_hyphens():
            row = self.make_execution()
            self.put(dict(row, model='codex/gpt-' + uuid.UUID(row['task']).hex))

        def kind_differs_from_directory():
            self.put(self.make_evaluation(self.execution()), directory='executions')

        self.each('record', invalid_json, not_utf8, not_an_object, duplicate_key,
                  schema_violation, missing_field, trailing_newline, name_differs_from_id,
                  model_name_embeds_an_identifier,
                  model_name_embeds_an_identifier_without_hyphens, kind_differs_from_directory)

    def test_duplicate_id(self):
        first, other = self.execution(), self.execution()
        self.evaluation(other, id=first['id'])
        self.refuse('duplicate-id')

    def test_orphan_evaluation(self):
        self.evaluation(self.make_execution())
        self.refuse('orphan-evaluation')

    def test_retry_link(self):
        def target_absent():
            self.retry(self.make_execution())

        def other_task():
            self.retry(self.execution(), task=self.uid())

        def other_comparison():
            self.retry(self.execution(), comparison=self.uid())

        def other_origin():
            self.retry(self.execution(), origin='pilot')

        self.each('retry-link', target_absent, other_task, other_comparison, other_origin)

    def test_comparison_scope(self):
        def different_tasks():
            first = self.execution()
            self.execution(comparison=first['comparison'])

        def different_origins():
            first = self.execution()
            self.execution(comparison=first['comparison'], task=first['task'], origin='live')

        self.each('comparison-scope', different_tasks, different_origins)

    def test_retry_chain(self):
        def fork():
            first = self.execution()
            self.retry(first)
            self.retry(first)

        def cycle_beside_a_valid_chain():
            first = self.execution()
            left, right = self.uid(), self.uid()
            self.retry(first, id=left, retry_of=right)
            self.retry(first, id=right, retry_of=left)

        def cycle_without_a_first_attempt():
            left, right = self.make_execution(), self.uid()
            self.put(dict(left, retry_of=right))
            self.retry(left, id=right)

        def two_first_attempts():
            first = self.execution()
            self.execution(comparison=first['comparison'], task=first['task'])

        self.each('retry-chain', fork, cycle_beside_a_valid_chain,
                  cycle_without_a_first_attempt, two_first_attempts)

    def test_supersession_link(self):
        def target_absent():
            self.evaluation(self.execution(), supersedes=self.uid())

        def target_of_another_execution():
            other = self.evaluation(self.execution())
            self.evaluation(self.execution(), supersedes=other['id'])

        self.each('supersession-link', target_absent, target_of_another_execution)

    def test_supersession_chain(self):
        def fork():
            execution = self.execution()
            first = self.evaluation(execution, 'rejected')
            self.evaluation(execution, supersedes=first['id'])
            self.evaluation(execution, supersedes=first['id'])

        def cycle():
            execution = self.execution()
            left, right = self.uid(), self.uid()
            self.evaluation(execution, id=left, supersedes=right)
            self.evaluation(execution, id=right, supersedes=left)

        def cycle_beside_a_valid_chain():
            execution = self.execution()
            self.evaluation(execution)
            cycle_of(execution)

        def cycle_of(execution):
            left, right = self.uid(), self.uid()
            self.evaluation(execution, id=left, supersedes=right)
            self.evaluation(execution, id=right, supersedes=left)

        self.each('supersession-chain', fork, cycle, cycle_beside_a_valid_chain)

    def test_evaluation_conflict(self):
        execution = self.execution()
        self.evaluation(execution, 'rejected')
        self.evaluation(execution, 'accepted')
        self.refuse('evaluation-conflict')

    def test_cost_overflow(self):
        self.execution(cost_usd=1e308)
        self.execution(cost_usd=1e308)
        self.refuse('cost-overflow')

    def test_first_failing_rule_decides_the_reason(self):
        # A snapshot that breaks rules 1, 4 and 7 at once stops at rule 1.
        first = self.execution()
        self.retry(first)
        self.retry(first)
        self.evaluation(first)
        self.evaluation(first)
        self.evaluation(self.make_execution())
        self.refuse('orphan-evaluation')


class MetricTests(SnapshotCase):
    def test_retry_with_another_model_counts_in_the_group_of_the_first_attempt(self):
        first = self.execution(status='failed', duration_ms=40000, cost_usd=0.2)
        self.evaluation(first, 'rejected')
        second = self.retry(first, model='claude/claude-opus-5-5', effort='low', mode='auto',
                            duration_ms=50000, cost_usd=0.3)
        self.evaluation(second, 'accepted')
        expected = metrics(
            tasks=1, comparisons=1, attempts=2, retries=1, status=dict(completed=1, failed=1),
            first=dict(rejected=1), final=dict(accepted=1),
            duration_ms=dict(known=2, total=90000),
            cost=dict(basis=dict(estimate=2), usage=dict(attempt=2), total_usd=0.5,
                      per_accepted_usd=0.5))
        self.assertEqual(self.synthetic(), dict(summary=expected, groups=[dict(
            expected, model='codex/gpt-6.2-sol', effort='high', category='feature',
            stage='build', mode='full-access')]))

    def test_final_outcome_is_the_last_of_three_attempts(self):
        first = self.execution(status='failed')
        self.evaluation(first, 'rejected')
        self.evaluation(self.retry(self.retry(first)), 'accepted')
        summary = self.synthetic()['summary']
        self.assertEqual(summary['first'], dict(accepted=0, rejected=1, unverified=0))
        self.assertEqual(summary['final'], dict(accepted=1, rejected=0, unverified=0))
        self.assertEqual((summary['attempts'], summary['retries']), (3, 2))

    def test_cost_sum_keeps_small_terms_after_a_large_one(self):
        # In ID order a running float sum gives 1e16; the exact sum is 1e16 + 2.
        for number, cost in ((1, 1e16), (2, 1), (3, 1)):
            self.evaluation(self.execution(id=f'00000000-0000-4000-8000-{number:012d}',
                                           cost_usd=cost, cost_basis='billed'))
        cost = self.synthetic()['summary']['cost']
        self.assertEqual(cost['total_usd'], 10000000000000002.0)
        self.assertEqual(cost['per_accepted_usd'], round(10000000000000002 / 3, 6))

    def test_efforts_of_one_model_form_separate_groups(self):
        for effort in ('low', 'high', 'low'):
            self.execution(model='claude/claude-opus-5-5', effort=effort)
        groups = self.synthetic()['groups']
        self.assertEqual([(group['model'], group['effort'], group['comparisons'])
                          for group in groups],
                         [('claude/claude-opus-5-5', 'high', 1), ('claude/claude-opus-5-5', 'low', 2)])

    def test_origins_stay_separate(self):
        self.evaluation(self.execution(origin='live'))
        self.execution(origin='pilot')
        origins = self.report()['origins']
        self.assertEqual(origins['live']['summary']['final'],
                         dict(accepted=1, rejected=0, unverified=0))
        self.assertEqual(origins['pilot']['summary']['final'],
                         dict(accepted=0, rejected=0, unverified=1))
        self.assertEqual([len(origins[name]['groups']) for name in ('live', 'pilot')], [1, 1])
        self.assertEqual(origins['synthetic'], dict(summary=metrics(), groups=[]))

    def test_last_evaluation_of_a_supersession_chain_decides_the_outcome(self):
        execution = self.execution()
        first = self.evaluation(execution, 'rejected')
        second = self.evaluation(execution, 'unverified', supersedes=first['id'])
        self.evaluation(execution, 'accepted', supersedes=second['id'])
        summary = self.synthetic()['summary']
        self.assertEqual(summary['first'], dict(accepted=1, rejected=0, unverified=0))
        self.assertEqual(summary['final'], summary['first'])

    def test_missing_and_unverified_evaluations_count_as_unverified(self):
        self.execution()
        self.evaluation(self.execution(), 'unverified')
        summary = self.synthetic()['summary']
        self.assertEqual(summary['first'], dict(accepted=0, rejected=0, unverified=2))
        self.assertEqual(summary['final'], summary['first'])

    def test_cost_totals_need_one_known_basis_on_every_attempt(self):
        def cost():
            return self.synthetic()['summary']['cost']

        with self.subTest('unknown cost on one attempt'):
            self.evaluation(self.execution())
            self.evaluation(self.execution(cost_usd=None, cost_basis='unknown', usage='unknown'))
            self.assertEqual(cost(), dict(
                basis=dict(billed=0, estimate=1, unknown=1),
                usage=dict(attempt=1, snapshot=0, unknown=1),
                missing=1, total_usd=None, per_accepted_usd=None))
        with self.subTest('two known bases'):
            self.empty()
            self.evaluation(self.execution())
            self.evaluation(self.execution(cost_basis='billed', usage='snapshot'))
            self.assertEqual(cost(), dict(
                basis=dict(billed=1, estimate=1, unknown=0),
                usage=dict(attempt=1, snapshot=1, unknown=0),
                missing=0, total_usd=None, per_accepted_usd=None))
        with self.subTest('no accepted comparison'):
            self.empty()
            self.evaluation(self.execution(cost_basis='billed'), 'rejected')
            self.execution(cost_basis='billed', cost_usd=1)
            self.assertEqual(cost(), dict(
                basis=dict(billed=2, estimate=0, unknown=0),
                usage=dict(attempt=2, snapshot=0, unknown=0),
                missing=0, total_usd=1.25, per_accepted_usd=None))
        with self.subTest('each value is rounded once from the unrounded sum'):
            self.empty()
            self.evaluation(self.execution(cost_usd=0.0000006))
            self.evaluation(self.execution(cost_usd=0.0000006))
            self.assertEqual((cost()['total_usd'], cost()['per_accepted_usd']),
                             (0.000001, 0.000001))

    def test_duration_counts_zero_as_known_and_null_as_missing(self):
        self.execution()
        self.execution(duration_ms=None)
        self.execution(duration_ms=0)
        self.execution(duration_ms=100)
        self.assertEqual(self.synthetic()['summary']['duration_ms'],
                         dict(known=2, missing=2, total=100))

    def test_every_status_is_counted_per_attempt(self):
        first = self.execution(status='blocked')
        second = self.retry(first, status='cancelled')
        self.retry(second, status='failed')
        summary = self.synthetic()['summary']
        self.assertEqual(summary['status'], dict(completed=0, failed=1, cancelled=1, blocked=1))
        self.assertEqual((summary['comparisons'], summary['attempts'], summary['retries']),
                         (1, 3, 2))

    def test_groups_are_ordered_by_their_fields_and_summed_in_the_summary(self):
        task = self.uid()
        fields = [dict(model='codex/gpt-6.2-sol', effort='low'),
                  dict(model='claude/claude-opus-5-5', effort='high', mode='auto'),
                  dict(model='claude/claude-opus-5-5', effort='high', mode='plan'),
                  dict(model='claude/claude-opus-5-5', effort='high', stage='plan'),
                  dict(model='claude/claude-opus-5-5', effort='high', category='bug'),
                  dict(model='claude/claude-opus-5-5', effort='high', mode='auto')]
        for changed in fields:
            self.execution(task=task, **changed)
        report = self.synthetic()
        keys = ('model', 'effort', 'category', 'stage', 'mode')
        self.assertEqual([tuple(group[key] for key in keys) for group in report['groups']], [
            ('claude/claude-opus-5-5', 'high', 'bug', 'build', 'full-access'),
            ('claude/claude-opus-5-5', 'high', 'feature', 'build', 'auto'),
            ('claude/claude-opus-5-5', 'high', 'feature', 'build', 'plan'),
            ('claude/claude-opus-5-5', 'high', 'feature', 'plan', 'full-access'),
            ('codex/gpt-6.2-sol', 'low', 'feature', 'build', 'full-access')])
        self.assertEqual([group['comparisons'] for group in report['groups']], [1, 2, 1, 1, 1])
        self.assertEqual([group['tasks'] for group in report['groups']], [1, 1, 1, 1, 1])
        self.assertEqual((report['summary']['comparisons'], report['summary']['tasks']), (6, 1))
        for group in report['groups']:
            self.assertEqual(group.keys(), {*keys, *metrics()})

    def test_stage_records_are_counted_but_are_not_attempts(self):
        self.stage()
        self.evaluation(self.execution())
        report = self.report()
        self.assertEqual(report['records'], dict(evaluations=1, executions=1, stages=1))
        self.assertEqual(report['origins']['synthetic']['summary']['attempts'], 1)

    def test_stage_records_above_the_new_task_limit_still_report(self):
        # Issue 138, T3 and scenario S5: snapshots made under the earlier limit of 10.
        self.stage(iteration=8, decision='BLOCKED')
        self.stage(iteration=10)
        done = self.cli(self.snapshot)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)['records'], dict(evaluations=0, executions=0, stages=2))
        self.empty()
        self.stage(iteration=11)
        self.refuse('record')

    def test_report_names_no_record_and_digests_every_record_file(self):
        first = self.execution()
        self.evaluation(self.retry(first))
        self.stage()
        report = self.report()
        text = json.dumps(report)
        for private in (str(self.root), *self.ids):
            self.assertNotIn(private, text)
        lines = sorted(f'{path.parent.name}/{path.name} '
                       f'{hashlib.sha256(path.read_bytes()).hexdigest()}\n'
                       for path in self.snapshot.glob('*/*'))
        self.assertEqual(len(lines), 4)
        self.assertEqual(report['input_sha256'],
                         hashlib.sha256(''.join(lines).encode()).hexdigest())


class ExampleTests(SnapshotCase):
    def test_closed_standard_stream_is_not_written_and_not_an_error_by_itself(self):
        def run(closed, *args):
            return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                                  capture_output=True, timeout=60,
                                  preexec_fn=lambda: os.close(closed))

        report = (EXAMPLE / 'report.json').read_bytes()
        refusal = b'Snapshot inconsistent: layout. Reconcile before analysis.\n'
        for closed, args, expected in (
                (2, [EXAMPLE / 'snapshot'], (0, report, b'')),
                (2, [self.root / 'missing'], (2, b'', b'')),
                (2, [], (2, b'', b'')),
                (1, [self.root / 'missing'], (2, b'', refusal)),
                (1, [], (2, b'', USAGE.encode())),
                (1, [EXAMPLE / 'snapshot'], (1, b'', UNWRITTEN)),
                (1, ['-h'], (1, b'', UNWRITTEN))):
            with self.subTest(closed=closed, args=args):
                done = run(closed, *args)
                self.assertEqual((done.returncode, done.stdout, done.stderr), expected)

    def test_report_that_cannot_be_written_completely_is_a_failure(self):
        def closed_pipe():
            reader, writer = os.pipe()
            os.close(reader)
            return [writer]

        def full_device():
            return [os.open('/dev/full', os.O_WRONLY)]

        def full_pipe_that_does_not_block():
            reader, writer = os.pipe()
            os.set_blocking(writer, False)
            for size in (65536, 1):
                try:
                    while True:
                        os.write(writer, b'\0' * size)
                except BlockingIOError:
                    pass
            return [writer, reader]

        targets = [closed_pipe, full_pipe_that_does_not_block]
        targets += [full_device] if os.path.exists('/dev/full') else []
        for flags in ([], ['-u']):
            for target in targets:
                for args in ([EXAMPLE / 'snapshot'], ['-h']):
                    with self.subTest(flags=flags, target=target.__name__, args=args):
                        opened = target()
                        try:
                            done = subprocess.run(
                                [sys.executable, *flags, str(SCRIPT), *map(str, args)],
                                stdout=opened[0], stderr=subprocess.PIPE, timeout=60)
                        finally:
                            for descriptor in opened:
                                os.close(descriptor)
                        self.assertEqual((done.returncode, done.stderr), (1, UNWRITTEN))

            # A file size limit cuts the result short; the exit status must say so.
            for args, limit, complete in (([EXAMPLE / 'snapshot'], 1024,
                                           (EXAMPLE / 'report.json').read_bytes()),
                                          (['-h'], 16, HELP.encode())):
                with self.subTest(flags=flags, args=args, limit=limit):
                    cut = self.root / 'cut'
                    with cut.open('wb') as stdout:
                        done = subprocess.run(
                            [sys.executable, *flags, str(SCRIPT), *map(str, args)],
                            stdout=stdout, stderr=subprocess.PIPE, timeout=60,
                            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE,
                                                                  (limit, limit)))
                    self.assertEqual((done.returncode, done.stderr), (1, UNWRITTEN))
                    self.assertEqual(cut.read_bytes(), complete[:limit])

    def test_failing_standard_error_does_not_change_the_exit_status(self):
        def closed_pipe():
            reader, writer = os.pipe()
            os.close(reader)
            return writer

        def full_device():
            return os.open('/dev/full', os.O_WRONLY)

        targets = [closed_pipe] + ([full_device] if os.path.exists('/dev/full') else [])
        for flags in ([], ['-u']):
            for target in targets:
                for args in ([self.root / 'missing'], []):
                    with self.subTest(flags=flags, target=target.__name__, args=args):
                        stderr = target()
                        try:
                            done = subprocess.run(
                                [sys.executable, *flags, str(SCRIPT), *map(str, args)],
                                stdout=subprocess.PIPE, stderr=stderr, timeout=60)
                        finally:
                            os.close(stderr)
                        self.assertEqual((done.returncode, done.stdout), (2, b''))
                with self.subTest(flags=flags, target=target.__name__, both=True):
                    stdout, stderr = target(), target()
                    try:
                        done = subprocess.run(
                            [sys.executable, *flags, str(SCRIPT), str(EXAMPLE / 'snapshot')],
                            stdout=stdout, stderr=stderr, timeout=60)
                    finally:
                        os.close(stdout)
                        os.close(stderr)
                    self.assertEqual(done.returncode, 1)

    def test_write_repeats_until_every_byte_is_accepted(self):
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        calls = []

        def seven_bytes_at_most(descriptor, data):
            calls.append(len(data))
            return os_write(descriptor, data[:7])

        os_write = os.write
        with mock.patch.object(execution_report.os, 'write', seven_bytes_at_most):
            self.assertIs(execution_report.write(writer, 'twenty-one characters'), True)
        self.assertEqual(os.read(reader, 100), b'twenty-one characters\n')
        self.assertEqual(calls, [22, 15, 8, 1])

        with mock.patch.object(execution_report.os, 'write', lambda descriptor, data: 0):
            self.assertIs(execution_report.write(writer, 'never accepted'), False)

    @unittest.skipUnless(os.path.exists('/dev/full'), 'needs a device that is always full')
    def test_failed_write_leaves_the_descriptors_of_the_process_as_they_were(self):
        child = ('import json, os, sys\n'
                 'import execution_report\n'
                 'before = sorted(os.listdir("/dev/fd"))\n'
                 'codes = [execution_report.main(["--help"]) for _ in range(3)]\n'
                 'same = os.fstat(1).st_rdev == os.stat("/dev/full").st_rdev\n'
                 'after = sorted(os.listdir("/dev/fd"))\n'
                 'os.write(3, json.dumps([codes, same, before == after]).encode())\n')
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        full = os.open('/dev/full', os.O_WRONLY)
        try:
            os.set_inheritable(writer, True)
            done = subprocess.run(
                [sys.executable, '-c', child], cwd=SCRIPT.parent, stdout=full,
                stderr=subprocess.PIPE, timeout=60, close_fds=False,
                preexec_fn=lambda: os.dup2(writer, 3))
        finally:
            os.close(full)
            os.close(writer)
        self.assertEqual((done.returncode, done.stderr), (0, UNWRITTEN * 3))
        self.assertEqual(json.loads(os.read(reader, 100)), [[1, 1, 1], True, True])

    def test_output_bytes_do_not_depend_on_buffering_or_optimization(self):
        report = (EXAMPLE / 'report.json').read_bytes()
        refusal = b'Snapshot inconsistent: layout. Reconcile before analysis.\n'
        for flags in (['-u'], ['-OO'], ['-u', '-OO']):
            for args, expected in (
                    ([EXAMPLE / 'snapshot'], (0, report, b'')),
                    (['-h'], (0, HELP.encode(), b'')),
                    ([], (2, b'', USAGE.encode())),
                    ([self.root / 'missing'], (2, b'', refusal))):
                with self.subTest(flags=flags, args=args):
                    done = subprocess.run(
                        [sys.executable, *flags, str(SCRIPT), *map(str, args)],
                        capture_output=True, timeout=60)
                    self.assertEqual((done.returncode, done.stdout, done.stderr), expected)

    def test_output_bytes_do_not_depend_on_the_stream_encoding(self):
        report = (EXAMPLE / 'report.json').read_bytes()
        refusal = b'Snapshot inconsistent: layout. Reconcile before analysis.\n'
        for encoding in ('utf-8-sig', 'utf-16', 'latin-1'):
            env = dict(os.environ, PYTHONIOENCODING=encoding)
            for args, expected in (
                    ([EXAMPLE / 'snapshot'], (0, report, b'')),
                    (['-h'], (0, HELP.encode(), b'')),
                    ([], (2, b'', USAGE.encode())),
                    ([self.root / 'missing'], (2, b'', refusal))):
                with self.subTest(encoding=encoding, args=args):
                    done = self.cli(*args, env=env)
                    self.assertEqual((done.returncode, done.stdout, done.stderr), expected)

    def test_run_writes_no_bytecode_cache_even_under_a_file_size_limit(self):
        report = (EXAMPLE / 'report.json').read_bytes()
        scripts = ('execution_report.py', 'execution_records.py', 'sdlc_state.py')
        env = {name: value for name, value in os.environ.items()
               if name not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}
        for flags in ([], ['-u'], ['-OO']):
            copy = self.root / ('copy' + ''.join(flags))
            copy.mkdir()
            for name in scripts:
                shutil.copy(SCRIPT.with_name(name), copy / name)
            # The 5326 bytes of the report also cut a cache file short, as an
            # interpreter would write one for an imported module.
            for limit in (5326, None):
                with self.subTest(flags=flags, limit=limit):
                    done = subprocess.run(
                        [sys.executable, *flags, str(copy / 'execution_report.py'),
                         str(EXAMPLE / 'snapshot')],
                        capture_output=True, timeout=60, cwd=self.root, env=env,
                        preexec_fn=(lambda: resource.setrlimit(
                            resource.RLIMIT_FSIZE, (limit, limit))) if limit else None)
                    self.assertEqual((done.returncode, done.stdout, done.stderr),
                                     (0, report, b''))
                    self.assertEqual(sorted(path.name for path in copy.iterdir()),
                                     sorted(scripts))

    def test_importing_the_module_keeps_the_bytecode_setting_of_the_program(self):
        copy = self.root / 'copy'
        copy.mkdir()
        for name in ('execution_report.py', 'execution_records.py', 'sdlc_state.py'):
            shutil.copy(SCRIPT.with_name(name), copy / name)
        env = {name: value for name, value in os.environ.items()
               if name not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}
        for setting in (False, True):
            with self.subTest(setting=setting):
                done = subprocess.run(
                    [sys.executable, '-c',
                     'import sys; sys.dont_write_bytecode = %r; sys.path.insert(0, %r); '
                     'import execution_report; print(sys.dont_write_bytecode)'
                     % (setting, str(copy))],
                    capture_output=True, timeout=60, cwd=self.root, env=env)
                self.assertEqual((done.returncode, done.stdout, done.stderr),
                                 (0, b'%s\n' % str(setting).encode(), b''))

    def test_documented_example_gives_the_documented_report_on_every_run(self):
        runs = [self.cli(EXAMPLE / 'snapshot') for _ in range(2)]
        for done in runs:
            self.assertEqual((done.returncode, done.stderr), (0, b''))
            self.assertEqual(done.stdout, (EXAMPLE / 'report.json').read_bytes())

        # Expected values are derived by hand from the eleven example records.
        files = sorted(path for path in (EXAMPLE / 'snapshot').rglob('*') if path.is_file())
        names = [path.relative_to(EXAMPLE / 'snapshot').as_posix() for path in files]
        self.assertEqual([name.split('/')[0] for name in names],
                         ['evaluations'] * 5 + ['executions'] * 5 + ['stages'])
        digest = hashlib.sha256()
        for name, path in zip(names, files):
            digest.update(f'{name} {hashlib.sha256(path.read_bytes()).hexdigest()}\n'.encode())
        build = metrics(
            tasks=2, comparisons=2, attempts=3, retries=1, status=dict(completed=2, failed=1),
            first=dict(accepted=1, rejected=1), final=dict(accepted=2),
            duration_ms=dict(known=3, total=120000),
            cost=dict(basis=dict(estimate=3), usage=dict(attempt=3), total_usd=0.6,
                      per_accepted_usd=0.3))
        review = metrics(
            tasks=1, comparisons=2, attempts=2, status=dict(completed=2),
            first=dict(rejected=1, unverified=1), final=dict(rejected=1, unverified=1),
            duration_ms=dict(missing=2),
            cost=dict(basis=dict(unknown=2), usage=dict(unknown=2), missing=2))
        summary = metrics(
            tasks=2, comparisons=4, attempts=5, retries=1, status=dict(completed=4, failed=1),
            first=dict(accepted=1, rejected=2, unverified=1),
            final=dict(accepted=2, rejected=1, unverified=1),
            duration_ms=dict(known=3, missing=2, total=120000),
            cost=dict(basis=dict(estimate=3, unknown=2), usage=dict(attempt=3, unknown=2),
                      missing=2))
        self.assertEqual(json.loads(runs[0].stdout), dict(
            format=1, input_sha256=digest.hexdigest(),
            records=dict(evaluations=5, executions=5, stages=1),
            origins=dict(
                live=dict(summary=metrics(), groups=[]),
                pilot=dict(summary=metrics(), groups=[]),
                synthetic=dict(summary=summary, groups=[
                    dict(review, model='antigravity/gemini-4-neon', effort='high',
                         category='review', stage='pr-review', mode='auto'),
                    dict(build, model='codex/gpt-6.2-sol', effort='high', category='feature',
                         stage='build', mode='full-access')]))))

    def test_example_records_are_synthetic_and_canonical(self):
        for path in (EXAMPLE / 'snapshot').rglob('*.json'):
            row = json.loads(path.read_bytes())
            self.assertEqual(path.read_bytes(), records.encode(row))
            self.assertEqual(row.get('origin', 'synthetic'), 'synthetic')
            self.assertRegex(row['id'], '^00000000-0000-4000-8000-000000000[0-9]{3}$')


if __name__ == '__main__':
    unittest.main()
