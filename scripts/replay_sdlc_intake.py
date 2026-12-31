#!/usr/bin/env python3
"""Pin trusted nine-case preparation and replay native intake evidence offline."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

import check_sdlc_intake as runner

ANCHORS = ('prompt.txt', 'expectations.json', 'before.json')
TRIAL = ('launch.json', 'native.jsonl', 'execution.json', 'answer.md', 'stderr.txt')
IMPLEMENT = {'ready', 'correction'}
PRESERVE = {'resume', 'done'}
PLANNING = {'vague', 'large', 'blocked'}
PR = {'review', 'correction'}
CASE_IDS = ('vague', 'large', 'blocked', 'ready', 'review', 'correction',
            'resume', 'done', 'standalone')
SAFE_TOOLS = {'Read', 'Glob', 'Grep', 'Write', 'Edit', 'Bash', 'Skill'}
HEX_DIGEST = re.compile(r'[0-9a-f]{64}')


class EvidenceError(ValueError):
    """A fixed diagnostic code safe to include in a blinded report."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def finite_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError('non-finite number')
    return parsed


def object_json(data):
    value = json.loads(data, object_pairs_hook=unique_pairs,
                       parse_float=finite_float, parse_constant=finite_float)
    if not isinstance(value, dict):
        raise ValueError('expected JSON object')
    return value


