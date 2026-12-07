"""The watchos-design package: its Axiom references are the pinned upstream files, every package file matches
its recorded digest, the pin agrees across the repository records, and every checklist rule cites an Apple source."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/watchos-design'
UPSTREAM = 'https://github.com/CharlesWiltgen/Axiom'
UPSTREAM_REVISION = 'ba78722ffff1394f71e52d54a00477b5638d0ef5'
# Upstream path and git blob ID of each vendored file at UPSTREAM_REVISION, recorded independently of
# provenance.json so that a file changed together with its recorded digest still fails. Update only when moving the pin.
UPSTREAM_BLOBS = {
    'references/axiom/LICENSE': ('LICENSE', '31376bf07679ec6aa977609a218a372b9691a11c'),
    'references/axiom/design-for-watchos.md': (
        '.claude-plugin/plugins/axiom/skills/axiom-watchos/skills/design-for-watchos.md',
        'eb89914dcb165e034a271186234dbc42762d1878'),
    'references/axiom/watchos-a11y.md': (
        '.claude-plugin/plugins/axiom/skills/axiom-accessibility/skills/watchos-a11y.md',
        '3ea61d532338f17b89f96f6bb90fc98e34104d15'),
}
LOCAL_FILES = {'LICENSE', 'SKILL.md', 'references/rules.md'}
RULE = re.compile(r'^- \*\*([A-Z]\d+)\*\* \S')
APPLE_LINK = re.compile(r'\]\(https://developer\.apple\.com/[^)\s]+\)')


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def package_files():
    return {str(path.relative_to(SKILL)): path for path in sorted(SKILL.rglob('*'))
            if path.is_file() and path != SKILL / 'provenance.json'}


def rule_problems(text):
    """Return what is wrong with a rule checklist: items that are not rules, rules without an Apple link, repeated IDs."""
    problems, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.startswith('- '):
            continue
        match = RULE.match(line)
        if not match:
            problems.append(f'line {number}: list item is not a rule with an ID')
            continue
        if match.group(1) in seen:
            problems.append(f'line {number}: rule ID {match.group(1)} repeats')
        seen.add(match.group(1))
        if not APPLE_LINK.search(line):
            problems.append(f'line {number}: rule {match.group(1)} has no developer.apple.com source')
    if not seen:
        problems.append('no rules found')
    return problems


class WatchosDesignSkillTests(unittest.TestCase):
    def test_recorded_identity_agrees_everywhere(self):
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        revision = provenance['revision']
        self.assertEqual(revision, UPSTREAM_REVISION)
        self.assertEqual(provenance['upstream'], UPSTREAM)
        self.assertEqual(provenance['license'], 'MIT')
        self.assertEqual(provenance['upstream_files'], {local: path for local, (path, _) in UPSTREAM_BLOBS.items()})
        self.assertEqual(provenance['skill_dependencies'], [])
        self.assertEqual(provenance['runtime_requirements'], [])
        explanations = json.loads((ROOT / 'docs/map/skill-explanations.json').read_text())['entries']
        entry = next(e for e in explanations if e['id'] == 'watchos-design')
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])
        self.assertEqual(entry['supporting_sources'],
                         {f'skills/watchos-design/{name}': provenance['files'][name]
                          for name in sorted(set(provenance['files']) - {'SKILL.md', 'LICENSE'})})
        upstream_path = UPSTREAM_BLOBS['references/axiom/design-for-watchos.md'][0]
        self.assertIn(f'CharlesWiltgen/Axiom/blob/{revision}/{upstream_path}',
                      (ROOT / 'docs/map/catalog.json').read_text())
        self.assertIn(revision, (ROOT / 'docs/decisions/watchos-design.md').read_text())
        self.assertIn(revision[:10], (ROOT / 'docs/upstream/README.md').read_text())

    def test_package_files_match_the_recorded_digests(self):
        recorded = json.loads((SKILL / 'provenance.json').read_text())['files']
        actual = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in package_files().items()}
        self.assertEqual(sorted(actual), sorted(LOCAL_FILES | set(UPSTREAM_BLOBS)), 'the package file set changed')
        self.assertEqual(sorted(actual), sorted(recorded), 'the package file set differs from the record')
        self.assertEqual(sorted(name for name in actual if actual[name] != recorded[name]), [],
                         'package files differ from their recorded digests')

    def test_vendored_references_are_the_upstream_blobs(self):
        files = package_files()
        actual = {name: git_blob_id(files[name].read_bytes()) for name in UPSTREAM_BLOBS}
        self.assertEqual(actual, {name: blob for name, (_, blob) in UPSTREAM_BLOBS.items()},
                         'vendored references must be the upstream blobs at the pinned revision')
        self.assertIn('Charles Wiltgen', (SKILL / 'references/axiom/LICENSE').read_text())

    def test_every_rule_cites_an_apple_source(self):
        self.assertEqual(rule_problems((SKILL / 'references/rules.md').read_text()), [])

    def test_rule_check_rejects_unsourced_and_malformed_rules(self):
        sourced = '- **A1** Hide it. ([Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))\n'
        self.assertEqual(rule_problems(sourced), [])
        self.assertTrue(rule_problems(sourced + '- **A2** Dim it.\n'))
        self.assertTrue(rule_problems(sourced + '- **A2** Dim it. ([blog](https://example.com/watch))\n'))
        self.assertTrue(rule_problems(sourced + '- Dim it without an ID.\n'))
        self.assertTrue(rule_problems(sourced + sourced))
        self.assertTrue(rule_problems('No rules here.\n'))

    def test_skill_entry_point_links_its_resources(self):
        text = (SKILL / 'SKILL.md').read_text()
        frontmatter = text.split('---')[1]
        self.assertIn('name: watchos-design\n', frontmatter)
        self.assertIn('description:', frontmatter)
        for target in ('references/rules.md', 'references/axiom/design-for-watchos.md',
                       'references/axiom/watchos-a11y.md', 'provenance.json', 'LICENSE'):
            self.assertIn(f']({target})', text, target)
            self.assertTrue((SKILL / target).is_file(), target)


if __name__ == '__main__':
    unittest.main()
