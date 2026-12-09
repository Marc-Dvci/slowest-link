---
type: Service
description: Product catalogue service that lists products and their prices.
name: product-catalog
owner: Catalogue
recovery_min: 30
CALLS:
  - calls: 1305
    declared: true
    journeys:
      - Add to cart
      - Place an order
      - Show recommendations
      - View a product
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: ""
    source: published architecture
    target: "[[Datastore/astronomy-db]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: gRPC
    source: published architecture
    target: "[[Service/flagd]]"
INVOKES:
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 1
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
  - calls: 0.992
    function: View a product
    handling: ""
    journey: user_browse_product
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 1
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
  - calls: 3.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 3
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
  - calls: 4.944
    function: Show recommendations
    handling: ""
    journey: user_get_recommendations
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 2
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
  - calls: 8.256
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: query
    steps: 9
    target: "[[Datastore/astronomy-db]]"
    waits_for: reply
---
