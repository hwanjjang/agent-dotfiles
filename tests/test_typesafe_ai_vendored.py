"""The vendored typesafe-ai package: a guard checks the package entries before any is read; the files are the
pinned upstream blobs and match the recorded digests; each record declares the pinned revision exactly once.

A declaration is a JSON member, decoded with repeated member names rejected in every object, or an occurrence of a
reserved marker in one of the two Markdown records. Markers are counted per occurrence, independently of what
follows them, also when inline emphasis or code delimiters surround the marker or its words; the value is read at the
sole occurrence, from the plain declaration only."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/typesafe-ai'
UPSTREAM = 'https://github.com/typesafe-ai/skills'
UPSTREAM_PATH = 'skills/typesafe-ai'
UPSTREAM_REVISION = '302eea662c54bca6730873fe245bec1d69ebc23d'
UPSTREAM_TREE = '1d7aa7574f194619b5189d96c6f79bdd4cc452f2'
# Git blob IDs of the upstream files at UPSTREAM_REVISION, recorded independently of provenance.json so that
# a file changed together with its recorded digest still fails. Update both only when moving the pin.
UPSTREAM_BLOBS = {
    'LICENSE': '8c73b41b89d9a76ddf0fdb0edfaafdda800d36e8',
    'SKILL.md': '5e4fd5507990f3b67fe65b3e0e345cbea1192357',
}
PACKAGE_ENTRIES = sorted([*UPSTREAM_BLOBS, 'provenance.json'])
UPSTREAM_BLOB_PREFIX = f'{UPSTREAM}/blob/'
UPSTREAM_SKILL_URL = f'{UPSTREAM_BLOB_PREFIX}{UPSTREAM_REVISION}/{UPSTREAM_PATH}/SKILL.md'
NOTE = 'docs/decisions/typesafe-ai-skill.md'
UPSTREAM_RECORDS = 'docs/upstream/README.md'
DECISION_LINK = '(../decisions/typesafe-ai-skill.md)'
# Inline emphasis and code delimiters that may wrap a marker or any of its words. A marker allows them only at its
# ends and next to the whitespace between its words, so they never join two words into a marker. No other Markdown
# syntax is modelled.
INLINE = r'[`*_]*'
GAP = rf'{INLINE}[ \t]+{INLINE}'
# The decision note's reserved label. Each occurrence that is followed by a colon, or that starts a line (after
# indentation, list, quote, emphasis or code markers), with or without a colon, is one declaration site.
NOTE_LABEL = re.compile(rf'(?<![A-Za-z0-9])Selected{GAP}typesafe-ai/skills{GAP}revision(?![A-Za-z0-9])', re.I)
NOTE_LABEL_COLON = re.compile(rf'[ \t]*{INLINE}[ \t]*:')
NOTE_LINE_START = re.compile(rf'[ \t]*(?:(?:[-+*>]|\d+[.)])[ \t]*)*{INLINE}')
NOTE_DECLARATION = re.compile(r'Selected typesafe-ai/skills revision: `([0-9a-f]{40})`(?:[ \t].*)?')
# The upstream records' reserved marker: the standalone package path followed by the separate word "at", either
# with or without delimiters. "at" ends where no letter or digit follows, also after underscores: "at_" closes
# emphasis, while "at_least" stays one word.
IMPORT_MARKER = re.compile(rf'(?<![A-Za-z0-9./-]){INLINE}skills/typesafe-ai(?![A-Za-z0-9./-]){GAP}at(?!_*[^\W_])', re.I)
IMPORT_DECLARATION = re.compile(r'`skills/typesafe-ai` at `([0-9a-f]{10})`')


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


class RepeatedMember(ValueError):
    pass


def reject_repeated_members(pairs):
    members = {}
    for key, value in pairs:
        if key in members:
            raise RepeatedMember(key)
        members[key] = value
    return members


def line_number(text, offset):
    return text.count('\n', 0, offset) + 1


def note_sites(note):
    """The reserved label's occurrences that a colon follows or that start a line."""
    sites = []
    for label in NOTE_LABEL.finditer(note):
        line_start = note.rfind('\n', 0, label.start()) + 1
        if NOTE_LABEL_COLON.match(note, label.end()) or NOTE_LINE_START.fullmatch(note, line_start, label.start()):
            sites.append(label)
    return sites


def paragraph_spans(text):
    spans, start = [], 0
    for paragraph in text.split('\n\n'):
        spans.append((start, start + len(paragraph)))
        start += len(paragraph) + 2
    return spans


