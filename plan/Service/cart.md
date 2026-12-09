---
type: Service
description: Cart service that stores each visitor's shopping cart.
name: cart
owner: Storefront
recovery_min: 30
CALLS:
  - calls: 1235
    declared: true
    journeys:
      - Add to cart
      - Place an order
      - View cart
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: ""
    source: published architecture
    target: "[[Datastore/valkey-cart]]"
  - calls: 201
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/flagd]]"
INVOKES:
  - calls: 1.0
    function: View cart
    handling: ""
    journey: user_view_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 1
    target: "[[Datastore/valkey-cart]]"
    waits_for: reply
  - calls: 15.103
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 19
    target: "[[Datastore/valkey-cart]]"
    waits_for: reply
  - calls: 3.91
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 4
    target: "[[Datastore/valkey-cart]]"
    waits_for: reply
  - calls: 7.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 7
    target: "[[Datastore/valkey-cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: ResolveFloat
    steps: 1
    target: "[[Service/flagd]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: ResolveFloat
    steps: 1
    target: "[[Service/flagd]]"
    waits_for: reply
---
