"""The impact view: operation-level calls from traces, and which functions a fault takes down."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from slowest_link import impact
from slowest_link.cli import load_traces, main, parse_fault
from slowest_link.evidence import plan_maps
from slowest_link.impact import Fault
from slowest_link.operations import derive_operations, operation_name, tree_steps
from slowest_link.store import open_store, rows

ROOT = Path(__file__).resolve().parents[1]
VAULT = ROOT / "plan"


def span(sid: str, start: int, duration: int) -> dict[str, Any]:
    return {"spanID": sid, "startTime": start, "duration": duration}


def test_steps_add_up_in_sequence_and_share_in_parallel() -> None:
    spans = {
        "root": span("root", 0, 100),
        "a": span("a", 0, 10),
        "b": span("b", 20, 10),  # after a: a second step
        "c1": span("c1", 40, 10),
        "c2": span("c2", 42, 10),  # overlaps c1: same step
        "q1": span("q1", 41, 2),  # inside c1
        "q2": span("q2", 43, 2),  # inside c2
    }
    children = {"root": ["a", "b", "c1", "c2"], "c1": ["q1"], "c2": ["q2"]}
    assert tree_steps(spans, children, "root", {"a", "b"}) == 2
    assert tree_steps(spans, children, "root", {"c1", "c2"}) == 1
    # a query inside each of two parallel calls costs one step, not two
    assert tree_steps(spans, children, "root", {"q1", "q2"}) == 1
    assert tree_steps(spans, children, "root", {"a", "c1", "c2", "q1", "q2"}) == 3


@pytest.mark.parametrize(
    ("name", "tags", "kind", "expected"),
    [
        ("oteldemo.ProductCatalogService/GetProduct", {}, "server", "GetProduct"),
        ("POST /oteldemo.CartService/AddItem", {}, "server", "AddItem"),
        ("x", {"rpc.method": "oteldemo.CurrencyService/Convert"}, "server", "Convert"),
        ("flagd.evaluation.v2.Service/ResolveFloat", {}, "client", "ResolveFloat"),
        ("orders publish", {"messaging.system": "kafka"}, "producer", "produce"),
        ("astronomy-db", {"db.system.name": "postgresql"}, "client", "query"),
    ],
)
def test_operation_names(name: str, tags: dict[str, Any], kind: str, expected: str) -> None:
    assert operation_name({"operationName": name}, tags, kind) == expected


def test_the_vault_holds_the_operations_the_committed_traces_give() -> None:
    traces = load_traces(ROOT / "evidence" / "e0-traces")
    with open_store(VAULT, read_only=True) as conn:
        journey_to_function, consumer_function, components = plan_maps(conn)
        stored = {
            (r["j"], r["a"], r["b"], r["op"]): (r["calls"], r["steps"])
            for r in rows(
                conn,
                "MATCH (a)-[i:INVOKES]->(b) RETURN i.journey AS j, a.name AS a, b.name AS b, i.operation AS op, "
                "i.calls AS calls, i.steps AS steps",
            )
        }
    derived = derive_operations(traces, journey_to_function, consumer_function, components)
    assert {
        (i.journey, i.caller, i.callee, i.operation): (round(i.calls_per_attempt, 3), i.steps_p95) for i in derived
    } == stored


def test_every_call_handling_row_cites_the_code_or_a_test() -> None:
    with (ROOT / "sources" / "call-handling.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            assert row["on_error"] in ("fail", "continue")
            assert row["waits_for"] in ("reply", "write")
            assert ".go:" in row["evidence"] or ".cs:" in row["evidence"] or "test" in row["evidence"]


def down(*faults: Fault, window: float = 60.0) -> list[str]:
    with open_store(VAULT, read_only=True) as conn:
        return impact.down(conn, list(faults), window)


def test_a_slow_component_takes_down_only_the_functions_that_cross_the_bar() -> None:
    assert down(Fault("currency", "delay", delay_s=0.2)) == []
    assert down(Fault("currency", "delay", delay_s=0.8)) == ["Place an order"]
    assert down(Fault("cart", "delay", delay_s=0.11)) == ["Place an order"]


def test_a_caller_that_only_waits_for_the_write_is_not_slowed() -> None:
    assert down(Fault("kafka", "delay", delay_s=2.0)) == []


def test_a_frozen_dependency_with_a_fallback_still_costs_its_timeout() -> None:
    assert down(Fault("email", "stop")) == []
    assert down(Fault("email", "hang")) == ["Place an order"]


def test_a_frozen_consumer_delays_its_function_and_its_queue_keeps_the_orders() -> None:
    assert down(Fault("accounting", "hang", duration_s=150), window=150) == []
    assert down(Fault("accounting", "hang", duration_s=600), window=60) == ["Record orders in accounting"]


def test_a_fault_on_one_operation_reaches_only_its_callers() -> None:
    assert down(Fault("cart", "partial_hang", share=0.25, operations=("EmptyCart",))) == ["Place an order"]
    assert down(Fault("payment", "errors", share=0.1, operations=("Charge",))) == []
    assert down(Fault("payment", "errors", share=0.5, operations=("Charge",))) == ["Place an order"]


def test_a_stop_answers_as_the_evidence_view() -> None:
    from slowest_link import checks

    with open_store(VAULT, read_only=True) as conn:
        reach = checks.reach(conn, "evidence")
        for component in ("cart", "payment", "kafka", "astronomy-db", "email"):
            expected = sorted(f for f, deps in reach.items() if component in deps)
            assert impact.down(conn, [Fault(component, "stop")]) == expected


def test_repair_first_the_fault_that_takes_something_down() -> None:
    with open_store(VAULT, read_only=True) as conn:
        order = impact.restore_order(conn, [Fault("currency", "delay", delay_s=0.2), Fault("recommendation", "hang")])
    assert [r["fault"]["target"] for r in order] == ["recommendation", "currency"]
    assert order[1]["takes_down"] == []


def test_an_unknown_component_or_effect_is_refused() -> None:
    with pytest.raises(ValueError):
        Fault("cart", "melt")
    with open_store(VAULT, read_only=True) as conn, pytest.raises(KeyError):
        impact.predict(conn, [Fault("no-such-service", "hang")])


def test_the_cli_reads_faults_and_prints_the_view(capsys: pytest.CaptureFixture[str]) -> None:
    assert parse_fault("payment:errors:0.1:Charge") == Fault("payment", "errors", share=0.1, operations=("Charge",))
    assert main(["impact", "currency:delay:0.2", "recommendation:hang", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["down"] == ["Show recommendations"]
    assert [r["fault"]["target"] for r in out["repair_first"]] == ["recommendation", "currency"]
    assert main(["impact", "email:hang"]) == 0
    assert "DOWN  Place an order" in capsys.readouterr().out
    assert main(["impact", "nowhere:hang"]) == 2


def test_the_frozen_predictions_are_what_the_committed_plan_gives() -> None:
    frozen = json.loads((ROOT / "evidence" / "e3-predictions.json").read_text(encoding="utf-8"))
    tests = json.loads((ROOT / "experiments" / "e3_tests.json").read_text(encoding="utf-8"))["tests"]
    windows = {f"{t['id']}:{w['name']}": w for t in tests for w in t["windows"]}
    with open_store(VAULT, read_only=True) as conn:
        for w in frozen["windows"]:
            spec = windows[w["id"]]
            faults = [Fault.from_dict(f) for f in spec["faults"]]
            assert impact.down(conn, faults, float(spec["to"] - spec["from"])) == w["predicted"]["impact"]


def test_a_delay_past_the_callers_timeout_costs_the_timeout() -> None:
    with open_store(VAULT, read_only=True) as conn:
        order = impact.predict(conn, [Fault("email", "delay", delay_s=1.5)])["Place an order"]
    assert order.down and order.failure_rise == 0.0  # checkout gives up after 1 s and places the order anyway
    assert any("times out after 1 s" in r for r in order.reasons)


def test_errors_a_caller_ignores_do_not_travel_up() -> None:
    with open_store(VAULT, read_only=True) as conn:
        order = impact.predict(conn, [Fault("email", "errors", share=1.0)])["Place an order"]
        emptied = impact.predict(conn, [Fault("cart", "errors", share=1.0, operations=("EmptyCart",))])[
            "Place an order"
        ]
    assert not order.down and any("carries on" in r for r in order.reasons)
    assert not emptied.down  # checkout drops EmptyCart's error (main.go:381)


def test_a_partial_hang_behind_a_timeout_costs_the_timeout_on_the_slow_share() -> None:
    with open_store(VAULT, read_only=True) as conn:
        order = impact.predict(conn, [Fault("email", "partial_hang", share=0.5)])["Place an order"]
    assert order.down and order.p95_s is not None and order.p95_s > 1.0


def test_faults_round_trip_through_their_dict_form() -> None:
    for fault in (
        Fault("currency", "delay", delay_s=0.2),
        Fault("payment", "errors", share=0.1, operations=("Charge",)),
        Fault("cart", "partial_hang", share=0.25, operations=("EmptyCart",)),
        Fault("email", "hang", duration_s=90),
        Fault("kafka", "stop"),
    ):
        assert Fault.from_dict(fault.to_dict()) == fault


def test_a_consumer_trace_counts_its_own_journey() -> None:
    from slowest_link.operations import Invocation

    inv = Invocation(
        "consumer:accounting", "Record orders in accounting", "accounting", "astronomy-db", "query", "sync"
    )
    assert inv.steps_p95 == 0 and inv.calls_per_attempt == 0.0
    inv.attempts, inv.calls, inv.steps = 4, 4, [1, 1, 1, 1]
    assert inv.steps_p95 == 1 and inv.to_dict()["calls_per_attempt"] == 1.0


def test_import_operations_rebuilds_the_committed_edges_and_baselines(tmp_path: Path) -> None:
    import shutil

    copy = tmp_path / "plan"
    shutil.copytree(VAULT, copy, ignore=shutil.ignore_patterns("*.cypherlite.writer"))
    summary = tmp_path / "ops.json"
    assert main(["import-operations", "--vault", str(copy), "--date", "2026-11-14", "--summary", str(summary)]) == 0
    query = (
        "MATCH (a)-[i:INVOKES]->(b) RETURN i.journey AS j, a.name AS a, b.name AS b, i.operation AS op, i.calls AS c, "
        "i.steps AS s, i.timeout_s AS t, i.on_error AS e, i.waits_for AS w ORDER BY j, a, b, op"
    )
    baselines = "MATCH (f:Function) RETURN f.name AS f, f.baseline_p95_s AS p, f.measured_journey AS j ORDER BY f"
    with open_store(VAULT, read_only=True) as conn:
        committed = (rows(conn, query), rows(conn, baselines))
    with open_store(copy, read_only=True) as conn:
        rebuilt = (rows(conn, query), rows(conn, baselines))
    assert rebuilt == committed
    assert len(json.loads(summary.read_text(encoding="utf-8"))["invocations"]) == 70


def test_traces_without_spans_or_without_a_known_journey_are_skipped() -> None:
    assert operation_name({"operationName": "x"}, {"rpc.method": "Charge"}, "server") == "Charge"
    stray = {
        "traceID": "t",
        "processes": {"p1": {"serviceName": "frontend"}},
        "spans": [{"spanID": "a", "operationName": "not_a_journey", "processID": "p1", "startTime": 0, "duration": 1}],
    }
    assert (
        derive_operations([{"traceID": "e", "spans": []}, stray], {"user_index": "Browse the shop"}, {}, {"frontend"})
        == []
    )
