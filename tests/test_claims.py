"""The README's headline numbers, recomputed from the committed plan and evidence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from slowest_link import checks, scoring
from slowest_link.cli import outcomes_for
from slowest_link.store import open_store

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.integration


def test_the_three_views_find_0_5_and_3_broken_promises() -> None:
    with open_store(ROOT / "plan", read_only=True) as conn:
        counts = {view: len(checks.inversions(conn, view)) for view in checks.VIEWS}
        chains = {view: len(checks.restore_chains(conn, view)) for view in checks.VIEWS}
    assert counts == {"plan": 0, "architecture": 5, "evidence": 3}
    assert chains == {"plan": 0, "architecture": 5, "evidence": 4}


def test_view_cart_breaks_its_promise_only_through_its_restore_chain() -> None:
    with open_store(ROOT / "plan", read_only=True) as conn:
        assert "View cart" not in {f.function for f in checks.inversions(conn, "evidence")}
        chain = {f.function: f for f in checks.restore_chains(conn, "evidence")}["View cart"]
    assert (chain.promise_min, chain.value_min) == (60, 90)


def test_every_observed_call_is_in_the_published_architecture_and_10_declared_calls_are_unseen() -> None:
    observed = json.loads((ROOT / "evidence" / "e0-observed-calls.json").read_text(encoding="utf-8"))
    assert (observed["traces"], observed["attributed"], len(observed["calls"])) == (1037, 1037, 24)
    with open_store(ROOT / "plan", read_only=True) as conn:
        assert checks.hidden_calls(conn) == []
        assert len(checks.unseen_calls(conn)) == 10


def test_the_stop_tests_score_as_the_readme_says() -> None:
    predictions = json.loads((ROOT / "evidence" / "predictions.json").read_text(encoding="utf-8"))
    by_test = {f["id"]: f["predicted"] for f in predictions["faults"]}
    with open_store(ROOT / "plan", read_only=True) as conn:
        outcomes, functions = outcomes_for(conn, ROOT / "evidence" / "e1e2")
    stops = [o for o in outcomes if o.kind == "stop"]
    got = {
        view: scoring.score(stops, {o.test: by_test[o.test][view] for o in stops}, functions).to_dict()
        for view in checks.VIEWS
    }
    assert (got["evidence"]["tp"], got["evidence"]["tp"] + got["evidence"]["fn"], got["evidence"]["fp"]) == (39, 40, 4)
    assert (got["architecture"]["tp"], got["architecture"]["fp"]) == (40, 91)
    assert (got["plan"]["tp"], got["plan"]["fp"]) == (25, 3)
    assert got["evidence"]["exact"] == 15 and len(stops) == 20


def test_the_predictions_name_the_vault_commit_they_came_from_and_cover_every_test() -> None:
    predictions = json.loads((ROOT / "evidence" / "predictions.json").read_text(encoding="utf-8"))
    tests = [
        json.loads(line)["test"]
        for line in (ROOT / "evidence" / "e1e2" / "timeline.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert predictions["vault_commit"] == "8211f9f"
    assert sorted(tests) == sorted(f["id"] for f in predictions["faults"])


def test_without_the_tests_corrections_the_plan_gives_the_frozen_predictions(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scores use the predictions frozen before the tests; since then the tests wrote three corrections into the
    plan (one needed call, two survivable calls). Taken out, the plan gives every frozen prediction back."""
    predictions = json.loads((ROOT / "evidence" / "predictions.json").read_text(encoding="utf-8"))
    frozen = {(f["id"], view): f["predicted"][view] for f in predictions["faults"] for view in checks.VIEWS}

    def predicted(conn: object) -> dict[tuple[str, str], list[str]]:
        reach = {view: checks.reach(conn, view) for view in checks.VIEWS}  # type: ignore[arg-type]
        return {
            (f["id"], view): sorted(fn for fn, deps in reach[view].items() if f["target"] in deps)
            for f in predictions["faults"]
            for view in checks.VIEWS
        }

    with open_store(ROOT / "plan", read_only=True) as conn:
        corrected = predicted(conn)
        # The evidence view as it stood before the tests: no `needed_by`, no `survives_without`.
        monkeypatch.setitem(
            checks.EDGE_FILTER,
            "evidence",
            "r.observed = true AND f.name IN coalesce(r.journeys, []) AND r.mode = 'sync'",
        )
        before = predicted(conn)
    assert len(frozen) == 102
    assert before == frozen
    changed = sorted(key for key in frozen if corrected[key] != frozen[key])
    assert len(changed) == 5 and {view for _, view in changed} == {"evidence"}


