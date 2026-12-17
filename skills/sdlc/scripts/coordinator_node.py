"""Run one planner or researcher node from the coordinator's live session.

Repository module only. The trusted host calls run_node and owns dispatch, metering and the
guard's source facts. The offline decision stays in route_assignment.coordinator_decision.
"""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from scripts import assignment_pool
from . import model_effort_router as router, route_assignment as route

require = router.require
STAGE_KINDS = {'investigation': 'investigation', 'spec': 'plan', 'design': 'plan', 'plan': 'plan'}
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
LIVE_STATUS = ('running', 'idle')
INSPECT_SECONDS = 30
# Only this gap may delegate under a guard: group 4 over floor 1.
GUARDED_GAP = 3


class NotDispatched(Exception):
    """Raised by a delegate callback that could not start a worker. No attempt is recorded."""


@dataclasses.dataclass(frozen=True)
class Guard:
    """Expected ordered (value, source_label) pairs from the original input, bound to one route file."""
    route_sha256: str
    pairs: tuple


def check_guard(guard, digest):
    require(type(guard) is Guard, 'Invalid guard')
    require(isinstance(guard.route_sha256, str) and re.fullmatch(r'[0-9a-f]{64}', guard.route_sha256),
            'Invalid guard')
    pairs = guard.pairs
    require(type(pairs) is tuple and pairs and all(
        type(pair) is tuple and len(pair) == 2 and all(type(v) is str and v.strip() for v in pair)
        for pair in pairs), 'Invalid guard')
    require(guard.route_sha256 == digest, 'Guard bound to another route')


def session(agent_id):
    """The session's current launcher/model and effort from one bounded paseo inspect."""
    env = dict(os.environ)
    env.pop('TYPESAFE_API_KEY', None)
    try:
        done = subprocess.run(['paseo', 'inspect', agent_id, '--json'], env=env, capture_output=True,
                              text=True, timeout=INSPECT_SECONDS)
        data = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        data = None
    require(isinstance(data, dict), 'Cannot read the coordinator session')
    require(data.get('Id') == agent_id and data.get('Status') in LIVE_STATUS, 'Coordinator session not live')
    launcher, name, effort = data.get('Provider'), data.get('Model'), data.get('Thinking')
    require(all(isinstance(v, str) and v and '/' not in v for v in (launcher, name)),
            'Invalid coordinator model')
    model = f'{launcher}/{name}'
    route.provider(model)
    require(effort in assignment_pool.EFFORTS, 'Invalid coordinator effort')
    return model, effort


def answer(output):
    return output if isinstance(output, str) and output.strip() else None


def verified(output, guard):
    """The answer is exactly the guard's ordered pairs as a JSON array of two-string arrays."""
    try:
        return json.loads(output) == [list(pair) for pair in guard.pairs]
    except (TypeError, ValueError, RecursionError):
        return False


def call(callback, *args):
    try:
        return answer(callback(*args))
    except Exception:
        return None


def result(action, output, reason, attempts):
    return dict(action=action, output=output, reason=reason, attempts=attempts)


def hold(reason, attempts):
    return result('hold', None, reason, attempts)


def decide(route_path, kind, agent_id, guard):
    """Read the route bytes once, bind the guard to them, then decide from the live session."""
    data = Path(route_path).read_bytes()
    if guard is not None:
        check_guard(guard, hashlib.sha256(data).hexdigest())
    record = json.loads(data, object_pairs_hook=router.unique_object)
    task = record.get('task') if isinstance(record, dict) else None
    require(isinstance(task, dict) and task.get('kind') == kind, 'Route kind does not match the stage')
    return route.coordinator_decision(record, *session(agent_id))


def run_node(route_path, stage, agent_id, direct, delegate, *, guard=None):
    """Fill, delegate or hold one planner or researcher node.

    direct() and delegate(recommendation) return the answer text. delegate may be None, or raise
    NotDispatched, when no worker can start. Invalid inputs raise ValueError before any callback.
    A missing answer or a callback error holds, except that a rejected guarded handoff gets one
    direct recovery. Returns action (final outcome), output (text or None), reason and attempts.
    """
    require(isinstance(stage, str) and stage in STAGE_KINDS, 'Not a planner or researcher stage')
    require(isinstance(agent_id, str) and UUID.fullmatch(agent_id), 'Pass the full session UUID')
    require(callable(direct) and (delegate is None or callable(delegate)), 'Invalid callback')
    try:
        decision = decide(route_path, STAGE_KINDS[stage], agent_id, guard)
    except (OSError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise ValueError(type(exc).__name__) from exc
    action, recommendation = decision['action'], decision['recommendation']
    tier, floor = decision['coordinator_tier'], decision['floor']
    guarded = guard is not None and tier is not None and tier - floor == GUARDED_GAP
    if action == 'hold':
        return hold('No recommendation for a higher group', [])
    if action == 'direct' and not guarded:
        output = call(direct)
        return result('direct', output, 'Coordinator group meets the floor', ['direct']) if output \
            else hold('Direct attempt returned no answer', ['direct'])
    if recommendation is None or delegate is None:
        return hold('Delegation could not be dispatched', [])
    try:
        output = answer(delegate(dict(recommendation)))
    except NotDispatched:
        return hold('Delegation could not be dispatched', [])
    except Exception:
        output = None
    if not guarded:
        return result('delegate', output, 'Delegated to the recommended pair', ['delegate']) if output \
            else hold('Delegated attempt returned no answer', ['delegate'])
    if verified(output, guard):
        return result('delegate', output, 'Guarded return matched every pair', ['delegate'])
    output = call(direct)
    if verified(output, guard):
        return result('direct', output, 'Guarded return rejected, direct recovery matched', ['delegate', 'direct'])
    return hold('Guarded return and direct recovery rejected', ['delegate', 'direct'])
