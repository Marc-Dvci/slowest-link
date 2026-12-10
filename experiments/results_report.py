"""Write docs/RESULTS.md from the committed evidence, so every number in it comes from a file in evidence/.

python experiments/results_report.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slowest_link import checks, impact  # noqa: E402
from slowest_link.report import minutes  # noqa: E402
from slowest_link.store import open_store  # noqa: E402

EVIDENCE = ROOT / "evidence"
VIEW = {"plan": "Plan", "architecture": "Architecture", "evidence": "Evidence"}


def load(name: str) -> Any:
    path = EVIDENCE / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def pct(x: float | None) -> str:
    return "-" if x is None else f"{round(100 * x)}%"


def score_table(views: dict[str, Any]) -> list[str]:
    lines = [
        "| View | Function outages predicted | False alarms | Precision | Recall | Tests exactly right |",
        "|---|---|---|---|---|---|",
    ]
    for view in checks.VIEWS:
        s = views[view]["score"]
        lines.append(
            f"| {VIEW[view]} | {s['tp']} of {s['tp'] + s['fn']} | {s['fp']} | {pct(s['precision'])} | "
            f"{pct(s['recall'])} | {s['exact']} of {s['tests']} |"
        )
    return lines


def outcome_table(results: dict[str, Any], predictions: dict[str, Any], kind: str) -> list[str]:
    by_id = {f["id"]: f for f in predictions["faults"]}
    head = "| Fault | Functions measured down | Plan | Architecture | Evidence |"
    lines = [head, "|---|---|---|---|---|"]
    for o in results["outcomes"]:
        if o["kind"] != kind:
            continue
        judged = [f for f in results["functions"] if f not in o["unjudged"]]
        measured = set(o["affected"])
        marks = []
        for view in checks.VIEWS:
            predicted = set(by_id[o["test"]]["predicted"][view]) & set(judged)
            wrong = (predicted ^ measured) & set(judged)
            marks.append("right" if not wrong else f"{len(wrong)} wrong")
        fault = o["test"].split(":", 1)[1]
        lines.append(f"| {fault} | {', '.join(sorted(measured)) or 'none'} | {' | '.join(marks)} |")
    return lines


def window(kind: str) -> str:
    """The fault windows of one kind of test, in seconds, as the timeline measured them."""
    path = EVIDENCE / "e1e2" / "timeline.jsonl"
    tests = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    spans = sorted({round(t["t_fault_end"] - t["t_fault"]) for t in tests if t["kind"] == kind})
    if not spans:
        return "a fixed window"
    return f"{spans[0]} seconds" if len(spans) == 1 else f"{spans[0]} to {spans[-1]} seconds"


def impact_on_stops(conn: Any, results: dict[str, Any]) -> dict[str, int]:
    """The impact view on the E1 stop tests, with today's plan: a stop answers as the evidence view does."""
    score = {"tp": 0, "fp": 0, "fn": 0, "exact": 0, "tests": 0}
    for o in results["outcomes"]:
        if o["kind"] != "stop":
            continue
        unjudged = set(o["unjudged"])
        predicted = set(impact.down(conn, [impact.Fault(o["target"], "stop")])) - unjudged
        measured = set(o["affected"]) - unjudged
        score["tp"] += len(predicted & measured)
        score["fp"] += len(predicted - measured)
        score["fn"] += len(measured - predicted)
        score["exact"] += predicted == measured
        score["tests"] += 1
    return score


