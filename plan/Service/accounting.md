---
type: Service
description: Accounting service that records each placed order in the ledger.
name: accounting
owner: Finance
recovery_min: 120
CALLS:
  - calls: 79
    declared: true
    journeys:
      - Record orders in accounting
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: ""
    source: published architecture
    target: "[[Datastore/astronomy-db]]"
  - calls: 78
    declared: true
    journeys:
      - Record orders in accounting
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: TCP
    source: published architecture
    target: "[[Queue/kafka]]"
INVOKES:
  - calls: 1.013
    function: Record orders in accounting
    handling: ""
    journey: consumer:accounting
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 1
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
  - calls: 1.0
    function: Record orders in accounting
    handling: ""
    journey: consumer:accounting
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: consume
    steps: 1
    target: "[[Queue/kafka]]"
    waits_for: reply
---
