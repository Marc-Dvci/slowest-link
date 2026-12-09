---
type: Service
description: Fraud detection service that screens each placed order.
name: fraud-detection
owner: Risk
recovery_min: 120
CALLS:
  - calls: 154
    declared: true
    journeys:
      - Screen orders for fraud
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: TCP
    source: published architecture
    target: "[[Queue/kafka]]"
  - calls: 2
    declared: true
    journeys:
      - Screen orders for fraud
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    survival_tests:
      - 2026-11-14 stop:flagd
    survives_without:
      - Screen orders for fraud
    target: "[[Service/flagd]]"
INVOKES:
  - calls: 2.0
    function: Screen orders for fraud
    handling: ""
    journey: consumer:fraud-detection
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: consume
    steps: 2
    target: "[[Queue/kafka]]"
    waits_for: reply
  - calls: 0.013
    function: Screen orders for fraud
    handling: "stop test 2026-11-14 stop:flagd: Screen orders for fraud kept working"
    journey: consumer:fraud-detection
    mode: sync
    observed_on: 2026-11-14
    on_error: continue
    operation: ResolveInt
    steps: 0
    target: "[[Service/flagd]]"
    waits_for: reply
---
