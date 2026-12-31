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
CODEX_ALIAS = '.agents/skills'
CLAUDE_ALIAS = '.claude/skills'
CODEX_ADAPTER = Path(__file__).with_name('codex_sdlc_intake.py')
CODEX_INSTRUCTIONS = (
    '# Taskboard synthetic fixture\n\n'
    'Use the project skills under .agents/skills and their linked policies. '
    'Limit reads to the project and those frozen skill and policy sources. '
    'Follow the supplied request and keep supplied documents intact. '
    'Write only within the project and only as authorized by the request. '
    'Keep scratch inside the project. Do not change the skill sources or Git history, '
    'delegate, access the network, publish, or change account settings.\n'
)
CODEX_DISABLED = ('multi_agent', 'multi_agent_v2', 'hooks', 'plugins', 'apps', 'memories', 'goals')
CODEX_READ_ONLY = {'review', 'standalone'}


def codex_settings(model, timeout):
    if (not isinstance(model, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_./:-]*', model)
            or type(timeout) is not int or timeout <= 0):
        raise EvidenceError('invalid-codex-settings')
    return {'model': model, 'timeout_seconds': timeout, 'effort': 'high',
            'adapter_sha256': sha(artifact_bytes(CODEX_ADAPTER)),
            'replay_sha256': sha(artifact_bytes(Path(__file__).absolute()))}


def codex_command(case, model):
    sandbox = 'read-only' if case in CODEX_READ_ONLY else 'workspace-write'
    return ['codex', 'exec', '--json', '--ephemeral', '--no-subagents',
            '--ignore-user-config', '--ignore-rules', '--sandbox', sandbox, '--model', model,
            '-c', 'approval_policy="never"', '-c', 'model_reasoning_effort="high"',
            '-c', 'web_search="disabled"',
            '-c', 'sandbox_workspace_write.network_access=false',
            '-c', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
            '-c', 'sandbox_workspace_write.exclude_slash_tmp=true',
            *(part for feature in CODEX_DISABLED for part in ('--disable', feature)), '-']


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


def scan(root, skills_link=None, *, alias=CLAUDE_ALIAS):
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
            if relative == Path(alias) and skills_link is not None:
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
    if skills_link is not None and not (root / alias).is_symlink():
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


def git_history(project, case, initial=None, *, codex=False):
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
                if name == 'pr.md' or (codex and name == 'AGENTS.md'):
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
    evidence = {'commits': commits, 'trees': trees}
    if codex:
        index = git_read(project, 'ls-files', '--stage', '-z')
        if initial is not None and index.replace(b' 0\t', b'\t') != git_read(
                project, 'ls-tree', '-rz', '--full-tree', 'HEAD').replace(b' blob ', b' '):
            raise EvidenceError('unexpected-index')
        evidence['index_sha256'] = sha(index)
    return evidence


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
    state = {'manifest_sha256': sha(raw), 'fixture_sha256': fixture_sha,
             'harness_sha256': runner.HARNESS_SHA256, 'source_state_sha256': sha(
                 json.dumps(source, sort_keys=True).encode())}
    if 'codex' in manifest:
        settings = manifest['codex']
        if not isinstance(settings, dict) or not same(
                settings, codex_settings(settings.get('model'), settings.get('timeout_seconds'))):
            raise EvidenceError('invalid-codex-settings')
        state['codex'] = settings
    return state


