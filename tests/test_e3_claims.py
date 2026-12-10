"""The E3 figures the README quotes, recomputed from the committed evidence and the frozen predictions."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNS = ["evidence/e3/tests-01-09", "evidence/e3/tests-13-14", "evidence/e3/tests-10-12"]
# The digest committed at 673e339 before the first E3 test and anchored in Bitcoin block 979483
# (evidence/e3-predictions.json.ots).
STAMPED_SHA256 = "32cf2aaf3789b0f876e9e3ceee40020cb414f619dfd62046adc35a0fee637122"


@pytest.fixture(scope="module")
def results(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("e3") / "results.json"
    subprocess.run(
        [sys.executable, "experiments/score_e3.py", "--run", *RUNS, "--out", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return dict(json.loads(out.read_text(encoding="utf-8")))


def test_the_predictions_are_the_file_committed_before_the_tests() -> None:
    digest = hashlib.sha256((ROOT / "evidence" / "e3-predictions.json").read_bytes()).hexdigest()
    assert digest == STAMPED_SHA256
    # The OpenTimestamps proof is for that digest (a detached proof stores the file's SHA-256 after its header).
    assert bytes.fromhex(STAMPED_SHA256) in (ROOT / "evidence" / "e3-predictions.json.ots").read_bytes()


def test_the_committed_results_are_what_the_evidence_gives(results: dict[str, Any]) -> None:
    committed = json.loads((ROOT / "evidence" / "e3-results.json").read_text(encoding="utf-8"))
    assert committed["views"] == results["views"]
    assert committed["downtime_s"] == results["downtime_s"]


def test_the_impact_view_named_every_function_outage_with_no_false_alarm(results: dict[str, Any]) -> None:
    impact = results["views"]["impact"]["score"]
    evidence = results["views"]["evidence"]["score"]
    assert (impact["tp"], impact["fn"], impact["fp"], impact["exact"], impact["tests"]) == (10, 0, 0, 16, 16)
    assert (evidence["tp"], evidence["fn"], evidence["fp"], evidence["exact"]) == (9, 1, 14, 5)


def test_repairing_the_fault_that_takes_a_function_down_first_halves_its_downtime(results: dict[str, Any]) -> None:
    downtime = results["downtime_s"]
    assert downtime["e3-13"]["Show recommendations"] == 120.1  # currency repaired first, as the evidence view ranks
    assert downtime["e3-14"]["Show recommendations"] == 60.1  # recommendation repaired first, as the impact view ranks
    for test in ("e3-13", "e3-14"):
        assert not any("Place an order" in o["affected"] for o in results["outcomes"] if o["test"].startswith(test))


def test_the_frozen_consumer_delayed_orders_and_lost_none(results: dict[str, Any]) -> None:
    (promise,) = results["promises"]
    assert promise["orders_confirmed_while_frozen"] == 75
    assert (promise["recorded"], promise["lost"], promise["late"]) == (75, 0, 16)
    assert promise["predicted"]["late_share_of_freeze_orders"] == 0.2


def test_on_a_full_stop_the_impact_view_keeps_the_outage_recall() -> None:
    sys.path.insert(0, str(ROOT / "experiments"))
    from results_report import impact_on_stops  # noqa: PLC0415 - the experiment script, as the report runs it

    from slowest_link.store import open_store  # noqa: PLC0415

    results = json.loads((ROOT / "evidence" / "e1e2-results.json").read_text(encoding="utf-8"))
    with open_store(ROOT / "plan", read_only=True) as conn:
        score = impact_on_stops(conn, results)
    assert score == {"tp": 40, "fp": 2, "fn": 0, "exact": 18, "tests": 20}
