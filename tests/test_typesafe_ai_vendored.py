"""The vendored typesafe-ai package: a guard checks the package entries before any is read; the files are the
pinned upstream blobs and match the recorded digests; each record declares the pinned revision exactly once."""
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
NOTE_DECLARATION_SITE = re.compile(r'^\s*Selected typesafe-ai/skills revision\b.*$', re.I | re.M)
NOTE_DECLARATION = re.compile(r'Selected typesafe-ai/skills revision: `([0-9a-f]{40})`(?:\s.*)?')
IMPORT_DECLARATION_SITE = re.compile(r'`skills/typesafe-ai` at `([^`]*)`')


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def typesafe_entries(path):
    return [e for e in json.loads((ROOT / path).read_text())['entries'] if e.get('id') == 'typesafe-ai']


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
        self.provenance = json.loads(self.files['provenance.json'])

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
        entry = self.only(typesafe_entries('docs/map/skill-explanations.json'),
                          'typesafe-ai entry in docs/map/skill-explanations.json')
        self.assertEqual(entry['source_basis'], 'adopted-upstream')
        self.assertEqual(entry['adopted_upstream'], UPSTREAM)
        self.assertEqual(entry['adopted_revision'], UPSTREAM_REVISION)
        self.assertEqual(entry['adopted_path'], UPSTREAM_PATH)
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])

    def test_catalog_links_the_pinned_upstream_skill(self):
        entry = self.only(typesafe_entries('docs/map/catalog.json'), 'typesafe-ai entry in docs/map/catalog.json')
        self.assertEqual(entry['source'], f'{UPSTREAM_PATH}/SKILL.md')
        upstream_urls = [s['url'] for s in entry.get('explanation', {}).get('sources', [])
                         if str(s.get('url', '')).startswith(UPSTREAM_BLOB_PREFIX)]
        self.assertEqual(upstream_urls, [UPSTREAM_SKILL_URL],
                         'the typesafe-ai catalog entry must link the upstream SKILL.md once, at the pin')

    def test_decision_note_declares_the_pinned_revision(self):
        note = (ROOT / 'docs/decisions/typesafe-ai-skill.md').read_text()
        site = self.only(NOTE_DECLARATION_SITE.findall(note),
                         '"Selected typesafe-ai/skills revision" line in docs/decisions/typesafe-ai-skill.md')
        declared = NOTE_DECLARATION.fullmatch(site.strip())
        self.assertIsNotNone(declared, f'malformed revision declaration in the decision note: {site.strip()!r}')
        self.assertEqual(declared.group(1), UPSTREAM_REVISION, 'the decision note declares another revision')

    def test_upstream_records_declare_the_pinned_revision(self):
        paragraphs = [p for p in (ROOT / 'docs/upstream/README.md').read_text().split('\n\n')
                      if '(../decisions/typesafe-ai-skill.md)' in p]
        paragraph = self.only(paragraphs, 'TypeSafe import entry in docs/upstream/README.md')
        token = self.only(IMPORT_DECLARATION_SITE.findall(paragraph),
                          'imported revision in the TypeSafe import entry')
        self.assertEqual(token, UPSTREAM_REVISION[:10], 'the TypeSafe import entry names another revision')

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


if __name__ == '__main__':
    unittest.main()
