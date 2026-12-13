"""The vendored typesafe-ai package: its entries are regular files that are the pinned upstream blobs and match
the recorded digests, and every record declares and displays only the pinned revision."""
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
CATALOG_URL = re.compile(r'https://github\.com/typesafe-ai/skills/blob/([0-9a-f]{40})/skills/typesafe-ai/SKILL\.md')
# Hexadecimal tokens of seven or more characters with at least one digit and one letter: revisions, tree and blob
# IDs and digests, but not English words or plain numbers.
HEX_TOKEN = re.compile(r'(?<![0-9A-Za-z])(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,64}(?![0-9A-Za-z])')
# Revisions of this repository, not of the upstream package, that the decision note names on purpose.
NOTE_REPOSITORY_REVISIONS = {'2d7ce84'}


def git_blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def package_entries():
    """Every entry under the package, found without following symbolic links."""
    found = []

    def walk(directory):
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                found.append(Path(entry.path))
                if entry.is_dir(follow_symlinks=False):
                    walk(entry.path)
    walk(SKILL)
    return found


def entry_bytes(path):
    """The bytes Git would store: a link's target text, a regular file's content."""
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode):
        return os.fsencode(os.readlink(path))
    return path.read_bytes() if stat.S_ISREG(mode) else b''


def vendored_entries():
    return {str(path.relative_to(SKILL)): path for path in package_entries()
            if path != SKILL / 'provenance.json' and not stat.S_ISDIR(path.lstat().st_mode)}


def catalog_entry():
    entries = json.loads((ROOT / 'docs/map/catalog.json').read_text())['entries']
    return next((e for e in entries if e['id'] == 'typesafe-ai'), None)


def explanation_entry():
    entries = json.loads((ROOT / 'docs/map/skill-explanations.json').read_text())['entries']
    return next((e for e in entries if e['id'] == 'typesafe-ai'), None)


def upstream_entry():
    """The paragraphs of docs/upstream/README.md that link the TypeSafe decision note."""
    paragraphs = (ROOT / 'docs/upstream/README.md').read_text().split('\n\n')
    return [p for p in paragraphs if '(../decisions/typesafe-ai-skill.md)' in p]