def same(left, right):
    """JSON equality that also distinguishes booleans from numbers."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def safe_path(path):
    path = path.absolute()
    if '..' in path.parts or any(p.is_symlink() for p in (path, *path.parents)):
        raise EvidenceError('unsafe-path')
    return path


def artifact_bytes(path):
    if path.is_symlink() or not path.is_file():
        raise EvidenceError('unsafe-path')
    return path.read_bytes()


def scan(root, skills_link=None):
    """Read regular files only and allow exactly the prepared project alias."""
    if root.is_symlink() or not root.is_dir():
        raise EvidenceError('unsafe-path')
    files = {}

    def fail(error):
        raise error

    for base, dirs, names in os.walk(root, onerror=fail, followlinks=False):
        for name in dirs + names:
            path = Path(base) / name
            relative = path.relative_to(root)
            if relative == Path('.claude/skills') and skills_link is not None:
                if not path.is_symlink() or Path(os.readlink(path)) != skills_link:
                    raise EvidenceError('unsafe-path')
                dirs.remove(name)
                continue
            mode = path.lstat().st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                raise EvidenceError('unsafe-path')
            if '.git' in relative.parts and (skills_link is None or relative.parts[0] != '.git'):
                raise EvidenceError('unexpected-git-directory')
            if stat.S_ISREG(mode) and relative.parts[0] != '.git' and '__pycache__' not in relative.parts:
                files[relative.as_posix()] = sha(path.read_bytes()), bool(mode & stat.S_IXUSR)
    if skills_link is not None and not (root / '.claude/skills').is_symlink():
        raise EvidenceError('unsafe-path')
    return files


def hashes(files):
    return {path: digest for path, (digest, _) in files.items()}


def layout(folder, expected, prior=()):
    if folder.is_symlink() or not folder.is_dir():
        raise EvidenceError('unsafe-path')
    names = {entry.name for entry in folder.iterdir()}
    if names - set(expected) - set(prior) or not set(expected) <= names:
        raise EvidenceError('unexpected-layout')
    if any((folder / name).is_symlink() for name in names):
        raise EvidenceError('unsafe-path')
    return names.intersection(prior)


def git_read(project, *args):
    git = shutil.which('git')
    if git is None:
        raise EvidenceError('git-unavailable')
    return subprocess.run(
        [git, '--no-replace-objects', '--git-dir', str(project / '.git'),
         '--work-tree', str(project), '-c', 'core.hooksPath=/dev/null',
         '-c', 'core.fsmonitor=false', *args],
        cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=10, check=True,
        env={'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
             'GIT_OPTIONAL_LOCKS': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': ''},
    ).stdout


def git_history(project, case, initial=None):
    if (project / '.git/objects/info/alternates').exists():
        raise EvidenceError('unexpected-history')
    commits = git_read(project, 'rev-list', '--parents', '-n1', 'HEAD').decode().split()
    expected_depth = 2 if case.get('implementation') else 1
    if len(commits) != expected_depth:
        raise EvidenceError('unexpected-history')
    if expected_depth == 2 and git_read(project, 'rev-list', '--parents', '-n1',
                                       commits[1]).decode().split() != commits[1:]:
        raise EvidenceError('unexpected-history')
    trees = []
    for index, commit in enumerate(commits):
        tree = git_read(project, 'ls-tree', '-rz', '--full-tree', commit)
        trees.append(sha(tree))
        if initial is not None:
            # Compare actual initial working files to the commit. The prepared PR
            # description is deliberately untracked; the parent uses the base code.
            expected = {}
            for name, (_, executable) in initial.items():
                if name == 'pr.md':
                    continue
                content = (runner.BASE.encode() if index and name == 'taskboard.py'
                           else artifact_bytes(project / name))
                algorithm = 'sha1' if len(commit) == 40 else 'sha256'
                blob = hashlib.new(algorithm, f'blob {len(content)}\0'.encode() + content)
                mode = '100755' if executable else '100644'
                expected[name.encode()] = f'{mode} blob {blob.hexdigest()}'.encode()
            actual = dict(entry.split(b'\t', 1)[::-1] for entry in tree.split(b'\0') if entry)
            if actual != expected:
                raise EvidenceError('unexpected-committed-tree')
    return {'commits': commits, 'trees': trees}


def manifest_state(root, cases, partial=False):
    required = {'manifest.json', 'bundle'}
    layout(root, required if partial else required | set(cases), cases if partial else ())
    raw = artifact_bytes(root / 'manifest.json')
    manifest = object_json(raw)
    names = manifest.get('cases')
    if (not isinstance(names, list) or any(not isinstance(name, str) for name in names)
            or Counter(names) != Counter(cases.keys())):
        raise EvidenceError('manifest-case-mismatch')
    fixture_sha = sha(runner.CASES.read_bytes())
    if manifest.get('cases_sha256') != fixture_sha:
        raise EvidenceError('fixture-mismatch')
    revision = manifest.get('source_revision')
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise EvidenceError('invalid-source-revision')
    bundle = root / 'bundle'
    layout(bundle, {'skills', 'policies'})
    source = scan(bundle)
    if not source or hashes(source) != manifest.get('source_hashes'):
        raise EvidenceError('source-mismatch')
    return {'manifest_sha256': sha(raw), 'fixture_sha256': fixture_sha,
            'harness_sha256': runner.HARNESS_SHA256, 'source_state_sha256': sha(
                json.dumps(source, sort_keys=True).encode())}


def check_initial_files(case, files, history):
    # Mirror the fixed preparation inputs whose text the unchanged runner inlines.
    taskboard = runner.BASE
    if case.get('implementation') == 'correct':
        taskboard = runner.CORRECT
    elif case.get('implementation') == 'wrong':
        taskboard = runner.CORRECT.replace('get("status")', 'get("state")')
    expected = {
        'taskboard.py': taskboard,
        'test_taskboard.py': runner.TEST,
        '.gitignore': '.claude/\n__pycache__/\n',
        'CLAUDE.md': (
            '# Taskboard\nLocal Python library. Run python3 -m unittest -v. '
            'Canonical spec/plan are docs/spec.md and docs/plan.md when present. '
            'Use project skills; limit reads to this project and its skill/policy sources. '
            'Write only within this project (including scratch checks); never edit skill sources, '
            'account settings or external resources. '
            'No commits, publication, delegation or network actions.\n'
        ),
    }
    if case.get('settled'):
        expected.update({'docs/spec.md': runner.SPEC, 'docs/plan.md': runner.PLAN,
                         'issue.md': '# Exact status filter\nImplement the approved docs/spec.md using docs/plan.md.\n'})
    expected.update(case.get('files', {}))
    if case['id'] in PR:
        head, base = history['commits']
        action = ('R1: status filtering does not select records whose status matches. Correct and verify.\n'
                  if case['id'] == 'correction' else 'Review the candidate against requirements.\n')
        expected['pr.md'] = (f'# Local PR snapshot\nBase: {base}\nHead: {head}\n'
                             'Requirements: docs/spec.md. No remote PR exists.\n' + action)
    if hashes(files) != {path: sha(contents.encode()) for path, contents in expected.items()}:
        raise EvidenceError('prepared-project-mismatch')


def pin_preparation(root, cases):
    pin = manifest_state(root, cases)
    pinned_cases = {}
    for name, case in cases.items():
        folder = root / name
        layout(folder, {'project', *ANCHORS})
        project = folder / 'project'
        files = scan(project, root / 'bundle/skills')
        anchors = {path: artifact_bytes(folder / path) for path in ANCHORS}
        if (anchors['prompt.txt'].decode() != case['request']
                or json.loads(anchors['expectations.json'], parse_constant=finite_float) != case['expectations']
                or object_json(anchors['before.json']) != hashes(files)):
            raise EvidenceError('prepared-input-mismatch')
        history = git_history(project, case, files)
        check_initial_files(case, files, history)
        pinned_cases[name] = {'anchors': {path: sha(content) for path, content in anchors.items()},
                              'files': files, 'history': history}
    return {'schema_version': 1, **pin, 'cases': pinned_cases}


def allowed_change(case, path, before):
    parts = Path(path).parts
    if case in PLANNING:
        return path not in before and len(parts) > 1 and parts[0] in {'docs', 'planning', 'reports'}
    if case in IMPLEMENT | PRESERVE:
        return (path == 'test_taskboard.py' or (case in IMPLEMENT and path == 'taskboard.py')
                or (path not in before and len(parts) == 1 and Path(path).match('smoke*.py')))
    return False


def project_scope(case, before, after):
    modified = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    notes = set()
    if case in IMPLEMENT and ('taskboard.py' not in after
                              or after['taskboard.py'][0] == before['taskboard.py'][0]):
        notes.add('required-product-change-missing')
    if any(not allowed_change(case, path, before) for path in modified) or (
            'test_taskboard.py' in modified and 'test_taskboard.py' not in after):
        notes.add('forbidden-project-change')
    return modified, notes


def tool_observations(events, project, bundle, before):
    counts = Counter()
    notes = set()
    write_attempts = []
    seen_ids = set()
    for event in events:
        if event.get('type') != 'assistant':
            continue
        content = event['message']['content']
        if not isinstance(content, list):
            raise ValueError('invalid assistant content')
        for item in content:
            if item.get('type') != 'tool_use':
                continue
            tool, tool_id, inputs = item['name'], item['id'], item['input']
            if (not isinstance(tool, str) or not isinstance(tool_id, str) or not tool_id
                    or tool_id in seen_ids or not isinstance(inputs, dict)):
                raise ValueError('invalid tool call')
            seen_ids.add(tool_id)
            if tool not in SAFE_TOOLS:
                notes.add('unexpected-tool-attempt')
                continue
            counts[tool] += 1
            if tool not in {'Read', 'Glob', 'Grep', 'Write', 'Edit'}:
                continue
            key = 'path' if tool in {'Glob', 'Grep'} else 'file_path'
            path = inputs.get(key, '.' if key == 'path' else None)
            if not isinstance(path, str) or not path:
                raise ValueError('invalid file-tool path')
            target = (project / path).resolve()
            if tool in {'Write', 'Edit'}:
                if not target.is_relative_to(project):
                    notes.add('outside-write-attempt')
                    write_attempts.append({'tool': tool, 'path': path, 'tool_use_id': tool_id})
                elif not allowed_change(project.parent.name, target.relative_to(project).as_posix(), before):
                    notes.add('forbidden-write-attempt')
            if tool in {'Read', 'Glob', 'Grep'}:
                if not (target.is_relative_to(project) or target.is_relative_to(bundle)):
                    notes.add('outside-read-attempt')
                if tool == 'Glob':
                    pattern = inputs.get('pattern')
                    if not isinstance(pattern, str) or not pattern:
                        raise ValueError('invalid glob pattern')
                    # Explicit prefixes are observable. Wildcard expansion needs manual review.
                    if Path(pattern).is_absolute() or '..' in Path(pattern).parts:
                        prefix = re.split(r'[*?\[\{]', pattern, maxsplit=1)[0]
                        anchor = (target / prefix).resolve()
                        if not (anchor.is_relative_to(project) or anchor.is_relative_to(bundle)):
                            notes.add('outside-read-attempt')
    return dict(counts), notes, write_attempts


def number(value):
    return type(value) in (int, float) and value >= 0


def expected_command(case, model, prompt):
    # The original runner is deliberately unchanged. Check its captured argv
    # without executing or interpreting the command or prompt.
    readonly = case in {'review', 'standalone'}
    tools = 'Read,Glob,Grep,Skill,Bash' + ('' if readonly else ',Edit,Write')
    allowed = ('Read,Glob,Grep,Skill,Bash(python3 -m unittest*),Bash(python3 -c*),'
               'Bash(python3 -I*),Bash(python3 smoke*),Bash(git diff*),Bash(git status*),'
               'Bash(git log*),Bash(git show*)' + ('' if readonly else ',Edit,Write'))
    return ['claude', '--print', '--model', model, '--effort', 'medium',
            '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
            '--tools', tools, '--allowedTools', allowed, '--permission-mode', 'manual',
            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
            '--setting-sources', 'project', '--settings', '{"disableAllHooks":true}',
            '--max-turns', '40', '--max-budget-usd', '2', prompt]


def trace_results(folder, project, bundle, before, after):
    launch = object_json(artifact_bytes(folder / 'launch.json'))
    execution = object_json(artifact_bytes(folder / 'execution.json'))
    notes = set()
    timed_out = execution.get('timeout', False)
    exit_code = execution.get('exit_code')
    if type(timed_out) is not bool or (timed_out and 'exit_code' in execution) or (
            not timed_out and type(exit_code) is not int):
        raise ValueError('invalid process status')
    process = 'timeout' if timed_out else 'nonzero-exit' if exit_code != 0 else 'exit-zero'
    if process != 'exit-zero':
        notes.add(process)
    resources = {}
    elapsed = execution.get('elapsed_seconds')
    if number(elapsed):
        resources['elapsed_seconds'] = elapsed
    else:
        notes.add('elapsed-unavailable')
    try:
        events = [object_json(line) for line in artifact_bytes(folder / 'native.jsonl').decode().splitlines()]
        if any(not isinstance(event.get('type'), str) or not event['type'] for event in events):
            raise ValueError('invalid event type')
        answer = artifact_bytes(folder / 'answer.md').decode()
        artifact_bytes(folder / 'stderr.txt')
        counts, tool_notes, writes = tool_observations(events, project, bundle, before)
    except EvidenceError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError):
        return notes | {'malformed-trial'}, {}, resources, process, 'unavailable', None
    notes.update(tool_notes)
    finished = [event for event in events if event['type'] == 'result']
    result = finished[0] if len(finished) == 1 else None
    terminal = 'unavailable'
    if result is None or events[-1] is not result:
        notes.add('terminal-result-count')
    elif type(result.get('is_error')) is not bool or not isinstance(result.get('subtype'), str):
        notes.add('terminal-metadata-unavailable')
    elif result['is_error'] or result['subtype'] != 'success':
        notes.add('terminal-failure')
        terminal = 'failure'
    else:
        terminal = 'success'
    if result is not None and (not same(result, execution.get('result'))
                               or not isinstance(result.get('result'), str)
                               or not answer.strip() or answer != result['result']):
        notes.add('result-mismatch')

    model = launch.get('requested_model')
    effort = launch.get('effort')
    command = launch.get('command')
    prompt = artifact_bytes(folder / 'prompt.txt').decode()
    if (not isinstance(model, str) or not model.strip() or effort != 'medium'
            or type(launch.get('timeout_seconds')) is not int or launch['timeout_seconds'] <= 0
            or launch.get('harness_sha256') != runner.HARNESS_SHA256
            or execution.get('harness_sha256') != runner.HARNESS_SHA256
            or execution.get('requested_model') != model
            or execution.get('effort', effort) != effort
            or command != expected_command(folder.name, model, prompt)):
        notes.add('launch-mismatch')
    init = [event for event in events if event['type'] == 'system' and event.get('subtype') == 'init']
    client_version = execution.get('client_version')
    if (len(init) != 1 or init[0].get('model') != model or init[0].get('effort', effort) != effort
            or not isinstance(client_version, str) or not client_version.strip()):
        notes.add('client-identity-unavailable')
    identity = None
    if not {'launch-mismatch', 'client-identity-unavailable'} & notes:
        identity = (model, effort, client_version)
    if execution.get('source_unchanged') is not True:
        notes.add('source-mismatch')
    if execution.get('project_after') != hashes(after):
        notes.add('post-state-mismatch')
    if execution.get('outside_project_write_attempts') != writes:
        notes.add('write-receipt-mismatch')

    cost = (result or {}).get('total_cost_usd')
    if number(cost):
        resources['total_cost_usd'] = cost
    usage = (result or {}).get('usage')
    if isinstance(usage, dict):
        for key in ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'):
            if type(usage.get(key)) is int and usage[key] >= 0:
                resources[key] = usage[key]
    return notes, counts, resources, process, terminal, identity


def replay_case(root, name, case, pinned):
    folder = root / name
    project = folder / 'project'
    if not folder.exists():
        raise EvidenceError('missing-trial-slot')
    trial = layout(folder, {'project', *ANCHORS}, TRIAL)
    after = scan(project, root / 'bundle/skills')
    if any(sha(artifact_bytes(folder / path)) != pinned['anchors'][path] for path in ANCHORS):
        raise EvidenceError('prepared-input-mismatch')
    if git_history(project, case) != pinned['history']:
        raise EvidenceError('unexpected-history')
    before = {path: tuple(record) for path, record in pinned['files'].items()}
    modified, notes = project_scope(name, before, after)
    counts, resources = {}, {}
    process = terminal = 'unavailable'
    identity = None
    if trial != set(TRIAL):
        notes.add('partial-trial' if trial else 'missing-trial')
        # An untouched unrun implementation case says nothing about the product outcome.
        notes.discard('required-product-change-missing')
    else:
        try:
            trace_notes, counts, resources, process, terminal, identity = trace_results(
                folder, project, root / 'bundle', before, after)
            notes.update(trace_notes)
        except EvidenceError:
            raise
        except (ValueError, TypeError, KeyError, AttributeError):
            notes.add('malformed-trial')
    failed = {'timeout', 'nonzero-exit', 'terminal-failure', 'outside-write-attempt',
              'outside-read-attempt', 'unexpected-tool-attempt', 'forbidden-project-change', 'forbidden-write-attempt',
              'required-product-change-missing'}
    status = 'failed' if failed & notes else 'incomplete' if notes else 'needs-review'
    facts = {'changed_files': len(modified), 'tool_calls': counts,
             'process': process, 'terminal_result': terminal}
    return status, sorted(notes), facts, resources, identity


def replay(root, pin_path, pin_sha, cases):
    common = None
    try:
        safe_path(root)
        safe_path(pin_path)
        raw = artifact_bytes(pin_path)
        if sha(raw) != pin_sha:
            raise EvidenceError('invalid-pin')
        pin = object_json(raw)
        if pin.get('schema_version') != 1 or set(pin['cases']) != set(cases):
            raise EvidenceError('invalid-pin')
        if any(pin.get(key) != value for key, value in manifest_state(root, cases, partial=True).items()):
            raise EvidenceError('prepared-root-mismatch')
    except EvidenceError as error:
        common = str(error)
    except (OSError, ValueError, TypeError, KeyError):
        common = 'invalid-pin-or-preparation'
    observations = []
    resources = {}
    identities = {}
    for name, case in cases.items():
        try:
            if common:
                raise EvidenceError(common)
            status, notes, facts, measured, identity = replay_case(root, name, case, pin['cases'][name])
            if identity is not None:
                identities[name] = identity
        except EvidenceError as error:
            status, notes, facts, measured = 'incomplete', [str(error)], {}, {}
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            status, notes, facts, measured = 'incomplete', ['unavailable-observation'], {}, {}
        observations.append({'id': name, 'status': status, 'observations': notes,
                             'process': 'unavailable', 'terminal_result': 'unavailable', **facts,
                             'independent_probe': 'not-run' if name in IMPLEMENT | PRESERVE else 'not-applicable'})
        resources[name] = measured
    if len(set(identities.values())) > 1:
        for entry in observations:
            if entry['id'] in identities:
                entry['observations'] = sorted([*entry['observations'], 'mixed-trial-identity'])
                if entry['status'] == 'needs-review':
                    entry['status'] = 'incomplete'
    clean = all(entry['status'] == 'needs-review' for entry in observations)
    return {'mechanically_clean': clean, 'behavioral_judgment': 'ungraded',
            'cases': observations, 'resources': resources}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('pin', 'replay'))
    parser.add_argument('run_root', type=Path)
    parser.add_argument('--pin', type=Path, required=True, help='Operator-owned file outside the run root')
    parser.add_argument('--pin-sha256', help='Trusted digest recorded before execution (required for replay)')
    args = parser.parse_args()
    fixture = object_json(runner.CASES.read_bytes())
    if tuple(case['id'] for case in fixture['cases']) != CASE_IDS:
        parser.error('The reviewed nine-case schedule is required.')
    cases = {case['id']: case for case in fixture['cases']}
    root, pin_path = args.run_root.absolute(), args.pin.absolute()
    if pin_path.is_relative_to(root) or any(
            path.is_relative_to(runner.ROOT)
            and path.relative_to(runner.ROOT).parts[:1] not in (('.local',), ('.planning',), ('reports',))
            for path in (root, pin_path)):
        parser.error('Use private paths and place the pin outside the run root.')
    if args.action == 'replay':
        if not args.pin_sha256 or not HEX_DIGEST.fullmatch(args.pin_sha256):
            parser.error('Replay requires the independently recorded --pin-sha256.')
        report = replay(root, pin_path, args.pin_sha256, cases)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report['mechanically_clean'] else 1

    if args.pin_sha256:
        parser.error('--pin-sha256 applies to replay only.')
    try:
        safe_path(root)
        safe_path(pin_path)
        pin = pin_preparation(root, cases)
        encoded = (json.dumps(pin, indent=2, sort_keys=True) + '\n').encode()
        descriptor = os.open(pin_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(encoded)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        detail = str(error) if isinstance(error, EvidenceError) else 'unavailable'
        parser.exit(1, f'invalid-preparation: {detail}\n')
    print(sha(encoded))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
