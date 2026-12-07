"""The watchos-design package: its Axiom references are the pinned upstream files, every package file other than
provenance.json matches the digest recorded there, the pin agrees across the repository records, and every checklist
rule cites an Apple source."""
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
# The checklist is written in a restricted plain form, so that no Markdown or HTML construct (a code fence, a code
# span, raw HTML, a comment, an escape, a nested or renumbered list) can hide a rule or its links from a reader.
# A rule is one line: "- **ID** text (sources)". The text is plain words; the sources are links to
# developer.apple.com separated by "; ". Extend WORDS deliberately if a rule needs another character.
WORDS = r"[A-Za-z0-9 ',.:;-]"
APPLE_LINK = rf"\[[A-Za-z0-9]{WORDS}*\]\(https://developer\.apple\.com/[A-Za-z0-9./-]+\)"
RULE = re.compile(rf"^- \*\*([A-Z]\d+)\*\* [A-Za-z0-9]{WORDS}* \({APPLE_LINK}(?:; {APPLE_LINK})*\)$")
TITLE = '# watchOS design rules'
# Section headings are fixed here so that a heading cannot carry a rule past the check. Update with rules.md.
SECTIONS = {'Focus', 'Navigation', 'Layout and controls', 'Type and color', 'Always On', 'Feedback', 'Notifications'}
# An introduction line starts with a letter and holds plain words only.
PROSE = re.compile(rf"^[A-Za-z]{WORDS}*$")
REVISION_LIKE = re.compile(r'\b[0-9a-f]{6,40}\b', re.IGNORECASE)
PINNED_TO = re.compile(r'pinned to\s+`?([^\s`)\],;]+)', re.IGNORECASE)


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def package_files():
    return {str(path.relative_to(SKILL)): path for path in sorted(SKILL.rglob('*'))
            if path.is_file() and path != SKILL / 'provenance.json'}


def rule_problems(text):
    """Return what is wrong with a rule checklist. A rule item must be one line in the RULE form, so that every
    rule shows at least one Apple link. After the first section heading every line must be a known section
    heading, a blank or a rule item; before it, only the title line, blanks, rule items and lines of plain words
    (PROSE) are allowed, so that nothing opened in the introduction can swallow the rules below it. A sentence of
    plain words in the introduction is not recognized as a rule."""
    problems, seen, in_sections = [], set(), False
    for number, line in enumerate(text.split('\n'), 1):
        if line.startswith('## ') and line[3:] in SECTIONS:
            in_sections = True
            continue
        if not line.strip(' ') or (number == 1 and line == TITLE):
            continue
        match = RULE.match(line)
        if not match:
            if in_sections:
                problems.append(f'line {number}: not a one-line rule item with an ID and visible Apple sources')
            elif not PROSE.match(line):
                problems.append(f'line {number}: not plain words; markup here could hide a rule or its sources')
            continue
        if match.group(1) in seen:
            problems.append(f'line {number}: rule ID {match.group(1)} repeats')
        seen.add(match.group(1))
    if not seen:
        problems.append('no rules found')
    return problems


