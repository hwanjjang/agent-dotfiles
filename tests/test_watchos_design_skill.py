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
LIST_ITEM_OR_ID = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s|\*\*[A-Z]\d+\*\*')
REVISION_LIKE = re.compile(r'\b[0-9a-f]{7,40}\b')


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def package_files():
    return {str(path.relative_to(SKILL)): path for path in sorted(SKILL.rglob('*'))
            if path.is_file() and path != SKILL / 'provenance.json'}


def rule_problems(text):
    """Return what is wrong with a rule checklist: rules without an Apple link, repeated IDs, and lines that could
    hold a rule the check would not see. Once the first section heading appears, every line must be a heading, a
    blank or a one-line rule item; before it, a list item or a bold ID must be a rule item too."""
    problems, seen, in_sections = [], set(), False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith('## '):
            in_sections = True
            continue
        if not line.strip():
            continue
        match = RULE.match(line)
        if not match:
            if in_sections or LIST_ITEM_OR_ID.search(line):
                problems.append(f'line {number}: not a one-line rule item with an ID')
            continue
        if match.group(1) in seen:
            problems.append(f'line {number}: rule ID {match.group(1)} repeats')
        seen.add(match.group(1))
        if not APPLE_LINK.search(line):
            problems.append(f'line {number}: rule {match.group(1)} has no developer.apple.com source')
    if not seen:
        problems.append('no rules found')
    return problems


def pin_problems(text, revision, about=None):
    """Return the revision-like tokens in text that are not a prefix of the pinned revision. With `about`, read
    only the lines that mention it, so a record that also names other projects' revisions can be checked."""
    lines = [line for line in text.splitlines() if about is None or about.lower() in line.lower()]
    return sorted({token for line in lines for token in REVISION_LIKE.findall(line) if not revision.startswith(token)})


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
        catalog = json.loads((ROOT / 'docs/map/catalog.json').read_text())['entries']
        catalog_entry = json.dumps(next(e for e in catalog if e['id'] == 'watchos-design'), indent=1)
        self.assertIn(f'CharlesWiltgen/Axiom/blob/{revision}/{upstream_path}', catalog_entry)
        decision = (ROOT / 'docs/decisions/watchos-design.md').read_text()
        upstream_record = (ROOT / 'docs/upstream/README.md').read_text()
        self.assertIn(revision, decision)
        self.assertIn(revision[:10], upstream_record)
        # Every revision a record shows for this package must be the pin, not only one of them.
        self.assertEqual(pin_problems(catalog_entry, revision), [], 'catalog entry')
        self.assertEqual(pin_problems(json.dumps(entry, indent=1), revision), [], 'explanation entry')
        self.assertEqual(pin_problems((SKILL / 'provenance.json').read_text(), revision), [], 'provenance')
        self.assertEqual(pin_problems(decision, revision, about='Axiom'), [], 'decision note')
        self.assertEqual(pin_problems(upstream_record, revision, about='Axiom'), [], 'upstream record')

    def test_pin_check_rejects_a_second_revision(self):
        revision = UPSTREAM_REVISION
        self.assertEqual(pin_problems(f'pinned to {revision[:7]} at blob/{revision}/file', revision), [])
        self.assertEqual(pin_problems(f'pinned to deadbee at blob/{revision}/file', revision), ['deadbee'])
        self.assertEqual(pin_problems(f'Axiom at 1234abc\nOther project at 7654fed', revision, about='Axiom'), ['1234abc'])
        digest = hashlib.sha256(b'').hexdigest()
        self.assertEqual(pin_problems(f'sha256 {digest}', revision), [], 'a file digest is not a revision')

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
        self.assertEqual(rule_problems('# Title\n\nIntroduction.\n\n## Section\n\n' + sourced), [])
        for hidden in ('* **A2** Dim it.\n', '+ **A2** Dim it.\n', '1. **A2** Dim it.\n', '  - **A2** Dim it.\n',
                       '**A2** Dim it.\n'):
            self.assertTrue(rule_problems(sourced + hidden), hidden)
            self.assertTrue(rule_problems('## Section\n' + sourced + hidden), hidden)
        self.assertTrue(rule_problems('## Section\n' + sourced + 'A2 Dim it, as plain text.\n'))
        wrapped = sourced.replace(' ([', '\n  ([')
        self.assertTrue(rule_problems('## Section\n' + wrapped), 'a rule must keep its source on its own line')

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
