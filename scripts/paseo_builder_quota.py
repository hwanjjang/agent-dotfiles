"""Choose a new Paseo builder from fresh account quota windows on the local host."""

import argparse
import json
import re
import subprocess
import sys

# Insertion order breaks ties. Each pattern matches windows for this workload.
WINDOWS = {
    "opus": ("claude", r"five_hour|weekly|weekly_(?:model_)?opus(?:_5_5)?"),
    "sol": ("codex", r"five_hour|weekly|unknown_primary|unknown_secondary|daily|monthly"),
    "neon": ("antigravity", r"gemini-(?:weekly|5h)"),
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
    args = parser.parse_args()
    try:
        result = subprocess.run(["paseo", "usage", "ls", "--refresh", "--json"],
                                capture_output=True, text=True, check=True, timeout=60)
        decision = select(json.loads(result.stdout), args.exclude)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Unable to read current Paseo usage ({type(exc).__name__})")
    print(json.dumps(decision))
    return 0 if decision["builder"] else 1


if __name__ == "__main__":
    sys.exit(main())