def pin_problems(text, revision, about=None):
    """Return the revisions a record shows that are not the pin: any hex token of six or more characters, in either
    case, that is not a lowercase prefix of the pinned revision, and whatever follows "pinned to" if it is not a
    prefix of at least seven characters. With `about`, the token scan reads only the lines that mention it, so a
    record that also names other projects' revisions can be checked."""
    lines = [line for line in text.splitlines() if about is None or about.lower() in line.lower()]
    wrong = {token for line in lines for token in REVISION_LIKE.findall(line) if not revision.startswith(token)}
    wrong |= {shown for shown in PINNED_TO.findall(text) if len(shown) < 7 or not revision.startswith(shown)}
    return sorted(wrong)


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
        decision = (ROOT / 'docs/decisions/watchos-design.md').read_text()
        upstream_record = (ROOT / 'docs/upstream/README.md').read_text()
        # Each place a record displays the pin must show it in the expected words.
        short = revision[:7]
        catalog_object = next(e for e in catalog if e['id'] == 'watchos-design')
        self.assertEqual([s for s in catalog_object['explanation']['sources'] if 'github.com' in s.get('url', '') or 'pinned' in s['label'].lower()],
                         [{'label': f'Vendored SwiftUI design reference (pinned to {short})',
                           'url': f'{UPSTREAM}/blob/{revision}/{upstream_path}'}])
        self.assertIn(f'vendored unchanged from {short} as', ' '.join(catalog_object['explanation']['adaptation_notes']))
        self.assertIn(f"axiom-watchos ({short}, plugin", provenance['selection'])
        self.assertIn(f'`{revision}`', decision)
        self.assertIn(f'`axiom-watchos` (`{short}`, MIT)', decision)
        self.assertIn(f'CharlesWiltgen/Axiom at `{revision[:10]}`', upstream_record)
        # No record may show any other revision for this package beside the pin.
        self.assertEqual(pin_problems(catalog_entry, revision), [], 'catalog entry')
        self.assertEqual(pin_problems(json.dumps(entry, indent=1), revision), [], 'explanation entry')
        self.assertEqual(pin_problems((SKILL / 'provenance.json').read_text(), revision), [], 'provenance')
        self.assertEqual(pin_problems(decision, revision, about='Axiom'), [], 'decision note')
        self.assertEqual(pin_problems(upstream_record, revision, about='Axiom'), [], 'upstream record')

    def test_pin_check_rejects_a_second_revision(self):
        revision = UPSTREAM_REVISION
        self.assertEqual(pin_problems(f'pinned to {revision[:7]} at blob/{revision}/file', revision), [])
        self.assertEqual(pin_problems(f'pinned to deadbee at blob/{revision}/file', revision), ['deadbee'])
        for shown in ('DEADBEE', 'deadbe', revision[:7].upper(), revision[:6], 'main', 'v27'):
            self.assertEqual(pin_problems(f'(pinned to {shown}) at blob/{revision}/file', revision), [shown], shown)
        self.assertEqual(pin_problems(f'(pinned to `{revision[:10]}`)', revision), [])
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
        self.assertEqual(rule_problems('# watchOS design rules\n\nIntroduction.\n\n## Focus\n\n' + sourced), [])
        for hidden in ('* **A2** Dim it.\n', '+ **A2** Dim it.\n', '1. **A2** Dim it.\n', '  - **A2** Dim it.\n',
                       '**A2** Dim it.\n'):
            self.assertTrue(rule_problems(sourced + hidden), hidden)
            self.assertTrue(rule_problems('## Focus\n' + sourced + hidden), hidden)
        self.assertTrue(rule_problems('## Focus\n' + sourced + 'A2 Dim it, as plain text.\n'))
        wrapped = sourced.replace(' ([', '\n  ([')
        self.assertTrue(rule_problems('## Focus\n' + wrapped), 'a rule must keep its source on its own line')
        link = '[Always On](https://developer.apple.com/design/human-interface-guidelines/always-on)'
        two = f'- **A2** Dim it. ({link}; {link})\n'
        self.assertEqual(rule_problems('# watchOS design rules\n\nIntroduction.\n\n## Always On\n\n' + sourced + two), [])
        for hidden in ('## **A2** Dim it.\n', '## A2 Dim it.\n', '# **A2** Dim it.\n', '### A2 Dim it.\n',
                       '## Dim nonessential content\n',
                       f'- **A2** Dim it. <!-- ({link}) -->\n', f'- **A2** Dim it. (<!-- {link} -->)\n',
                       '- **A2** Dim it. ([](https://developer.apple.com/design/human-interface-guidelines/always-on))\n',
                       f'- **A2** Dim it. ({link}) and more.\n', f'- **A2** Dim it. ({link}; [blog](https://example.com/a))\n',
                       '- **A2** Dim it. ([Always On](https://developer.apple.com.example.com/always-on))\n',
                       f'- **A2** See [this](https://example.com/a) first. ({link})\n'):
            self.assertTrue(rule_problems(sourced + hidden), hidden)
            self.assertTrue(rule_problems('## Focus\n' + sourced + hidden), hidden)
        # Markup that would swallow the rules or a rule's links when the page is rendered.
        for opener in ('```', '```text', '~~~', '   ```', '<pre>', '<details>', '<script>', '<!--', '<![CDATA[',
                       '    indented', '\tindented', '> quoted', '---', '===', '[HIG]: https://example.com/a',
                       'Text with `code', 'Text with <b>markup', 'Text with [a link](https://example.com/a)',
                       'Text\x0c```', 'Text\r```', 'Text\u2028```'):
            for before in ('', 'Introduction.\n'):
                page = f'# watchOS design rules\n\n{before}{opener}\n\n## Focus\n\n{sourced}'
                self.assertTrue(rule_problems(page), repr(opener))
        apple = 'https://developer.apple.com/design/human-interface-guidelines/always-on'
        for hidden in (f'- **A2** Dim `it. ([Always On]({apple}`x))\n', f'- **A2** Dim `it. ({link}) `\n',
                       f'- **A2** Dim it. (\\[Always On]({apple}))\n', f'- **A2** Dim it. ([Always On]({apple} "t"))\n',
                       f'- **A2** Dim it. (![Always On]({apple}))\n', f'- **A2** Dim *it. ([Always* On]({apple}))\n',
                       f'- **A2** Dim it.\u2028({link})\n', f'- **A2** Dim it. ([Always On]({apple}?a=`))\n'):
            self.assertTrue(rule_problems(sourced + hidden), hidden)
            self.assertTrue(rule_problems('## Focus\n' + sourced + hidden), hidden)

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
