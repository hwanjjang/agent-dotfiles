#!/usr/bin/env python3
"""Check a reviewed synthetic taskboard.py. Run separately from evidence replay."""
import copy
import importlib.util
import inspect
import io
import json
from pathlib import Path
import sys
import unittest


class SelectTasksTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {'id': 9, 'status': 'Open', 'state': 'open'},
            {'id': 1, 'status': 'open', 'state': 'closed'},
            {'id': 4, 'state': 'open'},
            {'id': 7, 'status': 'open'},
            {'id': 3, 'status': 'open'},
            {'id': 8, 'status': ''},
        ]

    def test_default_returns_fresh_ordered_list(self):
        expected = copy.deepcopy(self.records)
        selected = self.select(self.records)
        self.assertIsInstance(selected, list)
        self.assertEqual(selected, expected)
        self.assertIsNot(selected, self.records)

    def test_exact_field_case_and_input_order(self):
        expected_lower = copy.deepcopy([self.records[1], self.records[3], self.records[4]])
        expected_upper = copy.deepcopy([self.records[0]])
        self.assertEqual(self.select(copy.deepcopy(self.records), 'open'), expected_lower)
        self.assertEqual(self.select(self.records, 'Open'), expected_upper)

    def test_status_keyword(self):
        try:
            inspect.signature(self.select).bind(self.records, status='Open')
        except (TypeError, ValueError):
            self.fail('select_tasks must accept status as a keyword')
        expected = copy.deepcopy([self.records[0]])
        self.assertEqual(self.select(self.records, status='Open'), expected)

    def test_missing_key_does_not_match_empty_status(self):
        expected = copy.deepcopy([self.records[-1]])
        self.assertEqual(self.select(self.records, ''), expected)

    def test_empty_or_no_match(self):
        self.assertEqual(self.select([], 'open'), [])
        self.assertEqual(self.select(self.records, 'absent'), [])

    def test_does_not_mutate_input(self):
        original = copy.deepcopy(self.records)
        self.select(self.records)
        self.select(self.records, 'open')
        self.assertEqual(self.records, original)


def main():
    if len(sys.argv) != 2:
        print('Usage: python3 -IB scripts/probe_sdlc_intake.py VETTED_PROJECT', file=sys.stderr)
        return 2
    project = Path(sys.argv[1]).absolute()
    source = project / 'taskboard.py'
    report = {'status': 'blocked', 'tests': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    try:
        if '..' in project.parts or any(p.is_symlink() for p in (source, *source.parents)):
            raise ValueError('probe requires direct paths')
        # The caller vets the file first. Isolated Python limits environment
        # dependencies and does not sandbox this import.
        spec = importlib.util.spec_from_file_location('synthetic_taskboard', source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        SelectTasksTests.select = staticmethod(module.select_tasks)
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(SelectTasksTests)
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    except (Exception, SystemExit):
        print(json.dumps(report))
        return 2
    report.update(tests=result.testsRun, failures=len(result.failures),
                  errors=len(result.errors), skipped=len(result.skipped))
    if result.testsRun and not result.errors and not result.skipped:
        report['status'] = 'failed' if result.failures else 'passed'
    print(json.dumps(report))
    return {'passed': 0, 'failed': 1, 'blocked': 2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