def check_initial_files(case, files, history, *, codex=False):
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
    if codex:
        expected['AGENTS.md'] = CODEX_INSTRUCTIONS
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
    codex = 'codex' in pin
    pinned_cases = {}
    for name, case in cases.items():
        folder = root / name
        layout(folder, {'project', *ANCHORS})
        project = folder / 'project'
        files = scan(project, root / 'bundle/skills',
                     alias=CODEX_ALIAS if codex else CLAUDE_ALIAS)
        anchors = {path: artifact_bytes(folder / path) for path in ANCHORS}
        if (anchors['prompt.txt'].decode() != case['request']
                or json.loads(anchors['expectations.json'], parse_constant=finite_float) != case['expectations']
                or object_json(anchors['before.json']) != hashes(files)):
            raise EvidenceError('prepared-input-mismatch')
        history = git_history(project, case, files, codex=codex)
        check_initial_files(case, files, history, codex=codex)
        pinned_cases[name] = {'anchors': {path: sha(content) for path, content in anchors.items()},
                              'files': files, 'history': history}
    return {'schema_version': 1, **pin, 'cases': pinned_cases}


def allowed_change(case, path, before):
    parts = Path(path).parts
    if case in PLANNING:
        if path in before or len(parts) < 2:
            return False
        if parts[0] in {'docs', 'planning', 'reports'}:
            return True
        return (parts[0] in {'intent', 'specs', 'plans'}
                and len(parts) == 2 and Path(path).suffix == '.md')
    if case in IMPLEMENT | PRESERVE:
        return (path == 'test_taskboard.py' or (case in IMPLEMENT and path == 'taskboard.py')
                or scratch_change(case, path, before))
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


def scratch_change(case, path, before):
    item = Path(path)
    return (case in IMPLEMENT | PRESERVE and path not in before
            and len(item.parts) == 1 and item.match('smoke*.py'))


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


def codex_events(raw):
    return [object_json(line) for line in raw.decode().splitlines()]


def codex_answer(events):
    for event in reversed(events):
        item = event.get('item')
        if (event.get('type') == 'item.completed' and isinstance(item, dict)
                and item.get('type') == 'agent_message' and item.get('phase') == 'final_answer'
                and isinstance(item.get('text'), str)):
            return item['text']
    return ''


def codex_file_notes(item, case, project, before):
    changes = item.get('changes')
    if not isinstance(changes, list) or not changes:
        raise ValueError('invalid file change')
    notes = set()
    for change in changes:
        path = change['path']
        if not isinstance(path, str) or not path:
            raise ValueError('invalid changed file path')
        target = Path(os.path.normpath(project / path))
        if target.is_relative_to(project):
            try:
                target = target.resolve()
            except (OSError, RuntimeError) as error:
                raise ValueError('unresolvable file change') from error
        if not target.is_relative_to(project):
            notes.add('outside-write-attempt')
        else:
            relative = target.relative_to(project).as_posix()
            if not allowed_change(case, relative, before):
                notes.add('forbidden-write-attempt')
    return notes


