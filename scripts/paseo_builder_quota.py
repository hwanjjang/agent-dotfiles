"""Choose a new Paseo builder from fresh account quota windows on the local host."""

import argparse
import json
import re
import subprocess
import sys

# Insertion order breaks ties. Each pattern matches windows for this workload.
WINDOWS = {
    "sonnet": ("claude", r"five_hour|weekly|weekly_(?:model_)?(?:claude[-_])?sonnet(?:[-_]5[-_][56])?"),
    "agy-sonnet": ("antigravity", r"3p-(?:weekly|5h)"),
    "sol": ("codex", r"five_hour|weekly|unknown_primary|unknown_secondary|daily|monthly|[0-9]+s|individual_limit"),
    "neon": ("antigravity", r"gemini-(?:weekly|5h)"),
    "opus": ("claude", r"five_hour|weekly|weekly_(?:model_)?(?:claude[-_])?opus(?:[-_]5[-_][56])?"),
}


def remaining(rows, provider, pattern):
    accounts = [row for row in rows if row["sourceId"] == provider
                and row.get("defaultEnabled") is not False]
    if len(accounts) != 1:
        return None
    report = accounts[0]["report"]
    if report.get("status") != "available":
        return None
    values = [w.get("remainingPct") for w in report.get("windows", [])
              if re.fullmatch(pattern, w["id"])]
    if any(type(v) in (int, float) and v == 0 for v in values):
        return 0
    if not values or any(type(v) not in (float, int) or not 0 <= v <= 100 for v in values):
        return None
    return min(values)


def select(rows, excluded=()):
    scores = {key: remaining(rows, provider, pattern)
              for key, (provider, pattern) in WINDOWS.items() if key not in excluded}
    measured = [key for key, score in scores.items() if score is not None and score > 0]
    if measured:
        builder = max(measured, key=scores.get)
        reason = "largest measured headroom"
    elif "neon" in scores and scores["neon"] is None:
        builder, reason = "neon", "Neon quota unknown"
    else:
        builder, reason = None, "no eligible builder with headroom"
    return {"builder": builder, "reason": reason, "remainingPct": scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exclude", choices=WINDOWS, action="append", default=[])
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--home", help="Paseo daemon home on this machine")
    target.add_argument("--host", help="Paseo daemon endpoint")
    args = parser.parse_args()
    command = ["paseo", "usage", "ls", "--refresh", "--json"]
    if args.home:
        command.extend(["--home", args.home])
    elif args.host:
        command.extend(["--host", args.host])
    try:
        result = subprocess.run(command,
                                capture_output=True, text=True, check=True, timeout=60)
        decision = select(json.loads(result.stdout), args.exclude)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Unable to read current Paseo usage ({type(exc).__name__})")
    print(json.dumps(decision))
    return 0 if decision["builder"] else 1


if __name__ == "__main__":
    sys.exit(main())
