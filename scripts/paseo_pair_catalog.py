"""Check new assignments against live Paseo models, efforts and quota windows."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from .paseo_builder_quota import WINDOWS, remaining
else:
    from paseo_builder_quota import WINDOWS, remaining


def release(name):
    match = re.fullmatch(r"(gpt|gemini)-(\d+(?:\.\d+)*)-([a-z]+)", name)
    if match:
        vendor, version, family = match.groups()
        return (vendor, family), tuple(map(int, version.split(".")))
    match = re.fullmatch(r"claude-([a-z]+)-(\d+(?:-\d+)?)", name)
    if match:
        family, version = match.groups()
        return ("claude", family), tuple(map(int, version.split("-")))
    return None


def latest(floor, models):
    """Resolve the family before filtering on effort or quota. Never backfill."""
    launcher, name = floor.split("/")
    family, minimum = release(name)
    versions = {}
    for row in models:
        parsed = release(row["id"])
        if parsed and parsed[0] == family and parsed[1] >= minimum:
            versions.setdefault(parsed[1], []).append(row)
    if not versions:
        return None
    newest = versions[max(versions)]
    if len(newest) != 1:
        return None
    efforts = newest[0].get("thinkingOptionIds")
    if not isinstance(efforts, list) or not efforts or not all(
            isinstance(e, str) and re.fullmatch(r"[a-z0-9_-]+", e) for e in efforts):
        return None
    return launcher + "/" + newest[0]["id"], efforts


def headroom(model, usage):
    launcher, name = model.split("/")
    (vendor, family), version = release(name)
    if launcher == "claude" and vendor == "claude":
        suffix = "[-_]".join(map(str, version))
        pattern = rf"five_hour|weekly|weekly_(?:model_)?(?:claude[-_])?{family}(?:[-_]{suffix})?"
    elif launcher == "codex" and vendor == "gpt":
        pattern = WINDOWS["sol"][1]
    elif launcher == "antigravity" and vendor in ("claude", "gemini"):
        pattern = ("3p" if vendor == "claude" else "gemini") + r"-(?:weekly|5h)"
    else:
        raise ValueError("Unknown quota source")
    return remaining(usage, launcher, pattern)


def paseo(*args):
    env = os.environ.copy()
    env.pop("TYPESAFE_API_KEY", None)
    try:
        out = subprocess.run(["paseo", *args, "--json"], env=env, check=True,
                             capture_output=True, text=True, timeout=60)
        rows = json.loads(out.stdout)
        if not isinstance(rows, list):
            raise ValueError("Invalid Paseo response")
        return rows
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Cannot refresh Paseo") from exc


def inventory(config, review=False, launchers=None, *, audit=False):
    entries = config["workers"] + (config.get("reviewOnly", []) if review else [])
    usage = paseo("usage", "ls", "--refresh")
    models = {}
    for i, entry in enumerate(entries):
        floor = entry["model"]
        launcher = floor.split("/")[0]
        if launchers is not None and launcher not in launchers:
            continue
        if launcher not in models:
            models[launcher] = paseo("provider", "models", launcher)
        result = latest(floor, models[launcher])
        if not result and not audit:
            continue
        model, efforts = result or (floor, [])
        row = dict(model=model, efforts=efforts, modeCeiling=entry.get("modeCeiling"),
                   remainingPct=headroom(model, usage) if result else None)
        if audit:
            row.update(reviewOnly=i >= len(config["workers"]),
                       explicitBuilderOnly=entry.get("explicitBuilderOnly", False))
        yield row


def snapshot(config):
    return list(inventory(config, review=True, audit=True))


def mode_allowed(row):
    mode = "bypassPermissions" if row["model"].startswith("claude/") else "full-access"
    return row.get("modeCeiling") == mode


def groups(rows, pairs, reserve=0):
    """Intersect an ordered local policy with a fresh, role-specific inventory."""
    if type(reserve) not in (int, float) or not 0 <= reserve <= 100:
        raise ValueError("Invalid quota reserve")
    available = {}
    for row in rows:
        name = row["model"]
        if name in available:
            raise ValueError("Ambiguous catalog entry")
        available[name] = row
    chosen = []
    for pair in pairs:
        name = pair["model"]
        row = available.get(name)
        if not row or not mode_allowed(row) or pair["effort"] not in row["efforts"]:
            continue
        pct = row.get("remainingPct")
        if type(pct) in (int, float) and 0 < pct <= 100 and pct >= reserve:
            chosen.append(dict(pair, remainingPct=pct, supported_efforts=row["efforts"]))
    return chosen


def validate(config, task):
    if task.get("strategy") == "grouped-v1":
        from scripts.assignment_pool import check
        check(config, task)
        return
    requested = {(r["model"], r["effort"]) for r in task["candidates"]}
    launchers = {model.split("/")[0] for model, _ in requested}
    rows = inventory(config, task["kind"] in ("review", "design-review"), launchers)
    available = {(r["model"], e) for r in rows if (r["remainingPct"] or 0) > 0 for e in r["efforts"]}
    if not requested or requested - available:
        raise ValueError("Refresh candidates and quota before routing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--review", action="store_true", help="Include review-only families")
    args = parser.parse_args()
    try:
        print(json.dumps(list(inventory(json.loads(args.config.read_bytes()), args.review))))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        sys.exit(f"Cannot resolve Paseo catalog ({type(exc).__name__})")