def e3_section(e3: dict[str, Any], predictions: dict[str, Any], stops: dict[str, int] | None = None) -> list[str]:
    """Partial faults (E3): the evidence view against the impact view, window by window."""
    by_window = {w["id"]: w for w in predictions["windows"]}
    out = [
        "## Partial faults (E3)",
        "",
        f"Predictions of both views were committed before E3 ran (plan at {predictions['vault_commit']},",
        "[`evidence/e3-predictions.json`](../evidence/e3-predictions.json)). A window is one fault, or one phase of the",
        "restore-order tests; it is scored like an E1 or E2 test.",
        "",
        "| View | Function outages predicted | False alarms | Precision | Recall | Windows exactly right |",
        "|---|---|---|---|---|---|",
    ]
    for view, label in (("evidence", "Evidence (depends on)"), ("impact", "Impact (goes down)")):
        s = e3["views"][view]["score"]
        out.append(
            f"| {label} | {s['tp']} of {s['tp'] + s['fn']} | {s['fp']} | {pct(s['precision'])} | {pct(s['recall'])} | "
            f"{s['exact']} of {s['tests']} |"
        )
    if stops:
        out += [
            "",
            f"On a full stop the impact view gives the evidence view's answer. On the {stops['tests']} stop tests (E1), with "
            f"today's plan, it names {stops['tp']} of {stops['tp'] + stops['fn']} function outages with {stops['fp']} false "
            f"alarms, {stops['exact']} of {stops['tests']} tests exactly right. That is in sample: the plan's three "
            "corrections came from those tests.",
        ]
    out += ["", "| Window | Fault | Measured down | Evidence | Impact |", "|---|---|---|---|---|"]
    for o in e3["outcomes"]:
        w = by_window[o["test"]]
        judged = [f for f in e3["functions"] if f not in o["unjudged"]]
        cells = []
        for view in ("evidence", "impact"):
            predicted = set(w["predicted"][view])
            wrong = sum((f in predicted) != (f in o["affected"]) for f in judged)
            cells.append("right" if not wrong else f"{wrong} wrong")
        name = o["test"].replace(":fault", "")
        out.append(f"| {name} | {w['title']} | {', '.join(o['affected']) or 'none'} | {cells[0]} | {cells[1]} |")
    out += ["", "Downtime from the fault's start (seconds), for each function measured down:", ""]
    for test, row in e3["downtime_s"].items():
        down = {f for o in e3["outcomes"] if o["test"].split(":")[0] == test for f in o["affected"]}
        hit = {f: s for f, s in row.items() if f in down}
        out.append(f"- {test}: " + (", ".join(f"{f} {s:g}" for f, s in hit.items()) or "none"))
    for promise in e3.get("promises", []):
        out += [
            "",
            f"Promise ({promise['test']}): {promise['function']} within {promise['within_s']} s, {promise['clock']}. "
            f"{promise['orders_confirmed_while_frozen']} orders confirmed while accounting was frozen: "
            f"{promise['recorded']} recorded, {promise['lost']} lost, {promise['late']} late "
            f"(longest {promise['longest_s']} s).",
        ]
    out += [
        "",
        "Predicted and measured, for every function the impact view expected a fault to reach (95th-percentile latency "
        "in seconds; failed attempts in percentage points above the baseline):",
        "",
        "| Window | Function | Predicted | Predicted p95 | Measured p95, baseline then fault | Predicted rise in "
        "failures | Measured rise | Measured down |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in e3.get("calibration", []):
        pr, me = c["predicted"], c["measured"]
        if "baseline" not in me:
            continue
        rise = 100 * (me["fault"]["failure_rate"] - me["baseline"]["failure_rate"])
        out.append(
            f"| {c['window'].replace(':fault', '')} | {c['function']} | {pr['state']} | {pr['p95_s']:.3f} | "
            f"{me['baseline']['p95_s']:.3f} then {me['fault']['p95_s']:.3f} | {100 * pr['failure_rise']:.0f} | "
            f"{rise:.0f} | {'yes' if me['affected'] else 'no'} |"
        )
    out.append("")
    return out


def main() -> None:
    predictions = load("predictions.json")
    results = load("e1e2-results.json")
    observed = load("e0-observed-calls.json")
    agent = load("agent-eval/summary.json")
    with open_store(ROOT / "plan", read_only=True) as conn:
        found = {view: (checks.inversions(conn, view), checks.restore_chains(conn, view)) for view in checks.VIEWS}
        unseen = checks.unseen_calls(conn)
        hidden = checks.hidden_calls(conn)
        gaps = checks.plan_gaps(conn, "evidence")
        manual = checks.not_self_recovering(conn)

    out = ["# Results", "", "Every number on this page is computed from the files in [`evidence/`](../evidence/) and the plan",
           "vault by [`experiments/results_report.py`](../experiments/results_report.py).", ""]  # fmt: skip

    out += ["## Traces (E0)", ""]
    if observed:
        calls = observed["calls"]
        out += [
            f"- {observed['traces']} traces, {observed['attributed']} attributed to a function of the plan.",
            f"- {len(calls)} calls between components observed; {len(calls) - len(hidden)} of them are in the published "
            f"architecture and {len(hidden)} are not.",
            f"- {len(unseen)} declared calls appear in no trace: "
            + ", ".join(f"{u['source']} -> {u['target']}" for u in unseen)
            + ".",
            "",
        ]

    out += [
        "## Findings on the plan",
        "",
        "| View | Broken promises | Restore chains past the promise |",
        "|---|---|---|",
    ]
    for view in checks.VIEWS:
        inv, chains = found[view]
        out.append(
            f"| {VIEW[view]} | {len(inv)}: {', '.join(f.function for f in inv) or 'none'} | "
            f"{len(chains)}: {', '.join(f'{c.function} ({minutes(c.value_min)})' for c in chains) or 'none'} |"
        )
    out += ["", "Dependencies the plan's own list leaves out (evidence view):", ""]
    for g in gaps:
        out.append(
            f"- {g['function']}: " + ", ".join(f"{m['component']} ({minutes(m['recovery_min'])})" for m in g["missing"])
        )
    out.append("")

    if results and predictions:
        out += [
            "## Outage tests (E1 and E2)",
            "",
            "Predictions were committed before the tests ran. A pair is one fault and one function; back-office",
            "functions are left out of a test when no order was placed in its window. A function outage is a pair",
            "where the function went down. The scores use the predictions frozen at 9505baf, computed from the plan",
            "at 8211f9f. The corrections the tests wrote afterwards (one needed call, two survivable calls) change 5",
            "of the 102 predictions; tests/test_claims.py takes them out of today's plan and gets the frozen",
            "predictions back exactly.",
            "",
            f"### Stopping each component for {window('stop')} (E1)",
            "",
        ]
        out += score_table(results["views"]["stop"]) + [""]
        out += outcome_table(results, predictions, "stop") + [""]
        out += [f"### Turning on each failure flag for {window('flag')} (E2)", ""]
        out += score_table(results["views"]["flag"]) + [""]
        out += outcome_table(results, predictions, "flag") + [""]
        slow = [
            (o["target"], j, s)
            for o in results["outcomes"]
            if o["kind"] == "stop"
            for j, s in o["recovery_s"].items()
            if s is not None and o["journeys"].get(j, {}).get("affected")
        ]
        if slow:
            longest = max(slow, key=lambda x: x[2])
            out += [
                f"Measured recovery after a restart, over {len(slow)} affected journeys: longest "
                f"{longest[2]} s ({longest[1]} after {longest[0]}).",
                "",
            ]
        if manual:
            out += ["Stop tests that left a journey down until the services were restarted:", ""]
            out += [f"- {m['component']}: {', '.join(m['journeys'])}" for m in manual] + [""]

    e3 = load("e3-results.json")
    e3_predictions = load("e3-predictions.json")
    if e3 and e3_predictions:
        stops = None
        if results:
            with open_store(ROOT / "plan", read_only=True) as conn:
                stops = impact_on_stops(conn, results)
        out += e3_section(e3, e3_predictions, stops)

    if agent:
        out += [
            "## Agent evaluation",
            "",
            "| How the model answered | Correct | Median seconds | Output tokens per answer | Tool calls | Prompt tokens |",
            "|---|---|---|---|---|---|",
        ]
        labels = {
            "plan": "Reading the plan's own documents",
            "files": "Reading the Slowest Link vault's notes",
            "tools": "With the Slowest Link tools on Relate",
        }
        for mode, row in agent.items():
            out.append(
                f"| {labels[mode]} | {row['correct']} of {row['answers']} ({pct(row['share'])}) | "
                f"{row['median_seconds']} | {row['output_tokens_per_answer']:,} | {row['tool_calls']} | "
                f"{row['prompt_tokens']:,} |"
            )
        out.append("")

    (ROOT / "docs" / "RESULTS.md").write_text("\n".join(out), encoding="utf-8")
    print("wrote docs/RESULTS.md")


if __name__ == "__main__":
    main()
