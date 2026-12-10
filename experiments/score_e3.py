"""Score E3 against the predictions frozen before it ran.

    python experiments/score_e3.py --run evidence/e3/run2 evidence/e3/run3 --out evidence/e3-results.json

Each scored window is judged like an E1 or E2 test (`slowest_link/scoring.py`), then compared with the evidence view's
and the impact view's frozen predictions. Also measured, as `PROTOCOL.md` (E3) fixes them: each function's downtime
from the fault's start, and, for the frozen accounting service, how late each order reached the ledger counted from
its confirmation.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slowest_link import scoring  # noqa: E402
from slowest_link.cli import PROBED  # noqa: E402
from slowest_link.evidence import plan_maps  # noqa: E402
from slowest_link.store import open_store  # noqa: E402

VIEWS = ("evidence", "impact")
RECOVERED_RUN = 5


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists() and path.with_suffix(path.suffix + ".gz").exists():
        path = path.with_suffix(path.suffix + ".gz")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def downtime(
    records: list[dict[str, Any]], journey: str, t_fault: float, t_end: float, base_p95: float | None
) -> float:
    """Seconds from the fault's start until the journey's first 5 good attempts in a row after its last bad one."""
    limit = max(scoring.LATENCY_FLOOR_S, scoring.LATENCY_FACTOR * (base_p95 or 0.0))
    attempts = sorted((r for r in records if r["journey"] == journey and r["t"] >= t_fault), key=lambda r: r["t"])
    window = [r for r in attempts if r["t"] < t_end]
    bad = [r for r in window if not r["ok"] or float(r["latency_s"]) > limit]
    if not bad:
        return 0.0
    last_bad = bad[-1]["t"]
    run: list[dict[str, Any]] = []
    for r in attempts:
        if r["t"] <= last_bad:
            continue
        good = r["ok"] and float(r["latency_s"]) <= limit
        run = run + [r] if good else []
        if len(run) == RECOVERED_RUN:
            return round(float(run[0]["t"]) - t_fault, 1)
    return round(t_end - t_fault, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", dest="run_dirs", type=Path, nargs="+", default=[ROOT / "evidence" / "e3"])
    ap.add_argument("--predictions", type=Path, default=ROOT / "evidence" / "e3-predictions.json")
    ap.add_argument("--vault", type=Path, default=ROOT / "plan")
    ap.add_argument("--out", type=Path, default=ROOT / "evidence" / "e3-results.json")
    a = ap.parse_args()
    predictions = json.loads(a.predictions.read_text(encoding="utf-8"))
    by_window = {w["id"]: w for w in predictions["windows"]}
    # Sessions that each hold some of the tests (PROTOCOL.md, "How E3 ran") are read together.
    records: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    backoffice: dict[str, Any] = {}
    ledger: dict[str, Any] = {}
    for run_dir in a.run_dirs:
        records += read_jsonl(run_dir / "probe.jsonl")
        timeline += read_jsonl(run_dir / "timeline.jsonl")
        backoffice |= {row["test"]: row for row in read_jsonl(run_dir / "backoffice.jsonl")}
        if (run_dir / "ledger.jsonl").exists():
            ledger |= {row["test"]: row for row in read_jsonl(run_dir / "ledger.jsonl")}
    timeline.sort(key=lambda t: t["id"])

    with open_store(a.vault, read_only=True) as conn:
        journey_to_function, consumer_function, _ = plan_maps(conn)
    journeys = {j: f for j, f in journey_to_function.items() if j in PROBED}
    office = {"ledger": consumer_function["accounting"], "fraud": consumer_function["fraud-detection"]}
    functions = sorted(set(journeys.values()) | set(office.values()))

    outcomes: list[scoring.TestOutcome] = []
    downtimes: dict[str, dict[str, float]] = {}
    for test in timeline:
        for w in test["windows"]:
            outcomes.append(scoring.outcome(w, records, backoffice.get(test["id"]), journeys, office))
        base = {
            j: scoring.window(records, j, float(test["t_baseline"]), float(test["t_fault"])).p95_s for j in journeys
        }
        downtimes[test["id"]] = {
            journeys[j]: downtime(records, j, float(test["t_fault"]), float(test["t_end"]), base[j]) for j in journeys
        }

    result: dict[str, Any] = {
        "functions": functions,
        "predictions_commit": predictions.get("vault_commit"),
        "views": {},
        "by_class": {},
        "outcomes": [o.to_dict() for o in outcomes],
        "downtime_s": downtimes,
    }
    for view in VIEWS:
        predicted = {o.test: by_window[o.test]["predicted"][view] for o in outcomes}
        result["views"][view] = {
            "score": scoring.score(outcomes, predicted, functions).to_dict(),
            "errors": scoring.errors(outcomes, predicted, functions),
        }
        for cls in sorted({by_window[o.test]["class"] for o in outcomes}):
            chosen = [o for o in outcomes if by_window[o.test]["class"] == cls]
            result["by_class"].setdefault(cls, {})[view] = scoring.score(chosen, predicted, functions).to_dict()

    # Predicted against measured, per window and function the impact view expected something of.
    calibration = []
    for o in outcomes:
        for fn, detail in by_window[o.test]["impact_detail"].items():
            journey = next((j for j, f in journeys.items() if f == fn), None)
            measured = o.journeys.get(journey) if journey else o.backoffice.get(fn)
            calibration.append({"window": o.test, "function": fn, "predicted": detail, "measured": measured})
    result["calibration"] = calibration

    # The promise with a clock: each order's delay from its confirmation to its first sight in the ledger.
    promises = []
    for promise in predictions.get("promises", []):
        test = next((t for t in timeline if t["id"] == promise["test"]), {})
        if not test:
            continue
        seen = ledger.get(promise["test"], {}).get("first_seen", {})
        t_fault = float(test["t_fault"])
        t_thaw = t_fault + float(promise["frozen_s"])
        orders = [
            {"id": r["order_id"], "confirmed": round(r["t"] + float(r["latency_s"]), 2)}
            for r in records
            if r["journey"] == "user_checkout_single" and r.get("order_id") and t_fault <= r["t"] < t_thaw
        ]
        for order in orders:
            first = seen.get(order["id"])
            order["in_ledger_after_s"] = None if first is None else round(first - order["confirmed"], 1)
        delays = [o["in_ledger_after_s"] for o in orders if o["in_ledger_after_s"] is not None]
        late = [o for o in orders if o["in_ledger_after_s"] is None or o["in_ledger_after_s"] > promise["within_s"]]
        promises.append(
            {
                **promise,
                "orders_confirmed_while_frozen": len(orders),
                "recorded": len(delays),
                "lost": len(orders) - len(delays),
                "late": len(late),
                "late_share": round(len(late) / len(orders), 3) if orders else None,
                "longest_s": max(delays) if delays else None,
                "orders": orders,
            }
        )
    result["promises"] = promises
    a.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for view in VIEWS:
        s = result["views"][view]["score"]
        print(f"{view:9s} tp {s['tp']} fp {s['fp']} fn {s['fn']} precision {s['precision']} recall {s['recall']} "
              f"exact {s['exact']}/{s['tests']}")  # fmt: skip


if __name__ == "__main__":
    main()
