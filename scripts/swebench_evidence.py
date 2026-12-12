"""Inspect a local SWE-bench snapshot or map exact Verified runs to eligible pairs."""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from scripts.model_effort_router import number, read_json, require, text, unique_object, validate


def runs(snapshot):
    data = json.loads(snapshot, object_pairs_hook=unique_object)
    verified, = [b for b in data["leaderboards"] if b["name"] == "Verified"]
    return [r for r in verified["results"] if r.get("agent") == "mini-SWE-agent"]


def build_task(mapping, snapshot):
    """Never infer a launch ID or reasoning setting from a display name."""
    require(mapping["scope"] == "task", "Verified is a task comparison")
    results = runs(snapshot)
    revision = hashlib.sha256(snapshot).hexdigest()
    candidates = []
    case_ids = None
    folders = set()
    for pair in mapping["candidates"]:
        folder = pair["folder"]
        require(text(folder) and folder not in folders, "duplicate or missing run")
        folders.add(folder)
        run, = [r for r in results if r.get("folder") == folder]
        version = run.get("mini-swe-agent_version")
        require(text(version) and text(run.get("date")) and not run.get("warning")
                and text(pair["model_display"]) and run.get("model_display") == pair["model_display"]
                and text(pair["effort"]) and run.get("reasoning_effort") == pair["effort"],
                "unverified mapping")
        cases = run["per_instance_details"]
        require(isinstance(cases, dict) and cases and all(
            isinstance(c, dict) and type(c.get("resolved")) is bool
            and number(c.get("cost")) and c["cost"] >= 0 for c in cases.values()
        ), "missing case evidence")
        if case_ids is None:
            case_ids = cases.keys()
        require(cases.keys() == case_ids, "different task sets")
        accepted = sum(c["resolved"] for c in cases.values())
        total = math.fsum(c["cost"] for c in cases.values())
        require(number(run.get("resolved")) and number(run.get("cost"))
                and math.isclose(run["resolved"], 100 * accepted / len(cases), abs_tol=0.005)
                and math.isclose(run["cost"], total, abs_tol=1e-6), "inconsistent totals")
        candidates.append({
            **pair, "scope": "task", "cohort": f"SWE-bench Verified mini-SWE-agent {version}",
            "source": "SWE-bench Verified", "revision": revision, "date": run["date"],
            "assigned": len(cases), "accepted": accepted, "total": run["cost"],
            "unit": "benchmark USD",
        })
    task = dict(mapping, candidates=candidates)
    validate(task)
    return task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--mapping", type=Path, help="Approved task and exact run bindings")
    args = parser.parse_args()
    try:
        snapshot = args.snapshot.read_bytes()
        if args.mapping:
            output = build_task(read_json(args.mapping), snapshot)
        else:
            fields = ("folder", "model_display", "reasoning_effort", "mini-swe-agent_version",
                      "date", "warning")
            output = [{k: row.get(k) for k in fields} for row in runs(snapshot)]
        print(json.dumps(output, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        sys.exit("Cannot import snapshot. Check the run bindings and matched case evidence.")


if __name__ == "__main__":
    main()