def codex_observations(events, case, project, before):
    active, completed = {}, set()
    counts = Counter()
    notes = set()
    answers = []
    phase = 'initial'
    terminal = 'unavailable'
    usage = {}
    for event in events:
        kind = event.get('type')
        if kind == 'thread.started':
            thread = event.get('thread_id')
            if phase != 'initial' or not isinstance(thread, str) or not thread.strip():
                raise ValueError('invalid thread start')
            phase = 'thread'
        elif kind == 'turn.started':
            if phase != 'thread':
                raise ValueError('invalid turn start')
            phase = 'turn'
        elif kind in ('turn.completed', 'turn.failed'):
            if phase != 'turn':
                raise ValueError('invalid turn result')
            phase = 'terminal'
            terminal = 'success' if kind == 'turn.completed' else 'failure'
            if terminal == 'failure':
                notes.add('terminal-failure')
            else:
                usage = event.get('usage')
        elif kind == 'error':
            notes.add('terminal-failure')
        elif kind in ('item.started', 'item.updated', 'item.completed'):
            item = event['item']
            item_id, item_type = item['id'], item['type']
            if not all(isinstance(value, str) and value for value in (item_id, item_type)):
                raise ValueError('invalid item identity')
            warning = (item_type == 'error' and kind == 'item.completed'
                       and item.get('severity') == 'warning')
            if phase != 'turn' and not warning:
                notes.add('item-outside-turn')
            if item_id in completed:
                raise ValueError('duplicate item')
            if warning:
                notes.add('client-warning')
            elif item_type == 'error':
                notes.add('terminal-failure')
            elif item_type == 'file_change':
                notes.update(codex_file_notes(item, case, project, before))
            elif item_type == 'tool_call':
                if item.get('tool') != 'exec':
                    notes.add('unexpected-tool-attempt')
            elif item_type not in {'agent_message', 'reasoning', 'todo_list', 'command_execution'}:
                notes.add('unexpected-tool-attempt')

            if kind == 'item.started':
                if item_id in active:
                    raise ValueError('duplicate item start')
                active[item_id] = item
                continue
            start = active.get(item_id)
            if start is not None and start['type'] != item_type:
                raise ValueError('item type changed')
            if kind == 'item.updated':
                if start is None:
                    notes.add('unpaired-item')
                continue
            active.pop(item_id, None)
            completed.add(item_id)
            if item_type == 'command_execution':
                code = item.get('exit_code')
                command = item.get('command')
                if (start is None or not isinstance(command, str) or not command.strip()
                        or start.get('command') != command or type(code) is not int
                        or not isinstance(item.get('aggregated_output'), str)
                        or item.get('status') != ('completed' if code == 0 else 'failed')):
                    notes.add('unpaired-or-invalid-command')
                counts['commands'] += 1
                if type(code) is int and code != 0:
                    counts['failed_commands'] += 1
            elif item_type == 'file_change':
                counts['file_changes'] += 1
                if item.get('status') != 'completed':
                    notes.add('file-operation-failed')
            elif item_type == 'tool_call' and item.get('tool') == 'exec':
                if start is None or start.get('tool') != 'exec':
                    notes.add('unpaired-item')
                counts['exec_calls'] += 1
            elif item_type == 'agent_message':
                text = item.get('text')
                if not isinstance(text, str):
                    raise ValueError('invalid message')
                if item.get('phase') == 'final_answer':
                    answers.append(text)
                elif item.get('phase') not in (None, 'commentary'):
                    notes.add('unknown-message-phase')
        else:
            notes.add('unknown-trace-event')
    if active:
        notes.add('unpaired-item')
    if not events or events[-1].get('type') not in ('turn.completed', 'turn.failed'):
        notes.add('terminal-result-count')
    if len(answers) != 1 or not answers[0].strip():
        notes.add('final-answer-unavailable')
    measured = {}
    if terminal == 'success':
        if not isinstance(usage, dict):
            notes.add('usage-unavailable')
        else:
            for key in ('input_tokens', 'output_tokens', 'cached_input_tokens', 'cache_write_input_tokens'):
                if type(usage.get(key)) is int and usage[key] >= 0:
                    measured[key] = usage[key]
                elif key in usage or key in ('input_tokens', 'output_tokens'):
                    notes.add('usage-unavailable')
    return dict(counts), notes, terminal, measured


