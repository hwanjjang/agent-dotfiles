"""The vendored frontend-design package: its files match the recorded upstream digests and its pinned
revision agrees across the repository records."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/frontend-design'
UPSTREAM_PATH = 'skills/frontend-design'


class VendoredFrontendDesignTests(unittest.TestCase):
    def test_recorded_identity_agrees_everywhere(self):
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        revision = provenance['revision']
        self.assertRegex(revision, r'^[0-9a-f]{40}$')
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

    def test_cited_license_file_is_present(self):
        frontmatter = (SKILL / 'SKILL.md').read_text().split('---')[1]
        self.assertIn('license: Complete terms in LICENSE.txt', frontmatter)
        self.assertIn('Apache License', (SKILL / 'LICENSE.txt').read_text())


if __name__ == '__main__':
    unittest.main()
