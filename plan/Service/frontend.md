---
type: Service
description: Next.js web frontend that renders the shop pages and serves its API routes.
name: frontend
owner: Storefront
recovery_min: 15
CALLS:
  - calls: 242
    declared: true
    journeys:
      - Show ads
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/ad]]"
  - calls: 1140
    declared: true
    journeys:
      - Add to cart
      - Place an order
      - View cart
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/cart]]"
  - calls: 134
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/checkout]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: gRPC
    source: published architecture
    target: "[[Service/currency]]"
  - calls: 2172
    declared: true
    journeys:
      - Add to cart
      - Place an order
      - Show recommendations
      - View a product
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/product-catalog]]"
  - calls: 175
    declared: true
    journeys:
      - Show recommendations
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/recommendation]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: HTTP
    source: published architecture
    target: "[[Service/shipping]]"
INVOKES:
  - calls: 0.992
    function: Show ads
    handling: ""
    journey: user_get_ads
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetAds
    steps: 1
    target: "[[Service/ad]]"
    waits_for: reply
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: AddItem
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: AddItem
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: View cart
    handling: ""
    journey: user_view_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 3.026
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: AddItem
    steps: 4
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 3.026
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetCart
    steps: 4
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: PlaceOrder
    steps: 1
    target: "[[Service/checkout]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: PlaceOrder
    steps: 1
    target: "[[Service/checkout]]"
    waits_for: reply
  - calls: 0.989
    function: Add to cart
    handling: ""
    journey: user_add_to_cart
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 1
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 0.992
    function: View a product
    handling: ""
    journey: user_browse_product
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 1
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 2.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 2
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 3.956
    function: Show recommendations
    handling: ""
    journey: user_get_recommendations
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 1
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 5.641
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 5
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 0.956
    function: Show recommendations
    handling: ""
    journey: user_get_recommendations
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: ListRecommendations
    steps: 1
    target: "[[Service/recommendation]]"
    waits_for: reply
---
