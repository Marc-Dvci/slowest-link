"""Operation-level calls from exported traces: which operation each journey calls on each component, and how often.

`traces.py` records that one component calls another. This module records, for each journey of the plan, every
operation it calls across a component boundary (`GetProduct` on product-catalog, a query on astronomy-db), how many
times per attempt, and in how many **steps**: if that one operation answered one unit later, how many units later the
whole attempt would end. Calls made one after another add up; calls that overlap in time share one step. The steps are
counted along each trace's call tree, the way the delay would travel: a query inside each of five parallel product
lookups costs one step, not five.

The same span rules as `traces.py` decide the caller and the callee: a span whose parent runs in another component is a
call into it; a client, producer or consumer span to a component that exports no spans of its own (a datastore or a
queue) is a call to it.
"""

from __future__ import annotations

import math
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from slowest_link.traces import _parent_id, _peer, _Serves, _tags

_GRPC = re.compile(r"^(?:[A-Z]+ )?/?(?:[\w.]+\.)?(\w*Service)/(\w+)$")


def operation_name(span: Mapping[str, Any], tags: Mapping[str, Any], kind: str | None) -> str:
    """A short, stable name for the operation a call asks for (`GetProduct`, `query`, `produce`, `POST /get-quote`)."""
    for candidate in (tags.get("rpc.method"), span.get("operationName")):
        grpc = _GRPC.match(str(candidate or ""))
        if grpc:
            return grpc.group(2)
    if tags.get("rpc.method"):
        return str(tags["rpc.method"])
    if kind in ("producer", "consumer") or tags.get("messaging.system"):
        return "consume" if kind == "consumer" else "produce"
    if tags.get("db.system") or tags.get("db.system.name"):
        return "query"
    route = tags.get("http.route") or tags.get("url.path") or tags.get("http.target")
    verb = tags.get("http.request.method") or tags.get("http.method")
    if route:
        return f"{verb} {route}" if verb else str(route)
    return str(span.get("operationName") or "")


@dataclass
class Invocation:
    journey: str
    function: str
    caller: str
    callee: str
    operation: str
    mode: str  # sync, or async for a message handed to a queue
    attempts: int = 0
    calls: int = 0
    steps: list[int] = field(default_factory=list)  # one entry per attempt that made the call

    @property
    def calls_per_attempt(self) -> float:
        return self.calls / self.attempts if self.attempts else 0.0

    @property
    def steps_p95(self) -> int:
        """Steps per attempt at the 95th percentile (nearest rank), attempts without the call counted as zero."""
        values = sorted(self.steps + [0] * max(0, self.attempts - len(self.steps)))
        if not values:
            return 0
        return values[max(0, math.ceil(0.95 * len(values)) - 1)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "journey": self.journey,
            "function": self.function,
            "caller": self.caller,
            "callee": self.callee,
            "operation": self.operation,
            "mode": self.mode,
            "attempts": self.attempts,
            "calls_per_attempt": round(self.calls_per_attempt, 3),
            "steps_p95": self.steps_p95,
        }


def tree_steps(
    spans: Mapping[str, Mapping[str, Any]], children: Mapping[str, list[str]], root: str, marked: set[str]
) -> int:
    """How many units later the root span ends when every marked span ends one unit later.

    A span's delay is its own mark plus its children's, where children that overlap in time run in parallel (the
    largest counts) and children that start after the previous ones end run in sequence (they add up).
    """
    memo: dict[str, int] = {}
    order: list[str] = []
    stack = [root]
    while stack:  # post-order without recursion: traces can be deep
        sid = stack.pop()
        order.append(sid)
        stack.extend(children.get(sid, []))
    for sid in reversed(order):
        kids = sorted(children.get(sid, []), key=lambda c: int(spans[c].get("startTime") or 0))
        total, group_end, group_max = (1 if sid in marked else 0), None, 0
        for c in kids:
            start = int(spans[c].get("startTime") or 0)
            stop = start + int(spans[c].get("duration") or 0)
            if group_end is None or start >= group_end:
                total += group_max
                group_max, group_end = 0, stop
            else:
                group_end = max(group_end, stop)
            group_max = max(group_max, memo[c])
        memo[sid] = total + group_max
    return memo[root]