class VendoredTypesafeAiTests(unittest.TestCase):
    def assert_names_pin(self, shown, where):
        self.assertTrue(len(shown) >= 7 and UPSTREAM_REVISION.startswith(shown),
                        f'{where} names revision {shown}, not the pin {UPSTREAM_REVISION}')

    def test_recorded_identity_agrees(self):
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        self.assertEqual(provenance['revision'], UPSTREAM_REVISION)
        self.assertEqual(provenance['upstream'], UPSTREAM)
        self.assertEqual(provenance['path'], UPSTREAM_PATH)
        self.assertEqual(provenance['tree'], UPSTREAM_TREE)
        self.assertEqual(provenance['license'], 'MIT')
        self.assertEqual(provenance['license_path'], f'{UPSTREAM_PATH}/LICENSE')
        self.assertEqual(provenance['adaptations'], [])
        self.assertEqual(provenance['skill_dependencies'], [])
        entry = explanation_entry()
        self.assertIsNotNone(entry, 'docs/map/skill-explanations.json has no typesafe-ai entry')
        self.assertEqual(entry['source_basis'], 'adopted-upstream')
        self.assertEqual(entry['adopted_upstream'], UPSTREAM)
        self.assertEqual(entry['adopted_revision'], UPSTREAM_REVISION)
        self.assertEqual(entry['adopted_path'], UPSTREAM_PATH)
        self.assertEqual(entry['local_skill_sha256'], provenance['files']['SKILL.md'])

    def test_each_record_declares_the_pinned_revision(self):
        note = (ROOT / 'docs/decisions/typesafe-ai-skill.md').read_text()
        declared = re.findall(r'^Selected typesafe-ai/skills revision: `([0-9a-f]{40})`', note, re.M)
        self.assertEqual(declared, [UPSTREAM_REVISION],
                         'the decision note must declare the pin once as "Selected typesafe-ai/skills revision"')
        paragraphs = upstream_entry()
        self.assertEqual(len(paragraphs), 1, 'docs/upstream/README.md needs one TypeSafe import entry')
        imported = re.findall(r'`skills/typesafe-ai` at `([0-9a-f]{7,40})`', paragraphs[0])
        self.assertEqual(len(imported), 1, 'the TypeSafe import entry must name the imported revision once')
        self.assertGreaterEqual(len(imported[0]), 10, 'the TypeSafe import entry shows at least ten characters')
        self.assert_names_pin(imported[0], 'the TypeSafe import entry of docs/upstream/README.md')
        entry = catalog_entry()
        self.assertIsNotNone(entry, 'docs/map/catalog.json has no typesafe-ai entry')
        self.assertEqual(entry['source'], f'{UPSTREAM_PATH}/SKILL.md')
        urls = [CATALOG_URL.fullmatch(s['url']) for s in entry['explanation']['sources'] if 'url' in s]
        self.assertTrue(urls and all(urls), 'the typesafe-ai catalog entry must link only the upstream SKILL.md')
        self.assertEqual([m.group(1) for m in urls], [UPSTREAM_REVISION],
                         'the typesafe-ai catalog entry links another revision of the upstream SKILL.md')

    def test_displayed_short_pins_name_the_pinned_revision(self):
        catalog = json.dumps(catalog_entry())
        labels = re.findall(r'pinned to ([0-9a-f]{7,40})', catalog)
        self.assertTrue(labels, 'the typesafe-ai catalog entry no longer labels its upstream link with the pin')
        for shown in labels:
            self.assert_names_pin(shown, 'the "pinned to" label of the typesafe-ai catalog entry')
        for shown in re.findall(r'typesafe-ai/skills ([0-9a-f]{7,40})', catalog):
            self.assert_names_pin(shown, 'the typesafe-ai catalog entry text')
        provenance = json.loads((SKILL / 'provenance.json').read_text())
        selected = re.findall(r'typesafe-ai/skills ([0-9a-f]{7,40})', provenance['selection'])
        self.assertTrue(selected, 'the provenance selection text no longer names the selected revision')
        for shown in selected:
            self.assert_names_pin(shown, 'the selection text of provenance.json')
        blobs = re.findall(r'([0-9a-f]{7,40}) for (SKILL\.md|LICENSE)\b', provenance['validation'])
        self.assertEqual(sorted(name for _, name in blobs), sorted(UPSTREAM_BLOBS),
                         'the provenance validation text names each upstream blob once')
        for shown, name in blobs:
            self.assertTrue(UPSTREAM_BLOBS[name].startswith(shown),
                            f'the validation text of provenance.json names blob {shown} for {name}')

    def test_no_record_displays_another_revision(self):
        provenance_text = (SKILL / 'provenance.json').read_text()
        provenance = json.loads(provenance_text)
        known = {UPSTREAM_REVISION, UPSTREAM_TREE, *UPSTREAM_BLOBS.values(), *provenance['files'].values()}
        records = {
            'skills/typesafe-ai/provenance.json': (provenance_text, set()),
            'the typesafe-ai catalog entry': (json.dumps(catalog_entry()), set()),
            'the typesafe-ai explanation entry': (json.dumps(explanation_entry()), set()),
            'the TypeSafe import entry of docs/upstream/README.md': ('\n\n'.join(upstream_entry()), set()),
            'docs/decisions/typesafe-ai-skill.md': ((ROOT / 'docs/decisions/typesafe-ai-skill.md').read_text(),
                                                    NOTE_REPOSITORY_REVISIONS),
        }
        for where, (text, allowed) in records.items():
            unknown = sorted(t for t in set(HEX_TOKEN.findall(text)) - allowed
                             if not any(k.startswith(t) for k in known))
            self.assertEqual(unknown, [], f'{where} displays identifiers that are not the pinned upstream ones')

    def test_package_holds_only_regular_files(self):
        entries = {str(path.relative_to(SKILL)): path for path in package_entries()}
        irregular = sorted(name for name, path in entries.items() if not stat.S_ISREG(path.lstat().st_mode))
        self.assertEqual(irregular, [], f'package entries must be regular files, not links or directories: '
                                        f'{", ".join(f"{UPSTREAM_PATH}/{n}" for n in irregular)}')
        unexpected = sorted(set(entries) ^ set(PACKAGE_ENTRIES))
        self.assertEqual(unexpected, [], f'unexpected or missing package entries: '
                                         f'{", ".join(f"{UPSTREAM_PATH}/{n}" for n in unexpected)}')

    def test_vendored_files_match_the_recorded_digests(self):
        recorded = json.loads((SKILL / 'provenance.json').read_text())['files']
        actual = {name: hashlib.sha256(entry_bytes(path)).hexdigest() for name, path in vendored_entries().items()}
        self.assertEqual(sorted(actual), sorted(recorded), 'the vendored file set differs from the record')
        changed = sorted(name for name in actual if actual[name] != recorded[name])
        self.assertEqual(changed, [], 'vendored files must stay byte-identical to the pinned upstream')

    def test_vendored_files_are_the_upstream_blobs(self):
        actual = {name: git_blob_id(entry_bytes(path)) for name, path in vendored_entries().items()}
        self.assertEqual(actual, UPSTREAM_BLOBS, 'vendored files must be the upstream blobs at the pinned revision')

    def test_mit_license_is_declared_and_present(self):
        frontmatter = (SKILL / 'SKILL.md').read_text().split('---')[1]
        self.assertIn('license: MIT', frontmatter.splitlines())
        license_text = (SKILL / 'LICENSE').read_text()
        self.assertIn('MIT License', license_text)
        self.assertIn('Permission is hereby granted, free of charge', license_text)


if __name__ == '__main__':
    unittest.main()