class VendoredTypesafeAiTests(unittest.TestCase):
    def setUp(self):
        """Inspect the package without following links, then read each of its files once.

        The guard assumes a stable checkout: it does not detect an entry replaced after the inspection."""
        try:
            mode = SKILL.lstat().st_mode
        except OSError as exc:
            self.fail(f'{UPSTREAM_PATH}: cannot inspect the package path ({exc.strerror})')
        if not stat.S_ISDIR(mode):
            self.fail(f'{UPSTREAM_PATH} must be a directory, not a link or another file type')
        try:
            with os.scandir(SKILL) as scan:
                entries = {entry.name: entry.stat(follow_symlinks=False).st_mode for entry in scan}
        except OSError as exc:
            self.fail(f'{UPSTREAM_PATH}: cannot list the package ({exc.strerror})')
        problems = []
        for name in sorted(set(entries) | set(PACKAGE_ENTRIES)):
            if name not in entries:
                problems.append(f'{UPSTREAM_PATH}/{name} is missing')
            elif name not in PACKAGE_ENTRIES:
                problems.append(f'{UPSTREAM_PATH}/{name} is not part of the package')
            elif not stat.S_ISREG(entries[name]):
                problems.append(f'{UPSTREAM_PATH}/{name} must be a regular file, not a link or another file type')
        if problems:
            self.fail('; '.join(problems))
        self.files = {}
        for name in PACKAGE_ENTRIES:
            try:
                self.files[name] = (SKILL / name).read_bytes()
            except OSError as exc:
                self.fail(f'{UPSTREAM_PATH}/{name}: cannot read ({exc.strerror})')
        self.provenance = self.decode(self.files['provenance.json'], f'{UPSTREAM_PATH}/provenance.json')

    def decode(self, data, record):
        """Decode JSON, rejecting a repeated member name in any object at any depth."""
        try:
            return json.loads(data, object_pairs_hook=reject_repeated_members)
        except RepeatedMember as exc:
            repeated = exc.args[0]
        self.fail(f'{record}: repeated member name {repeated!r} in one object')

    def typesafe_entries(self, path):
        return [e for e in self.decode((ROOT / path).read_bytes(), path)['entries'] if e.get('id') == 'typesafe-ai']

    def only(self, items, what):
        self.assertEqual(len(items), 1, f'expected exactly one {what}, found {len(items)}')
        return items[0]

    def test_recorded_identity_agrees(self):
        provenance = self.provenance
        self.assertEqual(provenance['revision'], UPSTREAM_REVISION)
        self.assertEqual(provenance['upstream'], UPSTREAM)
        self.assertEqual(provenance['path'], UPSTREAM_PATH)
        self.assertEqual(provenance['tree'], UPSTREAM_TREE)
        self.assertEqual(provenance['license'], 'MIT')
        self.assertEqual(provenance['license_path'], f'{UPSTREAM_PATH}/LICENSE')
        self.assertEqual(provenance['adaptations'], [])
        self.assertEqual(provenance['skill_dependencies'], [])
        entry = self.only(self.typesafe_entries('docs/map/skill-explanations.json'),
                          'typesafe-ai entry in docs/map/skill-explanations.json')
        self.assertEqual(entry['source_basis'], 'adopted-upstream')
        self.assertEqual(entry['adopted_upstream'], UPSTREAM)
        self.assertEqual(entry['adopted_revision'], UPSTREAM_REVISION)
        self.assertEqual(entry['adopted_path'], UPSTREAM_PATH)
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])

    def test_catalog_links_the_pinned_upstream_skill(self):
        entry = self.only(self.typesafe_entries('docs/map/catalog.json'), 'typesafe-ai entry in docs/map/catalog.json')
        self.assertEqual(entry['source'], f'{UPSTREAM_PATH}/SKILL.md')
        upstream_urls = [s['url'] for s in entry.get('explanation', {}).get('sources', [])
                         if str(s.get('url', '')).startswith(UPSTREAM_BLOB_PREFIX)]
        self.assertEqual(upstream_urls, [UPSTREAM_SKILL_URL],
                         'the typesafe-ai catalog entry must link the upstream SKILL.md once, at the pin')

    def test_decision_note_declares_the_pinned_revision(self):
        note = (ROOT / NOTE).read_text()
        sites = note_sites(note)
        lines = [line_number(note, site.start()) for site in sites]
        self.assertEqual(len(sites), 1, f'{NOTE}: expected exactly one revision declaration site (the reserved label '
                         f'followed by a colon or starting a line), found {len(sites)} at lines {lines}')
        site = sites[0]
        line_start = note.rfind('\n', 0, site.start()) + 1
        line_end = note.find('\n', site.start())
        line = note[site.start():len(note) if line_end < 0 else line_end]
        declared = NOTE_DECLARATION.fullmatch(line)
        self.assertTrue(declared and not note[line_start:site.start()].strip(),
                        f'{NOTE}:{lines[0]}: malformed revision declaration: {note[line_start:site.end() + 50]!r}')
        self.assertEqual(declared.group(1), UPSTREAM_REVISION, f'{NOTE}:{lines[0]}: the note declares another revision')

    def test_upstream_records_declare_the_pinned_revision(self):
        text = (ROOT / UPSTREAM_RECORDS).read_text()
        linked = [span for span in paragraph_spans(text) if DECISION_LINK in text[span[0]:span[1]]]
        start, end = self.only(linked, f'TypeSafe import entry in {UPSTREAM_RECORDS}')
        sites = list(IMPORT_MARKER.finditer(text))
        lines = [line_number(text, site.start()) for site in sites]
        self.assertEqual(len(sites), 1, f'{UPSTREAM_RECORDS}: expected exactly one imported revision site (the reserved '
                         f'package path followed by the word at), found {len(sites)} at lines {lines}')
        site = sites[0]
        self.assertTrue(start <= site.start() < end,
                        f'{UPSTREAM_RECORDS}:{lines[0]}: the imported revision is outside the TypeSafe import entry')
        declared = IMPORT_DECLARATION.match(text, site.start())
        self.assertIsNotNone(declared, f'{UPSTREAM_RECORDS}:{lines[0]}: malformed imported revision: '
                             f'{text[site.start():site.end() + 20]!r}')
        self.assertEqual(declared.group(1), UPSTREAM_REVISION[:10],
                         f'{UPSTREAM_RECORDS}:{lines[0]}: the TypeSafe import entry names another revision')

    def test_vendored_files_match_the_recorded_digests(self):
        recorded = self.provenance['files']
        actual = {name: hashlib.sha256(self.files[name]).hexdigest() for name in UPSTREAM_BLOBS}
        self.assertEqual(sorted(recorded), sorted(actual), 'the recorded file set differs from the package')
        changed = sorted(name for name in actual if actual[name] != recorded[name])
        self.assertEqual(changed, [], 'vendored files must stay byte-identical to the pinned upstream')

    def test_vendored_files_are_the_upstream_blobs(self):
        actual = {name: git_blob_id(self.files[name]) for name in UPSTREAM_BLOBS}
        self.assertEqual(actual, UPSTREAM_BLOBS, 'vendored files must be the upstream blobs at the pinned revision')

    def test_mit_license_is_declared_and_present(self):
        frontmatter = self.files['SKILL.md'].decode().split('---')[1]
        self.assertIn('license: MIT', frontmatter.splitlines())
        license_text = self.files['LICENSE'].decode()
        self.assertIn('MIT License', license_text)
        self.assertIn('Permission is hereby granted, free of charge', license_text)