def derive_operations(
    traces: Iterable[Mapping[str, Any]],
    journey_to_function: Mapping[str, str],
    consumer_function: Mapping[str, str],
    components: set[str],
) -> list[Invocation]:
    """Every operation each journey calls across a component boundary, with calls and steps per attempt.

    A journey is the trace root's name (a load generator task). Work below a consumer span belongs to the function
    that enters at the consumer, under the journey `consumer:<component>`.
    """
    traces = list(traces)
    exporting = {
        p.get("serviceName", "") for t in traces for p in (t.get("processes") or {}).values()
    }  # components that export their own spans
    silent = {c for c in components if c not in exporting}
    consumer_journey = {f: f"consumer:{c}" for c, f in consumer_function.items()}
    found: dict[tuple[str, str, str, str], Invocation] = {}
    attempts: dict[str, int] = defaultdict(int)
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10_000))

    for trace in traces:
        processes = trace.get("processes") or {}
        spans = {str(s["spanID"]): s for s in trace.get("spans") or []}
        service = {sid: processes.get(s.get("processID"), {}).get("serviceName", "") for sid, s in spans.items()}
        roots = [sid for sid, s in spans.items() if _parent_id(s) not in spans]
        if not roots:
            continue
        root = min(roots, key=lambda sid: int(spans[sid].get("startTime") or 0))
        function = journey_to_function.get(str(spans[root].get("operationName")))
        journey = str(spans[root].get("operationName"))
        if function is None and service[root] in consumer_function:
            function = consumer_function[service[root]]
            journey = consumer_journey[function]
        if function is None:
            continue
        serves = _Serves(spans, service, consumer_function, function)
        children: dict[str, list[str]] = defaultdict(list)
        for sid, span in spans.items():
            parent_id = _parent_id(span)
            if parent_id in spans:
                children[parent_id].append(sid)

        marked: dict[tuple[str, str, str, str], set[str]] = defaultdict(set)
        for sid, span in spans.items():
            here = service[sid]
            if here not in components:
                continue
            tags = _tags(span)
            kind = tags.get("span.kind")
            parent = _parent_id(span)
            served = serves(sid)
            j = journey if served == function else consumer_journey.get(served, journey)
            if kind != "consumer" and parent in spans and service[parent] != here and service[parent] in components:
                key = (j, service[parent], here, operation_name(span, tags, kind))
                marked[key].add(sid)
                found.setdefault(key, Invocation(j, served, service[parent], here, key[3], "sync"))
            if kind in ("client", "producer", "consumer"):
                peer = _peer(tags, components)
                if peer is None or peer == here or peer not in silent:
                    continue
                key = (j, here, peer, operation_name(span, tags, kind))
                marked[key].add(sid)
                mode = "async" if kind == "producer" else "sync"
                inv = found.setdefault(key, Invocation(j, served, here, peer, key[3], mode))
                if mode == "sync":
                    inv.mode = "sync"

        journeys_here = {key[0] for key in marked} | {journey}
        for j in journeys_here:
            attempts[j] += 1
        for key, sids in marked.items():
            inv = found[key]
            inv.calls += len(sids)
            # Steps are counted from the top of the work the journey waits for: the trace root, or the consumer
            # span the work hangs under.
            top = root if key[0] == journey else _top_consumer(spans, service, sids, consumer_function) or root
            inv.steps.append(tree_steps(spans, children, top, sids))

    for inv in found.values():
        inv.attempts = attempts[inv.journey]
    return sorted(found.values(), key=lambda i: (i.journey, i.caller, i.callee, i.operation))


def _top_consumer(
    spans: Mapping[str, Mapping[str, Any]],
    service: Mapping[str, str],
    sids: set[str],
    consumer_function: Mapping[str, str],
) -> str | None:
    """The consumer span above the marked spans, where a back-office function's work starts."""
    for sid in sids:
        current: str | None = sid
        while current is not None and current in spans:
            tags = _tags(spans[current])
            if tags.get("span.kind") == "consumer" and service[current] in consumer_function:
                return current
            current = _parent_id(spans[current])
    return None
