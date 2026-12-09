"""The impact view: which functions a fault takes down, not only which ones it reaches.

The evidence view says which functions depend on a component. A fault is often smaller than "the component is gone":
it slows the component's answers, fails a share of calls to one operation, or freezes it while its callers wait. The
impact view reads each journey's operation-level calls (`INVOKES` edges: calls and steps per attempt from the traces,
and the caller's timeout and error handling from the code) and works out, for each function, the rise in failed
attempts and the 95th-percentile latency the fault should cause. A function **goes down** when either crosses the bars
the outage tests use (`scoring.py`): 20 more points of failed attempts, or a 95th percentile at least twice the healthy
one and above 1 second. A back-office function goes down when the orders of the fault window are not served by the
check, 90 seconds after the test.

Faults:

- `stop`: the component is stopped. Same answer as the evidence view (the outage tests measured it).
- `hang`: the component is frozen. A call waits for the caller's timeout, then fails or is skipped, as the caller's
  code says; with no timeout it waits until the client gives up (10 s). A frozen consumer delays its function.
- `delay`: every packet the component sends leaves `delay_s` later: each step of a call into it, and each step of a call
  it makes, costs that much.
- `errors`: a share of the calls to some operations fail at once.
- `partial_hang`: a share of the calls to some operations never answer.

Which failures reach a function is a graph question: an error travels up an `INVOKES` edge only when the caller fails
with it (`on_error: fail`), from the function's entry down to the faulty component.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import relate

from slowest_link import checks
from slowest_link.scoring import FAILURE_RISE, LATENCY_FACTOR, LATENCY_FLOOR_S
from slowest_link.store import rows

EFFECTS = ("stop", "hang", "delay", "errors", "partial_hang")
CLIENT_TIMEOUT_S = 10.0  # the prober's (and a browser's patience): a call that never answers fails here
BACKOFFICE_CHECK_S = 90.0  # orders count as served when they reach the ledger or the fraud log by then
SHARE_AT_P95 = 0.05  # a slow share of attempts at least this large sets the 95th percentile


@dataclass(frozen=True)
class Fault:
    target: str
    effect: str
    delay_s: float = 0.0
    share: float = 1.0
    operations: tuple[str, ...] = ()
    duration_s: float = 60.0

    def __post_init__(self) -> None:
        if self.effect not in EFFECTS:
            raise ValueError(f"unknown effect {self.effect!r}; one of {', '.join(EFFECTS)}")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Fault:
        return cls(
            target=str(data["target"]),
            effect=str(data["effect"]),
            delay_s=float(data.get("delay_s", 0.0)),
            share=float(data.get("share", 1.0)),
            operations=tuple(data.get("operations") or ()),
            duration_s=float(data.get("duration_s", 60.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"target": self.target, "effect": self.effect}
        if self.effect == "delay":
            out["delay_s"] = self.delay_s
        if self.effect in ("errors", "partial_hang"):
            out["share"] = self.share
            out["operations"] = list(self.operations)
        if self.effect == "hang":
            out["duration_s"] = self.duration_s
        return out


@dataclass
class FunctionImpact:
    function: str
    state: str  # down, slowed (reached but stays up), reached (no effect expected), unreached
    failure_rise: float = 0.0
    p95_s: float | None = None
    baseline_p95_s: float | None = None
    delay_s: float = 0.0  # back-office functions: how late the window's orders are served
    reasons: list[str] = field(default_factory=list)

    @property
    def down(self) -> bool:
        return self.state == "down"

    def to_dict(self) -> dict[str, Any]:
        return {
            "function": self.function,
            "state": self.state,
            "failure_rise": round(self.failure_rise, 3),
            "p95_s": None if self.p95_s is None else round(self.p95_s, 3),
            "baseline_p95_s": self.baseline_p95_s,
            "delay_s": round(self.delay_s, 1),
            "reasons": self.reasons,
        }


INTO = """
MATCH (caller)-[i:INVOKES]->(c {name: $component}) WHERE i.journey = $journey AND i.calls > 0
RETURN caller.name AS caller, i.operation AS operation, i.mode AS mode, i.calls AS calls, i.steps AS steps,
       i.timeout_s AS timeout_s, i.on_error AS on_error, i.waits_for AS waits_for
