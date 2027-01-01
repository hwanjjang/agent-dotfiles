#!/usr/bin/env python3
"""Prepare the synthetic intake fixtures or explicitly capture an opt-in Codex run."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

import replay_sdlc_intake as replay
from replay_sdlc_intake import EvidenceError, runner

DEFAULT_TIMEOUT = 300


def private(path):
    path = replay.safe_path(path)
    repo = runner.ROOT
    if path.is_relative_to(repo) and path.relative_to(repo).parts[:1] != ('.local',):
        raise EvidenceError('private-path-required')
    return path


def prepare(root, source, settings, cases):
    source = replay.safe_path(source)
    if root.is_relative_to(source / 'skills') or root.is_relative_to(source / 'policies'):
        raise EvidenceError('private-path-required')
    for folder in ('skills', 'policies'):
        replay.scan(source / folder)
    fixed_date = '2000-01-01T00:00:00+00:00'
    # Reuse the unchanged fixture author. Isolate its Git environment and set
    # timestamps so the same fixtures have the same parents and commit IDs.
    env = {
        'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
        'GIT_AUTHOR_DATE': fixed_date, 'GIT_COMMITTER_DATE': fixed_date,
        'GIT_CONFIG_COUNT': '4',
        'GIT_CONFIG_KEY_0': 'commit.gpgsign', 'GIT_CONFIG_VALUE_0': 'false',
        'GIT_CONFIG_KEY_1': 'core.hooksPath', 'GIT_CONFIG_VALUE_1': os.devnull,
        'GIT_CONFIG_KEY_2': 'init.defaultObjectFormat', 'GIT_CONFIG_VALUE_2': 'sha1',
        'GIT_CONFIG_KEY_3': 'init.templateDir', 'GIT_CONFIG_VALUE_3': '',
    }
    subprocess.run(
        [sys.executable, '-B', runner.__file__, 'prepare', str(root), '--source', str(source)],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        umask=0o077, check=True, timeout=120,
    )
    manifest_path = root / 'manifest.json'
    manifest = replay.object_json(manifest_path.read_bytes())
    manifest_path.write_text(json.dumps({**manifest, 'codex': settings}, indent=2) + '\n')
    for name in cases:
        folder = root / name
        project = folder / 'project'
        (project / replay.CLAUDE_ALIAS).unlink()
        (project / '.claude').rmdir()
        alias = project / replay.CODEX_ALIAS
        alias.parent.mkdir(mode=0o700)
        alias.symlink_to(root / 'bundle/skills', target_is_directory=True)
        (project / 'AGENTS.md').write_text(replay.CODEX_INSTRUCTIONS)
        exclude = project / '.git/info/exclude'
        exclude.parent.mkdir(exist_ok=True)
        with exclude.open('a') as stream:
            stream.write(f'\n/AGENTS.md\n/{replay.CODEX_ALIAS}\n')
        files = replay.scan(project, root / 'bundle/skills', alias=replay.CODEX_ALIAS)
        (folder / 'before.json').write_text(json.dumps(replay.hashes(files), indent=2) + '\n')


def read_pin(root, path, digest, cases):
    raw = replay.artifact_bytes(path)
    if replay.sha(raw) != digest:
        raise EvidenceError('invalid-pin')
    pin = replay.object_json(raw)
    if (pin.get('schema_version') != 1 or set(pin['cases']) != set(cases)
            or 'codex' not in pin or any(
                not replay.same(pin.get(key), value)
                for key, value in replay.manifest_state(root, cases).items())):
        raise EvidenceError('prepared-root-mismatch')
    return pin


def check_slot(root, name, case, pinned):
    folder = root / name
    replay.layout(folder, {'project', *replay.ANCHORS})
    project = folder / 'project'
    files = replay.scan(project, root / 'bundle/skills', alias=replay.CODEX_ALIAS)
    if not replay.same(pinned['files'], files) or not replay.same(
            pinned['history'], replay.git_history(project, case, codex=True)):
        raise EvidenceError('prepared-project-mismatch')
    anchors = {item: replay.sha(replay.artifact_bytes(folder / item)) for item in replay.ANCHORS}
    if anchors != pinned['anchors']:
        raise EvidenceError('prepared-input-mismatch')


def capture(root, name, case, settings, binary, profile, env, version):
    folder = root / name
    project = folder / 'project'
    command = replay.codex_command(name, settings['model'])
    prompt = replay.artifact_bytes(folder / 'prompt.txt')
    launch = {
        'command': command, 'settings': settings, 'prompt_sha256': replay.sha(prompt),
        'profile_id': replay.sha(os.fsencode(profile)), 'client_version': version,
    }
    # The reservation precedes the process. Any interruption leaves a slot
    # that replay can report and a subsequent invocation cannot overwrite.
    with (folder / 'launch.json').open('x') as stream:
        json.dump(launch, stream)
    start = time.monotonic()
    outcome = {}
    with (folder / 'native.jsonl').open('xb') as trace, (folder / 'stderr.txt').open('xb') as stderr:
        try:
            with subprocess.Popen(
                    [binary, *command[1:]], cwd=project, env=env, stdin=subprocess.PIPE,
                    stdout=trace, stderr=stderr, start_new_session=True, umask=0o077) as child:
                try:
                    child.communicate(prompt, timeout=settings['timeout_seconds'])
                    outcome = {'exit_code': child.returncode}
                except BaseException as error:
                    # Reap the group on timeout or interruption, retaining bytes.
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait()
                    if not isinstance(error, subprocess.TimeoutExpired):
                        raise
                    outcome = {'timeout': True}
        except OSError:
            outcome = {'exit_code': 127}
    elapsed = time.monotonic() - start
    native = replay.artifact_bytes(folder / 'native.jsonl')
    try:
        answer = replay.codex_answer(replay.codex_events(native))
    except (ValueError, TypeError, KeyError):
        answer = ''
    with (folder / 'answer.md').open('x', encoding='utf-8') as stream:
        stream.write(answer)
    try:
        after = replay.scan(project, root / 'bundle/skills', alias=replay.CODEX_ALIAS)
        history = replay.git_history(project, case, codex=True)
    except (OSError, ValueError, subprocess.SubprocessError):
        after = history = None
    with (folder / 'execution.json').open('x') as stream:
        json.dump({
            **outcome, 'elapsed_seconds': elapsed, 'post_files': after, 'post_git': history,
            'launch_sha256': replay.sha(replay.artifact_bytes(folder / 'launch.json')),
            'native_sha256': replay.sha(native),
            'answer_sha256': replay.sha(answer.encode()),
            'stderr_sha256': replay.sha(replay.artifact_bytes(folder / 'stderr.txt')),
        }, stream)


def check_profile_inputs(profile):
    if not replay.safe_path(profile).is_dir():
        raise EvidenceError('separate-profile-required')
    for name in ('AGENTS.md', 'AGENTS.override.md'):
        instruction = profile / name
        if instruction.exists() or instruction.is_symlink():
            raise EvidenceError('custom-profile-instructions')
    system_skills = profile / 'skills/.system'
    for relative in ('skills', replay.CODEX_ALIAS):
        directory = replay.safe_path(profile / relative)
        if not directory.exists():
            continue
        if not directory.is_dir():
            raise EvidenceError('custom-profile-skills')
        for entry in directory.iterdir():
            if entry == system_skills and not entry.is_symlink() and entry.is_dir():
                continue
            if entry.is_symlink() or not entry.is_file() or entry.name == 'SKILL.md':
                raise EvidenceError('custom-profile-skills')


def run(root, profile, pin_path, digest, case_ids, cases, model, timeout):
    pin = read_pin(root, pin_path, digest, cases)
    settings = pin['codex']
    if model != settings['model'] or timeout not in (None, settings['timeout_seconds']):
        raise EvidenceError('invalid-codex-settings')
    default_profile = Path.home().resolve() / '.codex'
    reserved = (runner.ROOT, root, default_profile, default_profile.resolve())
    if (pin_path.is_relative_to(profile) or any(
            profile.is_relative_to(path) or path.is_relative_to(profile) for path in reserved)):
        raise EvidenceError('separate-profile-required')
    check_profile_inputs(profile)
    for name in case_ids:
        check_slot(root, name, cases[name], pin['cases'][name])
    binary = shutil.which('codex')
    if binary is None:
        raise EvidenceError('codex-unavailable')
    # No ambient credentials, config overrides, or application settings. An
    # operator-supplied profile belongs to a separate evaluation environment.
    env = {
        'PATH': os.environ.get('PATH', os.defpath), 'HOME': str(profile),
        'CODEX_HOME': str(profile), 'CODEX_SQLITE_HOME': str(profile),
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
    }
    version = subprocess.run(
        [binary, '--version'], cwd=profile, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        check=True, timeout=10,
    ).stdout.decode().strip()
    if not version.startswith('codex-cli '):
        raise EvidenceError('unknown-codex-version')
    succeeded = True
    for name in case_ids:
        read_pin(root, pin_path, digest, cases)
        check_slot(root, name, cases[name], pin['cases'][name])
        check_profile_inputs(profile)
        capture(root, name, cases[name], settings, binary, profile, env, version)
        try:
            status, *_ = replay.replay_case(root, name, cases[name], pin['cases'][name], settings)
        except (OSError, ValueError, subprocess.SubprocessError):
            status = 'incomplete'
        succeeded &= status == 'needs-review'
    read_pin(root, pin_path, digest, cases)
    return 0 if succeeded else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    prep = sub.add_parser('prepare')
    launch = sub.add_parser('run')
    for command in (prep, launch):
        command.add_argument('root', type=Path)
        command.add_argument('--model', required=True)
        command.add_argument('--timeout', type=int)
    prep.add_argument('--source', type=Path, default=runner.ROOT)
    launch.add_argument('--profile', type=Path, required=True)
    launch.add_argument('--pin', type=Path, required=True)
    launch.add_argument('--pin-sha256', required=True)
    launch.add_argument('--cases', nargs='+', choices=replay.CASE_IDS)
    args = parser.parse_args()
    try:
        root = private(args.root)
        cases = replay.fixture_cases()
        if args.action == 'prepare':
            timeout = DEFAULT_TIMEOUT if args.timeout is None else args.timeout
            prepare(root, args.source, replay.codex_settings(args.model, timeout), cases)
            return 0
        selected = args.cases or list(cases)
        pin = private(args.pin)
        if (len(selected) != len(set(selected)) or pin.is_relative_to(root)
                or not replay.HEX_DIGEST.fullmatch(args.pin_sha256)):
            raise EvidenceError('invalid-run-selection-or-pin')
        return run(root, replay.safe_path(args.profile), pin, args.pin_sha256, selected, cases,
                   args.model, args.timeout)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        code = str(error) if isinstance(error, EvidenceError) else 'unavailable'
        parser.exit(1, f'{args.action} failed: {code}\n')


if __name__ == '__main__':
    raise SystemExit(main())
