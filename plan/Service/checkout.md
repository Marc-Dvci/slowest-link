---
type: Service
description: |-
  Checkout service that places an order: cart, prices, payment, shipping and confirmation.
name: checkout
owner: Orders
recovery_min: 30
CALLS:
  - calls: 67
    declared: true
    journeys:
      - Place an order
    mode: async
    need_tests:
      - 2026-11-14 stop:kafka
    needed_by:
      - Place an order
    observed: true
    observed_on: 2026-11-14
    protocol: TCP
    source: published architecture
    target: "[[Queue/kafka]]"
  - calls: 134
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/cart]]"
  - calls: 197
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/currency]]"
  - calls: 134
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: HTTP
    source: published architecture
    survival_tests:
      - 2026-11-14 stop:email
    survives_without:
      - Place an order
    target: "[[Service/email]]"
  - declared: true
    mode: unknown
    observed: false
    protocol: gRPC
    source: published architecture
    target: "[[Service/flagd]]"
  - calls: 67
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/payment]]"
  - calls: 130
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: gRPC
    source: published architecture
    target: "[[Service/product-catalog]]"
  - calls: 268
    declared: true
    journeys:
      - Place an order
    mode: sync
    observed: true
    observed_on: 2026-11-14
    protocol: HTTP
    source: published architecture
    target: "[[Service/shipping]]"
INVOKES:
  - calls: 1.0
    function: Place an order
    handling: src/checkout/kafka/producer.go:49 sets RequiredAcks to NoResponse; main.go:666 waits until the message is written, not for the broker's answer
    journey: user_checkout_multi
    mode: async
    observed_on: 2026-11-14
    on_error: continue
    operation: produce
    steps: 1
    target: "[[Queue/kafka]]"
    waits_for: write
  - calls: 1.0
    function: Place an order
    handling: src/checkout/kafka/producer.go:49 sets RequiredAcks to NoResponse; main.go:666 waits until the message is written, not for the broker's answer
    journey: user_checkout_single
    mode: async
    observed_on: 2026-11-14
    on_error: continue
    operation: produce
    steps: 1
    target: "[[Queue/kafka]]"
    waits_for: write
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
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
    operation: GetCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: src/checkout/main.go:381 drops the error of emptyUserCart, but still waits for the call
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: continue
    operation: EmptyCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: src/checkout/main.go:381 drops the error of emptyUserCart, but still waits for the call
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: continue
    operation: EmptyCart
    steps: 1
    target: "[[Service/cart]]"
    waits_for: reply
  - calls: 2.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: Convert
    steps: 2
    target: "[[Service/currency]]"
    waits_for: reply
  - calls: 3.615
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: Convert
    steps: 5
    target: "[[Service/currency]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: src/checkout/main.go:77 sets emailRequestTimeout to 1 s; main.go:411 logs a failed confirmation and places the order anyway
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: continue
    operation: /send_order_confirmation
    steps: 1
    target: "[[Service/email]]"
    timeout_s: 1.0
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: src/checkout/main.go:77 sets emailRequestTimeout to 1 s; main.go:411 logs a failed confirmation and places the order anyway
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: continue
    operation: /send_order_confirmation
    steps: 1
    target: "[[Service/email]]"
    timeout_s: 1.0
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: Charge
    steps: 1
    target: "[[Service/payment]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: Charge
    steps: 1
    target: "[[Service/payment]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 1
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 2.615
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: GetProduct
    steps: 4
    target: "[[Service/product-catalog]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /get-quote
    steps: 1
    target: "[[Service/shipping]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_multi
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /ship-order
    steps: 1
    target: "[[Service/shipping]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /get-quote
    steps: 1
    target: "[[Service/shipping]]"
    waits_for: reply
  - calls: 1.0
    function: Place an order
    handling: ""
    journey: user_checkout_single
    mode: sync
    observed_on: 2026-11-14
    on_error: fail
    operation: /ship-order
    steps: 1
    target: "[[Service/shipping]]"
    waits_for: reply
---