ORDER BY caller, operation
"""

OUT_OF = """
MATCH (c {name: $component})-[i:INVOKES]->(callee) WHERE i.journey = $journey AND i.calls > 0
RETURN callee.name AS callee, i.operation AS operation, i.mode AS mode, i.steps AS steps, i.waits_for AS waits_for
ORDER BY callee, operation
"""

# The components whose errors reach the function: its entry, and everything below it through calls whose caller fails
# when they fail.
FAILS_UP = """
MATCH (f:Function {name: $function})-[:ENTERS]->(entry)
MATCH p = ACYCLIC (entry)-[rs:INVOKES]->*(x)
WHERE all(r IN rs WHERE r.journey = $journey AND r.mode = 'sync' AND r.on_error = 'fail')
RETURN collect(DISTINCT x.name) AS names
"""

FUNCTIONS = """
MATCH (f:Function)-[:ENTERS]->(entry)
RETURN f.name AS function, f.measured_journey AS journey, f.baseline_p95_s AS baseline, f.promise_min AS promise,
       entry.name AS entry
ORDER BY function
"""


def _consumer_journey(entry: str) -> str:
    return f"consumer:{entry}"


def predict(conn: relate.Connection, faults: Sequence[Fault], window_s: float = 60.0) -> dict[str, FunctionImpact]:
    """Each function's expected state while all the faults hold at once."""
    reach = checks.reach(conn, "evidence")
    known = {r["n"] for r in rows(conn, f"MATCH (c:{checks.COMPONENT}) RETURN c.name AS n")}
    for fault in faults:
        if fault.target not in known:
            raise KeyError(fault.target)
    result: dict[str, FunctionImpact] = {}
    for fn in rows(conn, FUNCTIONS):
        name = str(fn["function"])
        backoffice = fn["journey"] is None
        journey = _consumer_journey(str(fn["entry"])) if backoffice else str(fn["journey"])
        base = None if backoffice else float(fn["baseline"])
        fails_up = set(rows(conn, FAILS_UP, {"function": name, "journey": journey})[0]["names"] or [])
        p_ok, hang_share, extra_s, delay_s = 1.0, 0.0, 0.0, 0.0
        stopped, touched = False, False
        reasons: list[str] = []
        for fault in faults:
            if fault.effect == "stop":
                if fault.target in reach.get(name, set()):
                    stopped, touched = True, True
                    reasons.append(f"{fault.target} stopped: the evidence view reaches it")
                continue
            into = rows(conn, INTO, {"component": fault.target, "journey": journey})
            out = rows(conn, OUT_OF, {"component": fault.target, "journey": journey})
            if backoffice and fault.effect == "hang" and fault.target == fn["entry"]:
                touched = True
                delay_s += fault.duration_s
                reasons.append(f"{fault.target} frozen {fault.duration_s:.0f} s: its queue holds the orders until then")
                continue
            for call in into:
                touched = True
                waits = call["mode"] == "sync" and call["waits_for"] == "reply"
                share = min(1.0, float(call["calls"]))
                steps = int(call["steps"])
                timeout = call["timeout_s"]
                propagates = call["caller"] in fails_up and call["on_error"] == "fail" and call["mode"] == "sync"
                label = f"{call['caller']}->{fault.target} {call['operation']}"
                if fault.effect == "delay":
                    if not waits:
                        reasons.append(f"{label}: the caller only waits for the write, a slow answer costs nothing")
                        continue
                    if timeout is not None and fault.delay_s >= float(timeout):
                        extra_s += float(timeout) * steps
                        if propagates:
                            p_ok *= 1.0 - share
                        reasons.append(f"{label}: times out after {timeout:g} s")
                    else:
                        extra_s += fault.delay_s * steps
                        if steps:
                            reasons.append(f"{label}: {steps} step(s) x {fault.delay_s:g} s")
                elif fault.effect in ("hang", "partial_hang"):
                    if (
                        fault.effect == "partial_hang"
                        and fault.operations
                        and call["operation"] not in fault.operations
                    ):
                        continue
                    if backoffice:
                        delay_s += fault.duration_s
                        reasons.append(f"{label}: the consumer waits while {fault.target} is frozen")
                        continue
                    hung = share if fault.effect == "hang" else 1.0 - (1.0 - fault.share) ** float(call["calls"])
                    if timeout is not None:
                        if hung >= SHARE_AT_P95:
                            extra_s += float(timeout) * steps
                        if propagates:
                            p_ok *= 1.0 - hung
                        reasons.append(
                            f"{label}: waits {timeout:g} s, then " + ("fails" if propagates else "carries on")
                        )
                    else:
                        hang_share = 1.0 - (1.0 - hang_share) * (1.0 - hung)
                        reasons.append(f"{label}: no timeout, {hung:.0%} of attempts wait until the client gives up")
                elif fault.effect == "errors":
                    if fault.operations and call["operation"] not in fault.operations:
                        continue
                    if propagates:
                        p_ok *= (1.0 - fault.share) ** float(call["calls"])
                        reasons.append(f"{label}: {fault.share:.0%} of calls fail, and the error travels up")
                    else:
                        reasons.append(f"{label}: fails, the caller carries on")
            if fault.effect == "delay":
                for call in out:
                    if call["mode"] == "sync" and call["waits_for"] == "reply" and int(call["steps"]):
                        touched = True
                        extra_s += fault.delay_s * int(call["steps"])
                        reasons.append(
                            f"{fault.target}->{call['callee']} {call['operation']}: "
                            f"{int(call['steps'])} step(s) x {fault.delay_s:g} s on the way out"
                        )
        impact = FunctionImpact(function=name, state="unreached", baseline_p95_s=base, reasons=reasons)
        if stopped:
            impact.state = "down"
            result[name] = impact
            continue
        if backoffice:
            impact.delay_s = delay_s + extra_s
            impact.failure_rise = 0.0
            if impact.delay_s > window_s + BACKOFFICE_CHECK_S:
                impact.state = "down"
            elif touched:
                impact.state = "slowed" if impact.delay_s > 0 else "reached"
            result[name] = impact
            continue
        assert base is not None
        impact.failure_rise = 1.0 - p_ok * (1.0 - hang_share)
        impact.p95_s = CLIENT_TIMEOUT_S if hang_share >= SHARE_AT_P95 else base + extra_s
        slow = impact.p95_s >= LATENCY_FACTOR * base and impact.p95_s > LATENCY_FLOOR_S
        if impact.failure_rise >= FAILURE_RISE - 1e-9 or slow:
            impact.state = "down"
        elif touched:
            impact.state = "slowed" if (extra_s > 0 or impact.failure_rise > 0) else "reached"
        result[name] = impact
    return result


def down(conn: relate.Connection, faults: Sequence[Fault], window_s: float = 60.0) -> list[str]:
    """The functions the faults take down, sorted."""
    return sorted(n for n, i in predict(conn, faults, window_s).items() if i.down)


def restore_order(conn: relate.Connection, faults: Iterable[Fault], window_s: float = 60.0) -> list[dict[str, Any]]:
    """Which fault to repair first: the one that, on its own, takes down the function with the tightest promise.

    Faults that take nothing down come last. Ties go to the fault that takes down more functions, then by name.
    """
    promises = {r["function"]: int(r["promise"]) for r in rows(conn, FUNCTIONS)}
    ranked: list[dict[str, Any]] = []
    for fault in faults:
        taken = down(conn, [fault], window_s)
        tightest = min((promises[f] for f in taken), default=None)
        ranked.append({"fault": fault.to_dict(), "takes_down": taken, "tightest_promise_min": tightest})
    ranked.sort(
        key=lambda r: (
            r["tightest_promise_min"] is None,
            r["tightest_promise_min"] or 0,
            -len(r["takes_down"]),
            r["fault"]["target"],
        )
    )
    return ranked
