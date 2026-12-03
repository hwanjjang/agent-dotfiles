"""The vendored frontend-design package: its files match the recorded upstream digests and its pinned
revision agrees across the repository records."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/frontend-design'
UPSTREAM_PATH = 'skills/frontend-design'
UPSTREAM_REVISION = '41bbe19d1a1a7eaab5e7bb9050a417e5c6cffc8f'
# Git blob IDs of the upstream files at UPSTREAM_REVISION, recorded independently of provenance.json so that
# a file changed together with its recorded digest still fails. Update both only when moving the pin.
UPSTREAM_BLOBS = {
    'LICENSE.txt': 'f433b1a53f5b830a205fd2df78e2b34974656c7b',
    'SKILL.md': 'a5333457c414d20d625f307df945842c0952ecc3',
}


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


class VendoredFrontendDesignTests(unittest.TestCase):
    def test_recorded_identity_agrees_everywhere(self):
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        revision = provenance['revision']
        self.assertEqual(revision, UPSTREAM_REVISION)
        self.assertEqual(provenance['upstream'], 'https://github.com/anthropics/skills')
        self.assertEqual(provenance['path'], UPSTREAM_PATH)
        self.assertEqual(provenance['license'], 'Apache-2.0')
        self.assertEqual(provenance['adaptations'], [])
        self.assertEqual(provenance['skill_dependencies'], [])
        explanations = json.loads((ROOT / 'docs/map/skill-explanations.json').read_text())['entries']
        entry = next(e for e in explanations if e['id'] == 'frontend-design')
        self.assertEqual(entry['adopted_revision'], revision)
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])
        self.assertIn(f'anthropics/skills/blob/{revision}/{UPSTREAM_PATH}/SKILL.md',
                      (ROOT / 'docs/map/catalog.json').read_text())
        self.assertIn(revision, (ROOT / 'docs/decisions/frontend-design.md').read_text())
        self.assertIn(revision[:10], (ROOT / 'docs/upstream/README.md').read_text())

    def test_vendored_files_match_the_recorded_digests(self):
        recorded = json.loads((SKILL / 'provenance.json').read_text())['files']
        actual = {str(path.relative_to(SKILL)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(SKILL.rglob('*')) if path.is_file() and path != SKILL / 'provenance.json'}
        self.assertEqual(sorted(actual), sorted(recorded), 'the vendored file set differs from the record')
        changed = sorted(name for name in actual if actual[name] != recorded[name])
        self.assertEqual(changed, [], 'vendored files must stay byte-identical to the pinned upstream')

    def test_vendored_files_are_the_upstream_blobs(self):
        actual = {str(path.relative_to(SKILL)): git_blob_id(path.read_bytes())
                  for path in sorted(SKILL.rglob('*')) if path.is_file() and path != SKILL / 'provenance.json'}
        self.assertEqual(actual, UPSTREAM_BLOBS, 'vendored files must be the upstream blobs at the pinned revision')

    def test_cited_license_file_is_present(self):
        frontmatter = (SKILL / 'SKILL.md').read_text().split('---')[1]
        self.assertIn('license: Complete terms in LICENSE.txt', frontmatter)
        self.assertIn('Apache License', (SKILL / 'LICENSE.txt').read_text())


if __name__ == '__main__':
    unittest.main()
