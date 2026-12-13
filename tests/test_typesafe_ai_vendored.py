"""The vendored typesafe-ai package: its files are the pinned upstream blobs, match the recorded digests, and
its pinned revision agrees across the repository records."""
import hashlib
import json
from pathlib import Path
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


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def vendored_files():
    return [path for path in sorted(SKILL.rglob('*')) if path.is_file() and path != SKILL / 'provenance.json']


class VendoredTypesafeAiTests(unittest.TestCase):
    def test_recorded_identity_agrees_everywhere(self):
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        revision = provenance['revision']
        self.assertEqual(revision, UPSTREAM_REVISION)
        self.assertEqual(provenance['upstream'], UPSTREAM)
        self.assertEqual(provenance['path'], UPSTREAM_PATH)
        self.assertEqual(provenance['tree'], UPSTREAM_TREE)
        self.assertEqual(provenance['license'], 'MIT')
        self.assertEqual(provenance['license_path'], f'{UPSTREAM_PATH}/LICENSE')
        self.assertEqual(provenance['adaptations'], [])
        self.assertEqual(provenance['skill_dependencies'], [])
        explanations = json.loads((ROOT / 'docs/map/skill-explanations.json').read_text())['entries']
        entry = next((e for e in explanations if e['id'] == 'typesafe-ai'), None)
        self.assertIsNotNone(entry, 'docs/map/skill-explanations.json has no typesafe-ai entry')
        self.assertEqual(entry['source_basis'], 'adopted-upstream')
        self.assertEqual(entry['adopted_upstream'], UPSTREAM)
        self.assertEqual(entry['adopted_revision'], revision)
        self.assertEqual(entry['adopted_path'], UPSTREAM_PATH)
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])
        self.assertIn(f'typesafe-ai/skills/blob/{revision}/{UPSTREAM_PATH}/SKILL.md',
                      (ROOT / 'docs/map/catalog.json').read_text())
        self.assertIn(revision, (ROOT / 'docs/decisions/typesafe-ai-skill.md').read_text())
        self.assertIn(revision[:10], (ROOT / 'docs/upstream/README.md').read_text())

    def test_vendored_files_match_the_recorded_digests(self):
        recorded = json.loads((SKILL / 'provenance.json').read_text())['files']
        actual = {str(path.relative_to(SKILL)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in vendored_files()}
        self.assertEqual(sorted(actual), sorted(recorded), 'the vendored file set differs from the record')
        changed = sorted(name for name in actual if actual[name] != recorded[name])
        self.assertEqual(changed, [], 'vendored files must stay byte-identical to the pinned upstream')

    def test_vendored_files_are_the_upstream_blobs(self):
        actual = {str(path.relative_to(SKILL)): git_blob_id(path.read_bytes()) for path in vendored_files()}
        self.assertEqual(actual, UPSTREAM_BLOBS, 'vendored files must be the upstream blobs at the pinned revision')

    def test_mit_license_is_declared_and_present(self):
        frontmatter = (SKILL / 'SKILL.md').read_text().split('---')[1]
        self.assertIn('license: MIT', frontmatter.splitlines())
        license_text = (SKILL / 'LICENSE').read_text()
        self.assertIn('MIT License', license_text)
        self.assertIn('Permission is hereby granted, free of charge', license_text)


if __name__ == '__main__':
    unittest.main()
