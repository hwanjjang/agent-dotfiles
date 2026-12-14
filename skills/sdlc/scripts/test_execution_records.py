"""Exercise local state binding, offline recovery and conditional delivery."""
import base64
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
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
