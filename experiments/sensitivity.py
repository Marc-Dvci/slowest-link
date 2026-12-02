"""Does the plan's blind spot depend on the recovery times and promises this plan happens to hold?

    python experiments/sensitivity.py

The dependency paths are the measured ones (the evidence view of plan/: each function's own traces, minus what the
outage tests proved survivable). The numbers are drawn at random, 10,000 times, from the tiers continuity plans use:

- each function's promise from 1 h, 2 h, 4 h, 8 h and 24 h;
- each component's recovery time from 15 min, 30 min, 1 h, 2 h, 4 h, 8 h and 24 h, but never longer than the promise
  of any function that lists it, so that every drawn plan passes today's check (each listed component, one at a time,
  recovers within the promise).

For each drawn plan, two checks in the evidence view: a promise is broken by its slowest link when one component the
function depends on recovers slower than the promise, and by its restore chain when the recovery times added up along
one dependency path exceed it (a chain includes its slowest link, so the second check finds at least as many).
Writes evidence/sensitivity.json.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slowest_link import checks  # noqa: E402
from slowest_link.store import open_store, rows  # noqa: E402

DRAWS, SEED = 10_000, 2026
PROMISE_TIERS = [60, 120, 240, 480, 1440]
RECOVERY_TIERS = [15, 30, 60, 120, 240, 480, 1440]


def structure() -> tuple[dict[str, list[list[str]]], dict[str, list[str]], list[str]]:
    """Each function's dependency paths in the evidence view, each function's own list, and every component."""
    with open_store(ROOT / "plan", read_only=True) as conn:
        paths: dict[str, list[list[str]]] = {}
        for r in rows(conn, checks._paths("evidence") + "RETURN f.name AS function, names"):  # noqa: SLF001
            paths.setdefault(r["function"], []).append(list(r["names"]))
        lists = {
            r["function"]: sorted(r["components"])
            for r in rows(
                conn,
                "MATCH (f:Function) OPTIONAL MATCH (f)-[:USES]->(d) "
                "RETURN f.name AS function, collect(d.name) AS components",
            )  # fmt: skip
        }
        components = sorted(
            r["name"] for r in rows(conn, "MATCH (c) WHERE c.recovery_min IS NOT NULL RETURN c.name AS name")
        )
    for function in lists:
        paths.setdefault(function, [])
    return paths, lists, components


def draw(
    rng: random.Random, lists: dict[str, list[str]], components: list[str]
) -> tuple[dict[str, int], dict[str, int]]:
    """A random plan that passes the one-at-a-time check: promises, then recovery times within them."""
    promise = {f: rng.choice(PROMISE_TIERS) for f in sorted(lists)}
    cap = {c: 1440 for c in components}
    for function, listed in lists.items():
        for c in listed:
            cap[c] = min(cap[c], promise[function])
    recovery = {c: rng.choice([t for t in RECOVERY_TIERS if t <= cap[c]]) for c in components}
    return promise, recovery


def run(draws: int = DRAWS, seed: int = SEED) -> dict[str, Any]:
    paths, lists, components = structure()
    rng = random.Random(seed)
    any_broken = any_slowest = 0
    broken_by_function = {f: 0 for f in sorted(lists)}
    slowest_by_function = {f: 0 for f in sorted(lists)}
    for _ in range(draws):
        promise, recovery = draw(rng, lists, components)
        assert all(recovery[c] <= promise[f] for f, listed in lists.items() for c in listed)  # passes today's check
        broken = [f for f, ps in paths.items() if ps and max(sum(recovery[n] for n in p) for p in ps) > promise[f]]
        slowest = [f for f, ps in paths.items() if ps and max(recovery[n] for p in ps for n in p) > promise[f]]
        any_broken += bool(broken)
        any_slowest += bool(slowest)
        for f in broken:
            broken_by_function[f] += 1
        for f in slowest:
            slowest_by_function[f] += 1
    return {
        "draws": draws,
        "seed": seed,
        "promise_tiers_min": PROMISE_TIERS,
        "recovery_tiers_min": RECOVERY_TIERS,
        "plans_passing_todays_check": draws,
        "with_a_slowest_link_past_a_promise": any_slowest,
        "with_a_broken_promise_in_the_evidence_view": any_broken,
        "slowest_link_by_function": slowest_by_function,
        "broken_by_function": broken_by_function,
    }


def main() -> None:
    result = run()
    out = ROOT / "evidence" / "sensitivity.json"
    out.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    n, k = result["draws"], result["with_a_slowest_link_past_a_promise"]
    print(
        f"of {n} plans that pass today's check, {k} ({k / n:.1%}) have a slowest link past a promise and "
        f"{result['with_a_broken_promise_in_the_evidence_view']} break a promise counting restore chains"
    )
    for function, b in sorted(result["broken_by_function"].items(), key=lambda x: -x[1]):
        print(f"  {function}: slowest link {result['slowest_link_by_function'][function]}, restore chain {b}")


if __name__ == "__main__":
    main()
