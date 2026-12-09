"""Freeze the E3 predictions of the evidence view and the impact view, before any E3 test runs.

    python experiments/e3_predict.py --out evidence/e3-predictions.json

For every scored window of `e3_tests.json`: the functions the evidence view reaches (any fault on a component it
depends on), and the functions the impact view expects to go down, with its expected failure rise and latency. For the
restore-order tests: each view's order. For the frozen-consumer test with a promise: the orders expected to be late.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slowest_link import checks, impact, whatif  # noqa: E402
from slowest_link.store import open_store  # noqa: E402


def notice(faults: list[dict[str, Any]]) -> str:
    """The outage notice a team would write for these faults (the what-if reads it)."""
    words = {
        "delay": "is slow",
        "hang": "is not responding",
        "errors": "returns errors",
        "partial_hang": "is not responding to some calls",
        "stop": "is down",
    }
    return " and ".join(f"{f['target']} {words[f['effect']]}" for f in faults)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", type=Path, default=ROOT / "plan")
    ap.add_argument("--tests", type=Path, default=ROOT / "experiments" / "e3_tests.json")
    ap.add_argument("--out", type=Path, default=ROOT / "evidence" / "e3-predictions.json")
    a = ap.parse_args()
    tests = json.loads(a.tests.read_text(encoding="utf-8"))["tests"]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout
    out: dict[str, Any] = {"vault_commit": commit.strip(), "windows": [], "restore_order": [], "promises": []}
    with open_store(a.vault, read_only=True) as conn:
        reach = checks.reach(conn, "evidence")
        out["functions"] = sorted(reach)
        for test in tests:
            for w in test["windows"]:
                faults = [impact.Fault.from_dict(f) for f in w["faults"]]
                length = float(w["to"] - w["from"])
                predicted = impact.predict(conn, faults, window_s=length)
                targets = {f.target for f in faults}
                out["windows"].append(
                    {
                        "id": f"{test['id']}:{w['name']}",
                        "test": test["id"],
                        "class": test["class"],
                        "title": test["title"],
                        "window": w["name"],
                        "faults": [f.to_dict() for f in faults],
                        "predicted": {
                            "evidence": sorted(fn for fn, deps in reach.items() if deps & targets),
                            "impact": sorted(fn for fn, i in predicted.items() if i.down),
                        },
                        "impact_detail": {fn: i.to_dict() for fn, i in predicted.items() if i.state != "unreached"},
                    }
                )
            if test["class"] == "restore order":
                both = test["windows"][0]["faults"]
                text = notice(both)
                current = whatif.what_if(conn, text, view="evidence")
                ranked = impact.restore_order(conn, [impact.Fault.from_dict(f) for f in both])
                out["restore_order"].append(
                    {
                        "test": test["id"],
                        "notice": text,
                        "evidence_view": {
                            "components": current.restore_order[: len(current.components)],
                            "affected": [r["function"] for r in current.affected],
                        },
                        "impact_view": ranked,
                    }
                )
            if test.get("promise"):
                promise = test["promise"]
                freeze = next(f for f in test["windows"][0]["faults"] if f["effect"] == "hang")
                length = float(freeze["duration_s"])
                late = max(0.0, length - float(promise["within_s"]))
                out["promises"].append(
                    {
                        "test": test["id"],
                        **promise,
                        "frozen_s": length,
                        "predicted": {
                            "late": f"orders confirmed in the first {late:.0f} s of the freeze",
                            "late_share_of_freeze_orders": round(late / length, 3),
                            "lost": 0,
                        },
                    }
                )
    a.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"{len(out['windows'])} windows -> {a.out}")


if __name__ == "__main__":
    main()
