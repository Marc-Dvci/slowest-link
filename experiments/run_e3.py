"""E3: partial faults on the running shop, as `PROTOCOL.md` (section E3) fixes them.

    python experiments/run_e3.py --demo-dir <opentelemetry-demo checkout> --out <folder>

Each test of `e3_tests.json` runs its steps at fixed offsets from the fault start, with the same prober, baseline,
healthy checks and back-office check as E1 and E2. Faults:

- delay / undelay: every packet the component sends leaves later (`tc netem`, run in its network namespace from a
  helper container; nothing in the shop is changed);
- freeze / thaw: `docker pause` / `docker unpause` (its callers' connections stay open and get no answer);
- flag / unflag: a failure flag of the shop, as in E2.

Writes, in the output folder: probe.jsonl, timeline.jsonl (one line per scored window), backoffice.jsonl and, for
tests that ask for it, ledger.jsonl (when each order of the test first appears in the accounting ledger).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prober import JOURNEYS, Prober  # noqa: E402
from run_tests import (  # noqa: E402
    BACKOFFICE_DELAY_S,
    BASELINE_S,
    DOCKER_DISK,
    MIN_FREE_GB,
    STOP_RECOVERY_S,
    Runner,
    docker,
    log,
)

ROOT = Path(__file__).resolve().parents[1]
NETEM_IMAGE = "nicolaka/netshoot:v0.13"
LEDGER_POLL_S = 2.0
# Healthy-start gate (PROTOCOL.md, E3): every journey's 95th percentile over the last 30 s must be under 0.5 s before a
# baseline starts. product-catalog and checkout run with GOMEMLIMIT=16MiB and slow down when their heap nears that limit;
# a restart brings them back. The gate looks only at the healthy shop, never at a fault window.
GATE_WINDOW_S, GATE_P95_S, GATE_RESTARTS = 30.0, 0.5, ["product-catalog", "checkout"]


class E3Runner(Runner):
    def __init__(self, prober: Prober, demo_dir: Path, out: Path) -> None:
        super().__init__(prober, demo_dir, out)
        self.delayed: set[str] = set()
        self.frozen: set[str] = set()
        self.flags_on: set[str] = set()

    # --- faults ------------------------------------------------------------------------------------------------
    def netem(self, target: str, args: list[str]) -> None:
        docker(
            "run", "--rm", "--net", f"container:{target}", "--cap-add", "NET_ADMIN", NETEM_IMAGE,
            "tc", "qdisc", *args,
        )  # fmt: skip

    def step(self, test: dict[str, Any], step: dict[str, Any]) -> None:
        do, target = step["do"], step.get("target", "")
        if do == "delay":
            self.netem(target, ["replace", "dev", "eth0", "root", "netem", "delay", f"{int(step['ms'])}ms"])
            self.delayed.add(target)
        elif do == "undelay":
            self.netem(target, ["del", "dev", "eth0", "root"])
            self.delayed.discard(target)
        elif do == "freeze":
            docker("pause", target)
            self.frozen.add(target)
        elif do == "thaw":
            docker("unpause", target)
            self.frozen.discard(target)
        elif do == "flag":
            self.flags_on.add(step["flag"])
            confirmed = self.set_flag(step["flag"], step["variant"])
            test.setdefault("flags_confirmed", []).append(confirmed)
            if not confirmed:
                raise RuntimeError(f"{test['id']}: flagd did not confirm {step['flag']}={step['variant']}")
        elif do == "unflag":
            test.setdefault("flags_confirmed", []).append(self.reset_flags(step["flag"]))
            self.flags_on.discard(step["flag"])
        else:
            raise ValueError(f"unknown step {do!r}")
        test.setdefault("steps_done", []).append({**step, "t": round(time.time(), 2)})
        log(f"{test['id']}: {do} {target or step.get('flag', '')}")

    def undo_all(self) -> None:
        for target in sorted(self.frozen):
            docker("unpause", target, check=False)
        for target in sorted(self.delayed):
            try:
                self.netem(target, ["del", "dev", "eth0", "root"])
            except RuntimeError:
                pass
        self.frozen.clear()
        self.delayed.clear()
        if self.flags_on:  # rewrite the flag file only when a flag is still on: every write makes flagd reload it
            self.flag_file.write_text(self.flag_original, encoding="utf-8")
        self.flags_on.clear()

    # --- ledger --------------------------------------------------------------------------------------------------
    def poll_ledger(self, test: dict[str, Any], until: float, stop: threading.Event) -> None:
        """Record when each order placed since the baseline first shows in the ledger (polled every 2 s)."""
        seen: dict[str, float] = {}
        while not stop.is_set() and time.time() < until:
            ids = [
                r["order_id"]
                for r in self.attempts("user_checkout_single", test["t_baseline"])
                if r.get("order_id") and r["order_id"] not in seen
            ]
            try:
                now = time.time()
                for order_id in self.ledger_ids(ids):
                    seen[order_id] = round(now, 2)
            except RuntimeError:
                pass
            stop.wait(LEDGER_POLL_S)
        with (self.out / "ledger.jsonl").open("a", encoding="utf-8") as sink:
            sink.write(json.dumps({"test": test["id"], "first_seen": seen}) + "\n")

    # --- healthy start -------------------------------------------------------------------------------------------
    def slow_journeys(self) -> dict[str, float]:
        """Journeys whose 95th percentile over the last GATE_WINDOW_S is at or above GATE_P95_S."""
        since = time.time() - GATE_WINDOW_S
        slow = {}
        for journey in JOURNEYS:
            latencies = sorted(float(r["latency_s"]) for r in self.attempts(journey, since))
            if latencies:
                p95 = latencies[max(0, -(-95 * len(latencies) // 100) - 1)]
                if p95 >= GATE_P95_S:
                    slow[journey] = p95
        return slow

    def healthy_start(self, record: dict[str, Any]) -> None:
        for restarts in range(4):
            time.sleep(GATE_WINDOW_S)
            slow = self.slow_journeys()
            if not slow:
                return
            if restarts == 3:
                break
            log(f"{record['id']}: slow before the baseline {slow}; restarting {', '.join(GATE_RESTARTS)}")
            record.setdefault("gate", []).append(
                {"t": round(time.time(), 2), "slow_p95_s": slow, "restarted": GATE_RESTARTS}
            )
            for name in GATE_RESTARTS:
                docker("restart", "-t", "5", name, check=False)
            if not self.wait_healthy(240):
                self.remediate()
        raise RuntimeError(f"{record['id']}: still slow after three restarts: {self.slow_journeys()}")

    # --- tests ---------------------------------------------------------------------------------------------------
    def run_e3(self, test: dict[str, Any]) -> None:
        free_gb = shutil.disk_usage(DOCKER_DISK).free / 1e9
        if free_gb < MIN_FREE_GB:
            raise RuntimeError(f"only {free_gb:.1f} GB free on {DOCKER_DISK}; stopping before Docker's disk fills")
        if not self.wait_healthy(240):
            self.remediate()
        record: dict[str, Any] = {"id": test["id"], "title": test["title"], "class": test["class"]}
        if any(s["do"] == "flag" for s in test["steps"]):
            # flagd stops watching its file after a failed read; a restart before a flag test starts a fresh watch.
            docker("restart", "-t", "5", "flagd")
            record["flagd_restarted"] = round(time.time(), 2)
        self.healthy_start(record)
        log(f"{test['id']}: baseline ({test['title']})")
        record["t_baseline"] = round(time.time(), 2)
        time.sleep(BASELINE_S)
        t0 = record["t_fault"] = round(time.time(), 2)
        stop_polling = threading.Event()
        poller = None
        last = max(s["at"] for s in test["steps"])
        if test.get("poll_ledger"):
            until = t0 + last + STOP_RECOVERY_S + BACKOFFICE_DELAY_S
            poller = threading.Thread(target=self.poll_ledger, args=(record, until, stop_polling), daemon=True)
            poller.start()
            self.checks.append(poller)
        try:
            for step in sorted(test["steps"], key=lambda s: s["at"]):
                time.sleep(max(0.0, t0 + step["at"] - time.time()))
                self.step(record, step)
        finally:
            self.undo_all()
        record["t_last_repair"] = round(time.time(), 2)
        deadline = record["t_last_repair"] + STOP_RECOVERY_S
        while time.time() < deadline:
            if all(v is not None for v in self.recovery(record["t_last_repair"]).values()):
                break
            time.sleep(2)
        record["recovery_s"] = self.recovery(record["t_last_repair"])
        record["not_recovered"] = sorted(j for j, v in record["recovery_s"].items() if v is None)
        record["t_end"] = round(time.time(), 2)
        record["remediated"] = False
        if record["not_recovered"]:
            log(f"{test['id']}: not recovered on its own: {record['not_recovered']}")
            self.remediate()
            record["remediated"] = True
        windows = []
        for w in test["windows"]:
            windows.append(
                {
                    "test": f"{test['id']}:{w['name']}",
                    "kind": "e3",
                    "target": ",".join(f["target"] for f in w["faults"]),
                    "t_baseline": record["t_baseline"],
                    "t_fault": round(t0 + w["from"], 2),
                    "t_fault_end": round(t0 + w["to"], 2),
                    "t_end": record["t_end"],
                    "recovery_s": record["recovery_s"],
                    "not_recovered": record["not_recovered"],
                }
            )
        record["windows"] = windows
        with (self.out / "timeline.jsonl").open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(record) + "\n")
        # The back-office check counts the orders placed up to the end of the last scored window.
        self.schedule_backoffice({**record, "test": test["id"], "t_fault_end": max(w["t_fault_end"] for w in windows)})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base", default="http://localhost:8080")
    ap.add_argument("--tests", type=Path, default=ROOT / "experiments" / "e3_tests.json")
    ap.add_argument("--only", nargs="*", help="run only these test ids")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    tests = json.loads(a.tests.read_text(encoding="utf-8"))["tests"]
    if a.only:
        tests = [t for t in tests if t["id"] in a.only]

    try:
        urllib.request.urlopen(urllib.request.Request(f"{a.base}/loadgen/stop"), timeout=10).read()
        log("load generator stopped")
    except OSError as exc:
        log(f"could not stop the load generator: {exc}")

    prober = Prober(a.base, a.out / "probe.jsonl")
    prober.start()
    runner = E3Runner(prober, a.demo_dir, a.out)
    log(f"{len(tests)} tests; journeys {', '.join(JOURNEYS)}")
    try:
        for test in tests:
            runner.run_e3(test)
    finally:
        runner.undo_all()
        for thread in runner.checks:
            thread.join(timeout=900)
        prober.stop.set()
        time.sleep(11)
        log("done")


if __name__ == "__main__":
    main()
