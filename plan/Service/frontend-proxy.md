---
type: Service
description: Envoy front door that routes every web request to the frontend, images and feature flags.
name: frontend-proxy
owner: Platform
recovery_min: 15
CALLS:
  - declared: true
    mode: unknown
    observed: false
    protocol: gRPC
    source: published architecture
    target: "[[Service/flagd]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: HTTP
    source: published architecture
    target: "[[Service/flagd-ui]]"
  - calls: 1372
    declared: true
    journeys:
      - Add to cart
      - Browse the shop
      - Place an order
      - Show ads
      - Show recommendations
      - View a product
      - View cart
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: HTTP
    source: published architecture
    target: "[[Service/frontend]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: HTTP
    source: published architecture
    target: "[[Service/image-provider]]"
INVOKES:
  - calls: 0.778
    function: Browse the shop
    handling: ""
    journey: user_session_start
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.96
    function: Browse the shop
    handling: ""
    journey: user_index
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/cart
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/products/[productId]/index
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.989
    function: Show recommendations
    handling: ""
    journey: user_get_recommendations
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/recommendations
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.992
    function: Show ads
    handling: ""
    journey: user_get_ads
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/data
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.992
    function: Show ads
    handling: ""
    journey: user_get_ads
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GET
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 0.992
    function: View a product
    handling: ""
    journey: user_browse_product
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/products/[productId]/index
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/checkout
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/cart
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/checkout
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/products/[productId]/index
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 1.0
    function: View cart
    handling: ""
    journey: user_view_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/cart
    steps: 1
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 3.026
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/cart
    steps: 4
    target: "[[Service/frontend]]"
    waits_for: reply
  - calls: 3.026
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /api/products/[productId]/index
    steps: 4
    target: "[[Service/frontend]]"
    waits_for: reply
---