class MarkerOccurrenceTests(unittest.TestCase):
    """Synthetic lines for the marker grammar, independent of the checkout."""

    def test_delimiters_around_marker_words_still_count(self):
        for text in ['Selected `typesafe-ai/skills` revision: `0123456789`',
                     'See Selected _typesafe-ai/skills_ **revision**: x',
                     'See `Selected typesafe-ai/skills revision`: x',
                     '> - `Selected typesafe-ai/skills revision`',
                     '*Selected* typesafe-ai/skills revision']:
            with self.subTest(text=text):
                self.assertEqual(len(note_sites(text)), 1)
        for text in ['_`skills/typesafe-ai` at_ `0123456789`',
                     '`skills/typesafe-ai` **at** `0123456789`',
                     '`skills/typesafe-ai` `at` `0123456789`',
                     '__skills/typesafe-ai at__']:
            with self.subTest(text=text):
                self.assertEqual(len(IMPORT_MARKER.findall(text)), 1)

    def test_references_and_joined_words_do_not_count(self):
        for text in ['See the Selected `typesafe-ai/skills` revision above.',
                     'See Selected_typesafe-ai/skills_revision: x',
                     'The Selected typesafe-ai/skills revision_count: 3']:
            with self.subTest(text=text):
                self.assertEqual(note_sites(text), [])
        for text in ['See `skills/typesafe-ai` for details and `skills/typesafe-ai/SKILL.md` at the pin.',
                     'Use `skills/typesafe-ai` at_least once.',
                     'See skills/typesafe-ai_at or `skills/typesafe-ai`_at_ here.']:
            with self.subTest(text=text):
                self.assertEqual(IMPORT_MARKER.findall(text), [])


if __name__ == '__main__':
    unittest.main()