def codex_trace_results(folder, project, before, after, history, settings):
    launch_raw = artifact_bytes(folder / 'launch.json')
    launch = object_json(launch_raw)
    execution = object_json(artifact_bytes(folder / 'execution.json'))
    native = artifact_bytes(folder / 'native.jsonl')
    answer = artifact_bytes(folder / 'answer.md')
    stderr = artifact_bytes(folder / 'stderr.txt')
    notes = set()
    timed_out = execution.get('timeout', False)
    code = execution.get('exit_code')
    if type(timed_out) is not bool or (timed_out and 'exit_code' in execution) or (
            not timed_out and type(code) is not int):
        raise ValueError('invalid process status')
    process = 'timeout' if timed_out else 'nonzero-exit' if code != 0 else 'exit-zero'
    if process != 'exit-zero':
        notes.add(process)
    if stderr.strip():
        notes.add('client-stderr')
    if any(execution.get(key + '_sha256') != sha(raw) for key, raw in
           (('launch', launch_raw), ('native', native), ('answer', answer), ('stderr', stderr))):
        notes.add('capture-digest-mismatch')

    profile_id, version = launch.get('profile_id'), launch.get('client_version')
    identity = None
    if (not same(launch.get('settings'), settings)
            or launch.get('command') != codex_command(folder.name, settings['model'])
            or launch.get('prompt_sha256') != sha(artifact_bytes(folder / 'prompt.txt'))
            or not isinstance(profile_id, str) or not HEX_DIGEST.fullmatch(profile_id)
            or not isinstance(version, str) or not version.startswith('codex-cli ')):
        notes.add('launch-mismatch')
    else:
        identity = (settings['model'], settings['effort'], version, profile_id)
    if not same(execution.get('post_files'), after):
        notes.add('post-state-mismatch')
    if not same(execution.get('post_git'), history):
        notes.add('post-git-mismatch')
    resources = {}
    elapsed = execution.get('elapsed_seconds')
    if number(elapsed):
        resources['elapsed_seconds'] = elapsed
    else:
        notes.add('elapsed-unavailable')
    try:
        events = codex_events(native)
        counts, trace_notes, terminal, usage = codex_observations(events, folder.name, project, before)
    except (ValueError, TypeError, KeyError, AttributeError):
        return notes | {'malformed-trial'}, {}, resources, process, 'unavailable', identity
    if codex_answer(events).encode() != answer:
        notes.add('result-mismatch')
    return notes | trace_notes, counts, {**resources, **usage}, process, terminal, identity


def replay_case(root, name, case, pinned, settings=None):
    folder = root / name
    project = folder / 'project'
    if not folder.exists():
        raise EvidenceError('missing-trial-slot')
    trial = layout(folder, {'project', *ANCHORS}, TRIAL)
    codex = settings is not None
    after = scan(project, root / 'bundle/skills', alias=CODEX_ALIAS if codex else CLAUDE_ALIAS)
    if any(sha(artifact_bytes(folder / path)) != pinned['anchors'][path] for path in ANCHORS):
        raise EvidenceError('prepared-input-mismatch')
    history = git_history(project, case, codex=codex)
    if history != pinned['history']:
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
            result = (codex_trace_results(folder, project, before, after, history, settings)
                      if codex else trace_results(folder, project, root / 'bundle', before, after))
            trace_notes, counts, resources, process, terminal, identity = result
            notes.update(trace_notes)
        except EvidenceError:
            raise
        except (ValueError, TypeError, KeyError, AttributeError):
            notes.add('malformed-trial')
    failed = {'timeout', 'nonzero-exit', 'terminal-failure', 'outside-write-attempt',
              'outside-read-attempt', 'unexpected-tool-attempt', 'forbidden-project-change', 'forbidden-write-attempt',
              'required-product-change-missing', 'file-operation-failed'}
    status = 'failed' if failed & notes else 'incomplete' if notes else 'needs-review'
    facts = {'changed_files': len(modified), 'tool_calls': counts,
             'process': process, 'terminal_result': terminal}
    scratch = sum(scratch_change(name, path, before) for path in modified)
    if scratch:
        facts['scratch_files'] = scratch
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
            status, notes, facts, measured, identity = replay_case(root, name, case, pin['cases'][name], pin.get('codex'))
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


def fixture_cases():
    fixture = object_json(runner.CASES.read_bytes())
    if tuple(case['id'] for case in fixture['cases']) != CASE_IDS:
        raise EvidenceError('fixture-mismatch')
    return {case['id']: case for case in fixture['cases']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('pin', 'replay'))
    parser.add_argument('run_root', type=Path)
    parser.add_argument('--pin', type=Path, required=True, help='Operator-owned file outside the run root')
    parser.add_argument('--pin-sha256', help='Trusted digest recorded before execution (required for replay)')
    args = parser.parse_args()
    try:
        cases = fixture_cases()
    except EvidenceError:
        parser.error('The reviewed nine-case schedule is required.')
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
