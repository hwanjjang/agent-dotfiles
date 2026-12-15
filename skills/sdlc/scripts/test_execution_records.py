"""Exercise local state binding, offline recovery and conditional delivery."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import execution_records as records
import sdlc_state as state
import session_usage


def uid():
    return str(uuid.uuid4())


class RecordTests(unittest.TestCase):
    def test_new_appends_require_one_same_scope_chain(self):
        for options in ({}, {'offline': True, 'strict_chain': False}):
            root = dict(self.row, id=uid(), comparison=uid())
            retry = dict(root, id=uid(), retry_of=root['id'], effort='low')
            self.call(root, offline=True)
            self.call(retry, offline=True)
            tail = dict(retry, retry_of=retry['id'])
            invalid = {
                'second root': dict(root, id=uid()),
                'stale sibling': dict(retry, id=uid()),
                'stage': dict(tail, id=uid(), stage='pr-review'),
                'task': dict(tail, id=uid(), task=uid()),
                'origin': dict(tail, id=uid(), origin='pilot'),
            }
            for case, event in invalid.items():
                with self.subTest(case=case, options=options):
                    self.assert_rejected(event, **options)

    def test_rejected_retry_can_be_resubmitted_after_predecessor(self):
        self.call(offline=True)
        retry = dict(self.row, id=uid(), retry_of=self.row['id'])
        self.assert_rejected(retry)
        self.call(self.row, offline=True, strict_chain=True)
        self.assertEqual(self.call(retry)['pending'], 0)
        expected = {f"model-effort-router/v1/executions/{item['id']}.json": records.encode(item)
                    for item in (self.row, retry)}
        self.assertEqual(self.objects, expected)
        self.assertEqual(self.call(retry, strict_chain=True)['delivered'], 0)

    def test_exact_missing_predecessor_completes_recorded_chain(self):
        predecessor = dict(self.row, id=uid(), retry_of=self.row['id'])
        tail = dict(self.row, id=uid(), retry_of=predecessor['id'])
        self.seed_history(self.row, tail)
        before = self.stored_bodies()
        self.assertEqual(self.call(predecessor, offline=True, strict_chain=True)['pending'], 3)
        self.assertEqual(self.stored_bodies(), before | {predecessor['id']: records.encode(predecessor)})
        self.assertFalse(self.calls)

    def test_predecessor_recovery_rejects_a_still_invalid_comparison(self):
        for case in ('missing link', 'fork', 'cycle', 'second root', 'scope'):
            with self.subTest(case=case):
                root = dict(self.row, id=uid(), comparison=uid())
                tail = dict(root, id=uid(), retry_of=root['id'])
                extra = dict(root, id=uid())
                history = [tail]
                if case == 'missing link':
                    root = dict(root, retry_of=extra['id'])
                elif case == 'fork':
                    history.append(dict(tail, id=extra['id']))
                elif case == 'cycle':
                    other = dict(extra, id=uid(), retry_of=extra['id'])
                    history.extend((dict(extra, retry_of=other['id']), other))
                elif case == 'second root':
                    history.append(extra)
                else:
                    history = [dict(tail, stage='pr-review')]
                self.seed_history(*history)
                self.assert_rejected(root)

    def test_legacy_invalid_comparison_can_be_replayed_and_flushed(self):
        retry = dict(self.row, id=uid(), stage='pr-review', retry_of=self.row['id'])
        self.seed_history(retry, self.row)
        before = self.stored_bodies()
        self.assertEqual(self.call(retry, offline=True, strict_chain=True)['pending'], 2)
        self.assert_rejected(dict(retry, effort='low'), strict_chain=True)
        self.assertEqual(self.call()['pending'], 0)
        self.assertCountEqual(self.objects.values(), before.values())
        self.assertEqual(self.stored_bodies(), before)

    def seed_history(self, *rows):
        self.call(offline=True)
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            conn.executemany('INSERT INTO events(id,body) VALUES (?,?)',
                             ((row['id'], records.encode(row)) for row in rows))

    def stored_bodies(self):
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            return dict(conn.execute('SELECT id,body FROM events'))

    def assert_rejected(self, row, **options):
        before = self.stored_bodies()
        with self.assertRaises(ValueError):
            self.call(row, **options)
        self.assertEqual(self.stored_bodies(), before)
        self.assertFalse(self.calls)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name).resolve()
        self.config = dict(bucket='example-routing-data', owner='123456789012',
                           region='ap-northeast-2', profile='example')
        self.cfg = self.store / 'destination.json'
        self.cfg.touch(mode=0o600)
        self.cfg.write_text(json.dumps(self.config))
        self.row = dict(version=1, kind='execution', id=uid(), task=uid(), comparison=uid(),
                        stage='build', category='feature', origin='live', status='failed',
                        at='2026-12-13T01:23:00Z', model='codex/gpt-6.2-sol', effort='high',
                        mode='full-access', artifact=None, usage='snapshot', input_tokens=8,
                        cached_tokens=12, cost_usd=None, cost_basis='unknown')
        self.objects = {}
        self.calls = []
        self.event = self.store / 'input.json'
        self.event.touch(mode=0o600)

    def aws(self, args, **kwargs):
        self.assertGreater(kwargs['timeout'], 0)
        self.calls.append(args)
        def value(k):
            return args[args.index(k)+1]
        self.assertEqual(value('--expected-bucket-owner'), self.config['owner'])
        key = value('--key')
        if 'put-object' in args:
            self.assertEqual(value('--if-none-match'), '*')
            self.assertEqual(value('--server-side-encryption'), 'aws:kms')
            data = Path(value('--body')).read_bytes()
            self.assertEqual(value('--checksum-sha256'), base64.b64encode(hashlib.sha256(data).digest()).decode())
            self.objects.setdefault(key, data)
            raise subprocess.TimeoutExpired('aws', 1)
        self.assertIn('head-object', args)
        self.assertEqual(value('--checksum-mode'), 'ENABLED')
        digest = base64.b64encode(hashlib.sha256(self.objects[key]).digest()).decode()
        return subprocess.CompletedProcess(args, 0, json.dumps(dict(
            ChecksumSHA256=digest, ServerSideEncryption='aws:kms')).encode())

    def call(self, row=None, **kw):
        if row is not None:
            self.event.write_text(json.dumps(row))
        with patch.object(records, 'aws_run', side_effect=self.aws):
            return records.process(self.store, self.event if row is not None else None, **kw)

    def finish(self, row, *options, started_at='2026-12-13T01:22:59.998001Z'):
        self.event.write_text(json.dumps(row))
        argv = ['execution_records.py', 'finish', '--store', str(self.store),
                '--event', str(self.event), '--started-at', started_at, *options]
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch.object(sys, 'argv', argv), patch.object(records, 'aws_run') as aws,
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                status = records.main()
            except SystemExit as exc:
                status = exc.code
            aws.assert_not_called()
        return status, stdout.getvalue(), stderr.getvalue()

    def test_finish_enqueues_timed_attempt_with_explicit_gaps(self):
        row = dict(self.row, origin='synthetic', usage='unknown', input_tokens=None, cached_tokens=None)
        status, stdout, stderr = self.finish(row)
        self.assertEqual(status, 0, stderr)
        self.assertEqual(json.loads(stdout), dict(id=row['id'], pending=1, delivered=0,
                                                  duration_ms=1, usage='unknown', assessment='pending',
                                                  coverage=dict(measured=0, missing=1, reasons={
                                                      'usage-unavailable': 'Check finalized boundaries and counters.'})))
        self.assertEqual(self.stored_bodies(), {row['id']: records.encode(dict(row, duration_ms=1))})

    def private_input(self, name, content):
        path = self.store / name
        path.touch(mode=0o600)
        path.write_text(content)
        return path

    def assessed_finish(self):
        self.worker = dict(self.row, id=uid(), comparison=uid(), origin='synthetic', usage='unknown',
                           input_tokens=None, cached_tokens=None, model='claude/claude-sonnet-5-5')
        self.assessment = dict(version=1, kind='evaluation', id=uid(), execution=self.worker['id'],
                               at=self.worker['at'], outcome='accepted', method='test')
        self.evaluation_file = self.private_input('private-assessment.json', json.dumps(self.assessment))
        self.evidence_file = self.private_input('private-evidence.txt', 'private-evidence-content')
        self.session_id = f'private-session-{uid()}'
        self.log_file = self.private_input('private-log.jsonl',
                                           json.dumps(self.claude_entry('private-request')) + '\n')
        source = self.private_input('private-source.json', json.dumps(dict(session_id=self.session_id,
                                                                          path=str(self.log_file))))
        self.source_options = ('--session-source', str(source))
        self.evaluation_options = ('--evaluation', str(self.evaluation_file),
                                   '--evaluation-evidence', str(self.evidence_file))
        self.assessed_options = self.source_options + self.evaluation_options

    def claude_entry(self, request, output=2000):
        return dict(type='assistant', requestId=request, sessionId=self.session_id,
                    message=dict(id=f'message-{request}', model='claude-sonnet-5-5',
                                 stop_reason='end_turn', usage=dict(
                                     input_tokens=10000, cache_read_input_tokens=2000,
                                     cache_creation_input_tokens=1500, output_tokens=output,
                                     cache_creation=dict(ephemeral_5m_input_tokens=1000,
                                                         ephemeral_1h_input_tokens=500))))

    def append_claude(self, log, *entries):
        with log.open('a') as stream:
            for entry in entries:
                stream.write(json.dumps(entry) + '\n')

    def claude_checkpoint(self, name, log):
        checkpoint = session_usage.capture_checkpoint(
            self.worker['model'], dict(session_id=self.session_id, path=str(log)))
        return self.private_input(f'{name}-checkpoint.json', json.dumps(checkpoint))

    def pair_file(self, name, before, after):
        return self.private_input(f'{name}-pair.json', json.dumps(dict(before=str(before), after=str(after))))

    def outbox_snapshot(self):
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            tables = ('target', 'events', 'session_bindings', 'session_slices', 'evaluation_evidence')
            return {table: conn.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
                    for table in tables if records.table_exists(conn, table)}

    def assert_finish_rejected(self, row, *options, **kwargs):
        status, stdout, stderr = self.finish(row, *options, **kwargs)
        self.assertEqual(status, 2)
        self.assertEqual(stdout, '')
        self.assertTrue(stderr)
        for marker in (str(self.store), 'private-', 'Traceback'):
            self.assertNotIn(marker, stderr)

    def gemini_slice(self, sid='private-slice', before=1, after=2):
        model = 'antigravity/gemini-4-neon'
        paths = {}
        for tag, scale in (('before', before), ('after', after)):
            ccusage = dict(sessionId=sid, modelsUsed=['gemini-4-neon'],
                           inputTokens=5*scale, cacheReadTokens=3*scale, outputTokens=2*scale,
                           cacheCreationTokens=0, totalTokens=16*scale)
            report = self.private_input(f'{scale}-{tag}-report.json', json.dumps(dict(sessions=[ccusage])))
            capture = session_usage.capture_checkpoint(model, dict(
                session_id=sid, path=str(report), reasoning_tokens=6*scale))
            paths[tag] = self.private_input(f'{scale}-{tag}-checkpoint.json', json.dumps(capture))
        return self.pair_file(f'{before}-{after}', paths['before'], paths['after'])

    def test_slice_finish_replay_conflicts_and_source_free_export(self):
        self.assessed_finish()
        pair = self.gemini_slice()
        row = dict(self.worker, model='antigravity/gemini-4-neon')
        cancelled = dict(row, id=uid(), status='cancelled')
        self.assertEqual(self.finish(cancelled)[0], 0)
        row['retry_of'] = cancelled['id']
        options = ('--session-source', str(pair), *self.evaluation_options)
        status, stdout, stderr = self.finish(row, *options)
        self.assertEqual(status, 0, stderr)
        coverage = json.loads(stdout)['coverage']
        self.assertEqual((coverage['measured'], coverage['missing']), (1, 1))
        self.assertEqual(set(coverage['reasons']), {'usage-unavailable'})
        bodies = self.stored_bodies()
        self.assertEqual(bodies[cancelled['id']], records.encode(dict(cancelled, duration_ms=1)))
        stored = dict(row, duration_ms=1, usage='attempt', cost_basis='estimate',
                      cost_usd=.00013545, output_tokens=8, input_tokens=8, cached_tokens=3,
                      cache_write_tokens=0)
        self.assertEqual(bodies[row['id']], records.encode(stored))
        self.assertEqual(self.finish(row, *options)[0], 0)
        self.assert_finish_rejected(dict(row, status='completed'), *options)
        self.assert_finish_rejected(dict(row, id=uid(), comparison=uid()),
                                    '--session-source', str(pair))
        moved = self.gemini_slice(before=2, after=3)
        self.assert_finish_rejected(row, '--session-source', str(moved))
        self.assertEqual(self.stored_bodies(), bodies)
        for artifact in (*self.store.glob('*-report.json'), *self.store.glob('*-checkpoint.json'), pair):
            artifact.unlink()
        self.assertEqual(session_usage.export_bound({row['id']: stored}, self.store), dict(
            attempts={row['id']: [dict(uncached=5, read=3, output=8, write_short=0, write_long=0)]},
            overhead_usd={}))

    def test_claude_adjacent_and_separated_slices_deduplicate_requests(self):
        self.assessed_finish()
        log = self.log_file
        before_first = self.claude_checkpoint('prior', log)
        first = self.claude_entry('first', 2100)
        self.append_claude(log, first, first)
        after_first = self.claude_checkpoint('first', log)
        self.append_claude(log, first, self.claude_entry('second', 2200))
        after_second = self.claude_checkpoint('second', log)
        self.append_claude(log, self.claude_entry('unclaimed', 2300))
        before_last = self.claude_checkpoint('gap', log)
        self.append_claude(log, self.claude_entry('last', 2400))
        after_last = self.claude_checkpoint('last', log)

        # Submit the adjacent interval last. Its selected log also proves the later claim.
        for name, before, after, output in (
            ('first', before_first, after_first, 2100),
            ('last', before_last, after_last, 2400),
            ('second', after_first, after_second, 2200),
        ):
            with self.subTest(interval=name):
                row = dict(self.worker, id=uid(), comparison=uid())
                pair = self.pair_file(name, before, after)
                self.call(row, offline=True, session_source=pair)
                stored = json.loads(self.stored_bodies()[row['id']])
                self.assertEqual((stored['input_tokens'], stored['output_tokens']), (13500, output))
        self.assertEqual(len(self.outbox_snapshot()['session_slices']), 3)

    def test_claude_finish_rejects_conflicting_post_checkpoint_records(self):
        self.assessed_finish()
        before = self.claude_checkpoint('before', self.log_file)
        claimed = self.claude_entry('claimed', 2100)
        self.append_claude(self.log_file, claimed)
        after = self.claude_checkpoint('after', self.log_file)
        pair = self.pair_file('claude', before, after)
        options = ('--session-source', str(pair), *self.evaluation_options)
        prefix = self.log_file.read_bytes()
        self.call(offline=True)
        stored = self.outbox_snapshot()

        changed = self.claude_entry('claimed', 2150)
        for label, suffix in (
            ('changed counters', json.dumps(changed) + '\n'),
            ('changed message ID', json.dumps(dict(
                claimed, message=dict(claimed['message'], id='different-message'))) + '\n'),
            ('reused message ID', json.dumps(dict(claimed, requestId='different-request')) + '\n'),
            ('changed counters without LF', json.dumps(changed)),
            ('torn JSON', json.dumps(changed)[:-1]),
        ):
            with self.subTest(record=label):
                self.log_file.write_bytes(prefix)
                self.append_claude(self.log_file, self.claude_entry('unrelated'))
                with self.log_file.open('a') as stream:
                    stream.write(suffix)
                self.assert_finish_rejected(self.worker, *options)
                self.assertEqual(self.outbox_snapshot(), stored)

        unrelated = self.claude_entry('unrelated', 9999)
        for first, last in ((unrelated, claimed), (claimed, unrelated)):
            self.log_file.write_bytes(prefix)
            self.append_claude(self.log_file, first)
            with self.log_file.open('a') as stream:
                stream.write(json.dumps(last))
            status, _, stderr = self.finish(self.worker, *options)
            self.assertEqual(status, 0, stderr)
        row = json.loads(self.stored_bodies()[self.worker['id']])
        self.assertEqual(row['output_tokens'], 2100)

    def test_claude_disjoint_fork_does_not_change_claims(self):
        self.assessed_finish()
        before = self.claude_checkpoint('before', self.log_file)
        self.append_claude(self.log_file, self.claude_entry('accepted'))
        after = self.claude_checkpoint('after', self.log_file)
        pair = self.pair_file('accepted', before, after)
        status, _, stderr = self.finish(self.worker, '--session-source', str(pair), *self.evaluation_options)
        self.assertEqual(status, 0, stderr)
        stored = self.outbox_snapshot()

        log = self.private_input('fork.jsonl', self.log_file.read_text().replace('private-request', 'private-changed'))
        fork_start = self.claude_checkpoint('fork-start', log)
        self.assertEqual(json.loads(fork_start.read_text())['anchor'][0],
                         json.loads(after.read_text())['anchor'][0])
        self.append_claude(log, self.claude_entry('later'))
        fork = self.pair_file('fork', fork_start, self.claude_checkpoint('fork-end', log))
        self.assert_finish_rejected(dict(self.worker, id=uid(), comparison=uid()),
                                    '--session-source', str(fork))
        self.assertEqual(self.outbox_snapshot(), stored)

    def test_whole_and_slice_claims_conflict_in_both_orders(self):
        for slice_first in (False, True):
            with self.subTest(slice_first=slice_first):
                self.assessed_finish()
                before = self.claude_checkpoint('before', self.log_file)
                self.append_claude(self.log_file, self.claude_entry('later'))
                after = self.claude_checkpoint('after', self.log_file)
                slice_source = ('--session-source', str(self.pair_file('slice', before, after)))
                first, second = (slice_source, self.source_options) if slice_first else (
                    self.source_options, slice_source)
                status, _, stderr = self.finish(self.worker, *first)
                self.assertEqual(status, 0, stderr)
                stored = self.outbox_snapshot()
                self.assert_finish_rejected(dict(self.worker, id=uid(), comparison=uid()), *second)
                self.assertEqual(self.finish(self.worker, *first)[0], 0)
                self.assertEqual(self.outbox_snapshot(), stored)

    def test_slice_guard_blocks_legacy_insert_and_upgrades_existing_outbox(self):
        self.assessed_finish()
        pair = self.gemini_slice()
        row = dict(self.worker, model='antigravity/gemini-4-neon')
        status, _, stderr = self.finish(row, '--session-source', str(pair))
        self.assertEqual(status, 0, stderr)
        db = self.store / 'outbox.sqlite3'
        for upgrade in (False, True):
            with self.subTest(upgrade=upgrade):
                if upgrade:
                    # Simulate an old slice-only schema, before the persistent guard existed.
                    with sqlite3.connect(db) as conn:
                        conn.execute('DROP TABLE IF EXISTS session_bindings')
                    self.call(dict(self.row, id=uid(), comparison=uid()), offline=True)
                stored = self.outbox_snapshot()
                with sqlite3.connect(db) as conn:
                    identity, requests = conn.execute(
                        'SELECT session_hash, requests FROM session_slices').fetchone()
                    with self.assertRaises(sqlite3.IntegrityError), conn:
                        pending = dict(self.row, id=uid(), comparison=uid())
                        conn.execute('INSERT INTO events(id,body) VALUES (?,?)',
                                     (pending['id'], records.encode(pending)))
                        conn.execute('CREATE TABLE IF NOT EXISTS session_bindings (execution TEXT PRIMARY KEY, '
                                     'session_hash TEXT NOT NULL UNIQUE, requests BLOB NOT NULL)')
                        conn.execute('INSERT OR IGNORE INTO session_bindings VALUES (?, ?, ?)',
                                     (uid(), identity, requests))
                self.assertEqual(stored.get('session_bindings'), [])
                self.assertEqual(self.outbox_snapshot(), stored)

        unrelated = dict(self.worker, id=uid(), comparison=uid())
        self.assertEqual(self.finish(unrelated, *self.source_options)[0], 0)
        stored = self.outbox_snapshot()
        self.assertEqual(self.finish(unrelated, *self.source_options)[0], 0)
        self.assertEqual(self.outbox_snapshot(), stored)

    def test_dedicated_rejections_keep_the_existing_sanitized_diagnostic(self):
        self.assessed_finish()
        row = dict(self.worker, model='antigravity/gemini-4-neon')
        report = self.private_input('private-report.json', '{"sessions":[]}')
        source = self.private_input('private-dedicated.json', json.dumps(dict(
            session_id='private-sentinel', path=str(report), reasoning_tokens=0)))
        options = ('--session-source', str(source))
        diagnostic = 'Check private inputs, committed history, store permissions and identity conflicts.\n'
        self.call(offline=True)
        prior = self.outbox_snapshot()
        self.assertEqual(self.finish(row, *options), (2, '', diagnostic))
        self.assertEqual(self.outbox_snapshot(), prior)
        report.write_text(json.dumps(dict(sessions=[dict(
            sessionId='private-sentinel', modelsUsed=['gemini-4-neon'], inputTokens=2,
            cacheReadTokens=0, outputTokens=2, cacheCreationTokens=0, totalTokens=4)])))
        self.assertEqual(self.finish(row, *options)[0], 0)
        prior = self.outbox_snapshot()
        self.assertEqual(self.finish(dict(row, id=uid(), comparison=uid()), *options), (2, '', diagnostic))
        self.assertEqual(self.finish(row, *options)[0], 0)
        self.assertEqual(self.outbox_snapshot(), prior)

    def test_concurrent_overlapping_slices_commit_one_execution_and_evaluation(self):
        self.assessed_finish()
        self.call(offline=True)
        submissions = {}
        for number, pair in enumerate((self.gemini_slice(before=1, after=3),
                                       self.gemini_slice(before=2, after=4))):
            row = dict(self.worker, id=uid(), comparison=uid(), model='antigravity/gemini-4-neon')
            evaluation = dict(self.assessment, id=uid(), execution=row['id'])
            submissions[row['id']] = (
                self.private_input(f'event-{number}.json', json.dumps(row)),
                self.private_input(f'evaluation-{number}.json', json.dumps(evaluation)),
                pair,
            )

        ready = Barrier(2, timeout=10)
        prepare_session = records.prepare_session

        def prepare(*args):
            claim = prepare_session(*args)
            ready.wait()
            return claim

        def finish(execution):
            event, evaluation, pair = submissions[execution]
            try:
                records.process(self.store, event, session_source=pair, evaluation=evaluation,
                                evaluation_evidence=self.evidence_file, started_at=self.worker['at'])
            except records.SessionConflict:
                return None
            return execution

        with patch.object(records, 'prepare_session', side_effect=prepare):
            with ThreadPoolExecutor(max_workers=2) as writers:
                results = list(writers.map(finish, submissions))
        self.assertEqual(results.count(None), 1)
        winner = next(result for result in results if result is not None)
        evaluation = json.loads(submissions[winner][1].read_text())
        stored = self.outbox_snapshot()
        self.assertEqual(set(self.stored_bodies()), {winner, evaluation['id']})
        self.assertEqual([row[0] for row in stored['session_slices']], [winner])
        self.assertEqual([row[0] for row in stored['evaluation_evidence']], [evaluation['id']])
        self.assertEqual(finish(winner), winner)
        self.assertEqual(self.outbox_snapshot(), stored)

    def test_finish_coverage_is_task_and_origin_scoped_and_transactional(self):
        self.assessed_finish()
        initial = dict(self.worker, status='failed')
        self.assertEqual(self.finish(initial)[0], 0)
        for change in (dict(task=uid()), dict(origin='pilot')):
            self.call(dict(dict(initial, id=uid(), comparison=uid()), **change), offline=True)
        retry = dict(initial, id=uid(), status='completed', retry_of=initial['id'])
        options = self.source_options
        status, stdout, stderr = self.finish(retry, *options)
        self.assertEqual(status, 0, stderr)
        coverage = json.loads(stdout)['coverage']
        self.assertEqual((coverage['measured'], coverage['missing']), (1, 1))
        self.assertEqual(set(coverage['reasons']), {'usage-unavailable'})
        before = self.stored_bodies()
        with patch.object(records, 'finish_coverage', side_effect=ValueError):
            self.assert_finish_rejected(retry, *options)
            self.assessed_finish()
            pair = self.gemini_slice()
            self.assert_finish_rejected(dict(self.worker, model='antigravity/gemini-4-neon'),
                                        '--session-source', str(pair), *self.evaluation_options)
        self.assertEqual(self.stored_bodies(), before)
        recovered = self.outbox_snapshot()
        self.assertEqual(len(recovered['session_bindings']), 1)
        self.assertNotIn('session_slices', recovered)
        self.assertNotIn('evaluation_evidence', recovered)

    def test_finish_replays_worker_then_records_retry_and_coordinator(self):
        self.assessed_finish()
        status, _, stderr = self.finish(self.worker, *self.assessed_options)
        self.assertEqual(status, 0, stderr)  # The operator loses this response.
        before = self.outbox_snapshot()
        status, stdout, stderr = self.finish(self.worker, *self.assessed_options)
        self.assertEqual(status, 0, stderr)
        self.assertEqual(json.loads(stdout), dict(id=self.worker['id'], pending=2, delivered=0,
                                                  duration_ms=1, usage='attempt', assessment='accepted',
                                                  coverage=dict(measured=1, missing=0, reasons={})))
        self.assertEqual(self.outbox_snapshot(), before)
        canonical = self.stored_bodies()
        expected = dict(self.worker, usage='attempt', duration_ms=1, input_tokens=13500,
                        cached_tokens=2000, cache_write_tokens=1500, output_tokens=2000,
                        cost_basis='estimate', cost_usd=.0447)
        self.assertEqual(canonical, {self.worker['id']: records.encode(expected),
                                     self.assessment['id']: records.encode(self.assessment)})
        self.assertEqual(len(before['session_bindings']), 1)
        self.assertEqual(before['evaluation_evidence'], [(self.assessment['id'],
                         hashlib.sha256(b'private-evidence-content').hexdigest())])
        status, stdout, stderr = self.finish(self.worker, *self.source_options)
        self.assertEqual(status, 0, stderr)
        self.assertEqual(json.loads(stdout)['assessment'], 'pending')
        self.assertEqual(self.outbox_snapshot(), before)

        retry = dict(self.worker, id=uid(), retry_of=self.worker['id'], status='completed')
        coordinator = dict(self.worker, id=uid(), comparison=uid(), duration_ms=0)
        for row, pending in ((retry, 3), (coordinator, 4)):
            status, stdout, stderr = self.finish(row, started_at=row['at'])
            self.assertEqual(status, 0, stderr)
            self.assertEqual(json.loads(stdout), dict(id=row['id'], pending=pending, delivered=0,
                                                      duration_ms=0, usage='unknown', assessment='pending',
                                                      coverage=dict(measured=1, missing=pending-2, reasons={
                                                          'usage-unavailable': 'Check finalized boundaries and counters.'})))
            self.assertEqual(self.stored_bodies()[row['id']], records.encode(dict(row, duration_ms=0)))
        final = self.outbox_snapshot()
        self.assertEqual(final['session_bindings'], before['session_bindings'])
        self.assertEqual(final['evaluation_evidence'], before['evaluation_evidence'])
        self.assertTrue(all(event[2:] == (0, 0) for event in final['events']))

    def test_finish_rejects_ambiguous_or_invalid_input_without_disclosure(self):
        self.assessed_finish()
        for start in ('private-invalid-time', '2026-12-13T01:23:00+00:00',
                      '2026-12-13T01:22:59.9980010Z', '2026-02-31T01:23:00Z',
                      '2026-12-13T01:23:00.000001Z'):
            with self.subTest(start=start):
                self.assert_finish_rejected(self.worker, started_at=start)
        for changes in (dict(duration_ms=2), dict(usage='snapshot'),
                        dict(cost_basis='estimate', cost_usd=.1)):
            with self.subTest(changes=changes):
                self.assert_finish_rejected(dict(self.worker, **changes))
        invalid_options = [('--offline',), ('--limit=4',), ('--strict-chain',),
                           ('--stage', 'build'), ('--root', str(self.store)), ('--iteration', '1'),
                           ('--task', 'private-task'), ('--private-option',), ('private-value',)]
        for options in invalid_options + [self.evaluation_options[:2], self.evaluation_options[2:]]:
            self.assert_finish_rejected(self.worker, *options)
        for option, value in zip(('--store', '--event', '--started-at', *self.assessed_options[::2]),
                                 (str(self.store), str(self.event), self.worker['at'], *self.assessed_options[1::2])):
            for duplicate in ((option, value), (f'{option}={value}',)):
                with self.subTest(duplicate=duplicate):
                    self.assert_finish_rejected(self.worker, *self.assessed_options, *duplicate)
        for changes in (dict(execution=uid()), dict(at='2026-12-13T01:22:59Z'), dict(supersedes=uid())):
            self.evaluation_file.write_text(json.dumps(dict(self.assessment, **changes)))
            self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.evaluation_file.write_text('{private-malformed-json')
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.assertEqual(self.stored_bodies(), {})

    def test_finish_new_assessment_on_stored_attempt_and_replay_conflicts(self):
        self.assessed_finish()
        self.assertEqual(self.finish(self.worker, *self.assessed_options)[0], 0)
        correction = dict(self.assessment, id=uid(), outcome='rejected', supersedes=self.assessment['id'])
        self.evaluation_file.write_text(json.dumps(correction))
        self.evidence_file.write_text('Second assessment evidence.')
        for _ in range(2):
            status, stdout, stderr = self.finish(self.worker, *self.assessed_options)
            self.assertEqual(status, 0, stderr)
            self.assertEqual(json.loads(stdout)['pending'], 3)
            self.assertEqual(json.loads(stdout)['assessment'], 'rejected')
        before = self.outbox_snapshot()
        self.assert_finish_rejected(dict(self.worker, effort='low'), *self.assessed_options)
        self.assert_finish_rejected(self.worker, *self.assessed_options, started_at=self.worker['at'])
        self.assert_finish_rejected(dict(self.worker, id=uid(), comparison=uid()), *self.source_options)
        self.assert_finish_rejected(dict(self.worker, id=uid(), retry_of=uid()))
        self.assert_finish_rejected(dict(self.worker, id=uid()))
        self.evaluation_file.write_text(json.dumps(dict(correction, id=uid())))
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.evaluation_file.write_text(json.dumps(dict(correction, outcome='unverified')))
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.evaluation_file.write_text(json.dumps(correction))
        self.evidence_file.write_text('Changed evidence.')
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.evidence_file.write_text('Second assessment evidence.')
        entry = json.loads(self.log_file.read_text())
        entry['message']['usage']['output_tokens'] += 1
        self.log_file.write_text(json.dumps(entry) + '\n')
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        entry['message']['usage']['output_tokens'] -= 1
        self.log_file.write_text(json.dumps(entry) + '\n')
        self.cfg.write_text(json.dumps(dict(self.config, bucket='changed-routing-data')))
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.assertEqual(self.outbox_snapshot(), before)

    def test_finish_late_insert_failure_rolls_back_execution_and_both_bindings(self):
        self.assessed_finish()
        self.assertEqual(self.finish(self.worker, *self.assessed_options)[0], 0)
        before = self.outbox_snapshot()
        self.assessed_finish()
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            conn.execute(f'''CREATE TRIGGER fail_assessment BEFORE INSERT ON events
                WHEN NEW.id = '{self.assessment['id']}' AND EXISTS (
                    SELECT 1 FROM events JOIN session_bindings ON execution = id
                    JOIN evaluation_evidence ON evaluation = NEW.id
                    WHERE id = '{self.worker['id']}'
                )
                BEGIN SELECT RAISE(ABORT, 'private-late-failure'); END''')
        self.assert_finish_rejected(self.worker, *self.assessed_options)
        self.assertEqual(self.outbox_snapshot(), before)
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            conn.execute('DROP TRIGGER fail_assessment')
        status, stdout, stderr = self.finish(self.worker, *self.assessed_options)
        self.assertEqual(status, 0, stderr)
        self.assertEqual(json.loads(stdout)['pending'], 4)
        recovered = self.outbox_snapshot()
        self.assertEqual(len(recovered['session_bindings']), 2)
        self.assertEqual(len(recovered['evaluation_evidence']), 2)
        self.assertEqual(self.finish(self.worker, *self.assessed_options)[0], 0)
        self.assertEqual(self.outbox_snapshot(), recovered)

    def test_retry_and_readback_after_uncertain_put(self):
        with patch.object(records, 'aws_run', side_effect=OSError):
            self.event.write_text(json.dumps(self.row))
            self.assertEqual(records.process(self.store, self.event)['pending'], 1)
        self.assertEqual(self.call()['pending'], 0)
        self.assertEqual(self.call(self.row)['pending'], 0)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(json.loads(next(iter(self.objects.values()))), self.row)
        with self.assertRaises(ValueError):
            self.call(dict(self.row, effort='low'))
        self.assertEqual(len(self.objects), 1)

    def test_conflict_is_retained_without_starving_next_record(self):
        self.call(self.row, offline=True)
        self.assertFalse(self.calls)
        def collision(args, **kw):
            self.objects[args[args.index('--key')+1]] = b'other content'
            return self.aws(args, **kw)
        with patch.object(records, 'aws_run', side_effect=collision):
            self.assertEqual(records.process(self.store)['pending'], 1)
        self.assertEqual(self.call(dict(self.row, id=uid(), retry_of=self.row['id'],
                                        status='completed'))['pending'], 1)
        self.assertIn(b'other content', self.objects.values())
        self.cfg.write_text(json.dumps(dict(self.config, bucket='example-changed')))
        with self.assertRaises(ValueError):
            self.call()

    def test_invalid_or_private_payload_never_sent(self):
        for changes in [dict(prompt='private'), dict(model='/private/file'), dict(input_tokens=True),
                        dict(cost_usd=0), dict(cost_basis='estimate'), dict(at='yesterday'),
                        dict(artifact='https://example.com'), dict(retry_of=self.row['id']),
                        dict(status='accepted'), dict(version=True), dict(task='../escape')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call(dict(self.row, **changes))
        self.assertFalse(self.calls)

    def test_evaluation_is_separate_and_can_arrive_later(self):
        self.call(self.row)
        result = dict(version=1, kind='evaluation', id=uid(), execution=self.row['id'],
                      at=self.row['at'], outcome='unverified', method='review')
        with self.assertRaises(ValueError):
            self.call(result, strict_chain=True)
        with self.assertRaises(ValueError):
            self.call(strict_chain=True)
        self.call(result)
        self.call(dict(result, id=uid(), outcome='rejected', supersedes=result['id']))
        self.assertEqual(len(self.objects), 3)

    def test_dedicated_usage_is_reserved_with_canonical_execution(self):
        unknown = dict(self.row, usage='unknown', input_tokens=None, cached_tokens=None,
                       model='claude/claude-sonnet-5-5')
        source = self.store / 'source.json'
        log = self.store / 'private-log.jsonl'
        source.touch(mode=0o600)

        def select(sid, model='claude-sonnet-5-5'):
            log.write_text(json.dumps(dict(type='assistant', requestId='request', sessionId=sid,
                message=dict(id='message', model=model, stop_reason='end_turn', usage=dict(
                    input_tokens=10000, cache_read_input_tokens=2000, cache_creation_input_tokens=1500,
                    output_tokens=2000, cache_creation=dict(ephemeral_5m_input_tokens=1000,
                                                           ephemeral_1h_input_tokens=500))))) + '\n')
            source.write_text(json.dumps(dict(session_id=sid, path=str(log))))

        select('private-session', model='wrong-model')
        with self.assertRaises(ValueError):
            self.call(unknown, session_source=source)
        self.assertFalse(self.calls)
        select('private-session')
        retry = dict(unknown, id=uid(), retry_of=unknown['id'], status='completed')
        with self.assertRaises(ValueError):
            self.call(retry, session_source=source)
        self.assertFalse(self.calls)
        self.call(unknown, offline=True, strict_chain=True)
        self.assertEqual(self.call(retry, offline=True, session_source=source)['pending'], 2)
        self.assertEqual(self.call(retry, offline=True, session_source=source)['pending'], 2)
        conflict = dict(unknown, id=uid(), comparison=uid())
        with self.assertRaises(ValueError):
            self.call(conflict, session_source=source)
        select('different-private-session')
        with self.assertRaises(ValueError):
            self.call(retry, session_source=source)
        self.assertFalse(self.calls)
        self.assertEqual(self.call()['pending'], 0)
        self.assertEqual(len(self.objects), 2)
        canonical = next(body for key, body in self.objects.items() if retry['id'] in key)
        expected = dict(retry, usage='attempt', input_tokens=13500, cached_tokens=2000,
                        cache_write_tokens=1500, output_tokens=2000, cost_basis='estimate', cost_usd=.0447)
        self.assertEqual(canonical, records.encode(expected))
        log.unlink()
        manifest = session_usage.export_bound({unknown['id']: unknown, retry['id']: expected}, self.store)
        self.assertEqual(manifest, dict(attempts={retry['id']: [
            dict(uncached=10000, read=2000, write_short=1000, write_long=500, output=2000)]},
            overhead_usd={}))
        with self.assertRaises(ValueError):
            session_usage.export_bound({retry['id']: dict(expected, input_tokens=13501)}, self.store)

    def test_reviewed_evaluation_checks_exact_target_and_keeps_evidence_private(self):
        notes = self.store / 'private-notes.txt'
        notes.touch(mode=0o600)
        notes.write_text('Observed the recorded attempt pass its focused check.')
        evaluation = dict(version=1, kind='evaluation', id=uid(), execution=self.row['id'],
                          at=self.row['at'], outcome='accepted', method='test')
        with self.assertRaises(ValueError):
            self.call(evaluation, evaluation_evidence=notes)
        self.assertFalse(self.calls)
        self.call(self.row, offline=True, strict_chain=True)
        self.assertEqual(self.call(evaluation, offline=True, evaluation_evidence=notes)['pending'], 2)
        self.assertEqual(self.call(evaluation, offline=True, evaluation_evidence=notes)['pending'], 2)
        other = dict(self.row, id=uid(), comparison=uid())
        self.call(other, offline=True, strict_chain=True)
        wrong = dict(evaluation, id=uid(), execution=other['id'], supersedes=evaluation['id'])
        with self.assertRaises(ValueError):
            self.call(wrong, evaluation_evidence=notes)
        changed_notes = self.store / 'other-notes.txt'
        changed_notes.touch(mode=0o600)
        changed_notes.write_text('Different evidence.')
        with self.assertRaises(ValueError):
            self.call(evaluation, evaluation_evidence=changed_notes)
        self.assertFalse(self.calls)
        correction = dict(evaluation, id=uid(), supersedes=evaluation['id'], outcome='rejected')
        self.assertEqual(self.call(correction, offline=True, evaluation_evidence=changed_notes)['pending'], 4)
        self.assertEqual(self.call()['pending'], 0)
        self.assertIn(records.encode(evaluation), self.objects.values())
        self.assertIn(records.encode(correction), self.objects.values())

    def test_reviewed_evaluation_refuses_supersession_fork(self):
        notes = self.store / 'private-review.txt'
        notes.touch(mode=0o600)
        notes.write_text('Synthetic evidence for each explicit assessment.')
        self.call(self.row, offline=True, strict_chain=True)
        evaluation = dict(version=1, kind='evaluation', id=uid(), execution=self.row['id'],
                          at=self.row['at'], outcome='accepted', method='test')
        self.call(evaluation, offline=True, evaluation_evidence=notes)
        correction = dict(evaluation, id=uid(), supersedes=evaluation['id'], outcome='rejected')
        self.assertEqual(self.call(correction, offline=True, evaluation_evidence=notes)['pending'], 3)
        self.assertEqual(self.call(correction, offline=True, evaluation_evidence=notes)['pending'], 3)

        fork = dict(correction, id=uid(), outcome='unverified')
        with self.assertRaises(ValueError):
            self.call(fork, evaluation_evidence=notes)
        self.assertFalse(self.calls)
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            self.assertIsNone(conn.execute('SELECT 1 FROM events WHERE id=?', (fork['id'],)).fetchone())
            self.assertIsNone(conn.execute('SELECT 1 FROM evaluation_evidence WHERE evaluation=?',
                                           (fork['id'],)).fetchone())

        independent = dict(evaluation, id=uid(), method='review')
        self.assertEqual(self.call(independent, offline=True, evaluation_evidence=notes)['pending'], 4)
        next_correction = dict(correction, id=uid(), supersedes=correction['id'], outcome='unverified')
        self.assertEqual(self.call(next_correction, offline=True, evaluation_evidence=notes)['pending'], 5)

    def test_stage_replay_reads_only_accepted_history(self):
        root = self.store / 'checkout'
        root.mkdir()
        state.initialize(root, 'private-slug', 'implementation', 'behavior', 'local', ['A'])
        state.begin(root, 'private-slug', 'triage', 'private objective')
        binding = (root, 'private-slug', 'triage', 1)
        manifest = dict(task=self.row['task'], version=1, origin='live')
        with self.assertRaises(ValueError):
            self.call(manifest, stage=binding)
        state.finish(root, 'private-slug', 'triage', dict(iteration=1, decision='BLOCKED',
            reason='Private reason', authority_source='fixture', candidate='c', next_action='Retry'))
        with self.assertRaises(ValueError):
            self.call(manifest, stage=binding, strict_chain=True)
        for _ in range(2):
            self.call(manifest, stage=binding)
        self.assertEqual(len(self.objects), 1)
        data = next(iter(self.objects.values()))
        self.assertNotIn(b'private', data.lower())
        self.assertEqual(json.loads(data)['decision'], 'BLOCKED')
        with self.assertRaises(ValueError):
            self.call(manifest, stage=(*binding[:3], 0))

        stage_key, = self.objects
        self.call(self.row, strict_chain=True)
        self.call(dict(self.row, id=uid(), retry_of=self.row['id']), strict_chain=True)
        sent_before_replay = len(self.calls)
        self.call(manifest, stage=binding)
        self.assertEqual(self.objects[stage_key], data)
        self.assertEqual(len(self.objects), 3)
        self.assertEqual(len(self.calls), sent_before_replay)

    def test_iterations_up_to_ten_stay_valid_after_the_new_task_limit(self):
        # Issue 138, T3: records made under the earlier limit of 10 keep validating.
        stage = dict(version=1, kind='stage', id=uid(), task=uid(), stage='build', origin='synthetic',
                     at='2026-12-13T01:23:00Z', decision='BLOCKED')
        for kind, row in (('stage', stage), ('execution', self.row)):
            for iteration in (1, 5, 6, 8, 10):
                with self.subTest(kind=kind, iteration=iteration):
                    records.validate(dict(row, iteration=iteration))
            for iteration in (0, 11, 10.0, True):
                with self.subTest(kind=kind, iteration=iteration), self.assertRaises(ValueError):
                    records.validate(dict(row, iteration=iteration))

    def test_stage_row_of_a_legacy_task_above_five(self):
        # Issue 138, T3: a task that records limit 10 still yields rows for attempts 6 to 10.
        root = self.store / 'checkout'
        root.mkdir()
        state.initialize(root, 'legacy', 'implementation', 'behavior', 'local', ['A'])
        saved = state.load(root, 'legacy')
        for record in saved['stages'].values():
            record['iteration_limit'] = 10
        state.atomic_json(state.state_path(root, 'legacy'), saved)
        for i in range(1, 9):
            state.begin(root, 'legacy', 'triage', 'Synthetic attempt')
            state.finish(root, 'legacy', 'triage', dict(iteration=i, decision='BLOCKED',
                reason='Synthetic', authority_source='fixture', candidate='c', next_action='Retry'))
        manifest = dict(task=self.row['task'], version=1, origin='synthetic')
        row = records.stage_row(manifest, root, 'legacy', 'triage', 8)
        self.assertEqual((row['iteration'], row['decision']), (8, 'BLOCKED'))
        records.validate(row)

    def test_lost_local_ack_and_cli_recovery(self):
        self.call(self.row)
        with sqlite3.connect(self.store / 'outbox.sqlite3') as conn:
            conn.execute('UPDATE events SET sent=0')
        self.assertEqual(self.call()['pending'], 0)
        self.assertEqual(len(self.objects), 1)
        self.assertEqual(len(self.calls), 4)

    def test_private_files_and_duplicate_fields(self):
        self.event.write_text(json.dumps(self.row))
        self.event.chmod(0o644)
        with self.assertRaises(ValueError):
            records.process(self.store, self.event)
        self.event.chmod(0o600)
        self.event.write_text('{"kind":"secret",' + json.dumps(self.row)[1:])
        with self.assertRaises(ValueError):
            records.process(self.store, self.event)
        self.assertNotIn('outbox.sqlite3', [f.name for f in self.store.iterdir()])

    def test_refuse_worktree_and_symlinks(self):
        child = self.store / 'child'
        child.mkdir()
        alias = self.store / 'alias'
        alias.symlink_to(child)
        with self.assertRaises(ValueError):
            records.process(alias)
        (child / '.git').mkdir()
        with self.assertRaises(ValueError):
            records.process(child)