def test_the_tests_wrote_one_needed_call_and_two_survivable_calls_into_the_plan() -> None:
    with open_store(ROOT / "plan", read_only=True) as conn:
        needed = [
            dict(r)
            for r in conn.execute(
                "MATCH (a)-[r:CALLS]->(b) WHERE size(coalesce(r.needed_by, [])) > 0 RETURN a.name AS a, b.name AS b, r.needed_by AS f"
            )
        ]
        survived = [
            dict(r)
            for r in conn.execute(
                "MATCH (a)-[r:CALLS]->(b) WHERE size(coalesce(r.survives_without, [])) > 0 RETURN a.name AS a, b.name AS b ORDER BY a"
            )
        ]
    assert needed == [{"a": "checkout", "b": "kafka", "f": ["Place an order"]}]
    assert [(s["a"], s["b"]) for s in survived] == [("checkout", "email"), ("fraud-detection", "flagd")]


def test_the_recorded_agent_answers_grade_as_the_readme_says() -> None:
    import sys

    sys.path.insert(0, str(ROOT / "experiments"))
    import agent_eval

    questions = json.loads((ROOT / "evidence" / "agent-eval" / "questions.json").read_text(encoding="utf-8"))
    runs = [
        json.loads(line)
        for line in (ROOT / "evidence" / "agent-eval" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    summary = agent_eval.grade(questions, runs)
    assert (summary["plan"]["correct"], summary["plan"]["answers"]) == (19, 36)
    assert (summary["files"]["correct"], summary["files"]["answers"]) == (36, 36)
    assert (summary["tools"]["correct"], summary["tools"]["answers"]) == (31, 36)
    assert (
        summary["plan"]["median_seconds"],
        summary["files"]["median_seconds"],
        summary["tools"]["median_seconds"],
    ) == (
        79.2,
        38.8,
        11.2,
    )
    assert summary["tools"]["reminded"] == 1
    assert summary == json.loads((ROOT / "evidence" / "agent-eval" / "summary.json").read_text(encoding="utf-8"))


def test_plans_that_pass_todays_check_still_break_promises_through_the_measured_paths() -> None:
    import sys

    sys.path.insert(0, str(ROOT / "experiments"))
    import sensitivity

    recorded = json.loads((ROOT / "evidence" / "sensitivity.json").read_text(encoding="utf-8"))
    assert sensitivity.run() == recorded
    assert (recorded["draws"], recorded["plans_passing_todays_check"]) == (10_000, 10_000)
    assert recorded["with_a_slowest_link_past_a_promise"] == 9_020
    assert recorded["with_a_broken_promise_in_the_evidence_view"] == 9_992
    assert recorded["slowest_link_by_function"]["Place an order"] == 6_291


def test_checkout_confirmed_orders_while_kafka_was_down_and_the_ledger_received_only_the_earlier_ones() -> None:
    import gzip

    timeline = {
        t["test"]: t
        for t in map(
            json.loads, (ROOT / "evidence" / "e1e2" / "timeline.jsonl").read_text(encoding="utf-8").splitlines()
        )
    }
    test = timeline["stop:kafka"]
    with gzip.open(ROOT / "evidence" / "e1e2" / "probe.jsonl.gz", "rt", encoding="utf-8") as handle:
        probes = [json.loads(line) for line in handle]
    confirmed = [
        p["t"] - test["t_fault"]
        for p in probes
        if p["journey"] == "user_checkout_single" and p["ok"] and test["t_baseline"] <= p["t"] <= test["t_end"]
    ]
    assert (sum(t < 0 for t in confirmed), sum(t >= 0 for t in confirmed)) == (20, 24)
    assert 47 < max(confirmed) < 48 and test["not_recovered"] == ["user_checkout_single"]
    backoffice = [
        json.loads(line)
        for line in (ROOT / "evidence" / "e1e2" / "backoffice.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    kafka = next(b for b in backoffice if b["test"] == "stop:kafka")
    ledger = set(kafka["in_ledger"])
    before = {o["id"] for o in kafka["orders"] if o["t"] < test["t_fault"]}
    during = {o["id"] for o in kafka["orders"] if o["t"] >= test["t_fault"]}
    assert (len(before), len(during)) == (20, 24)
    assert ledger == before and not ledger & during  # every order confirmed while Kafka was down is missing
