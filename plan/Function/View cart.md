---
type: Function
baseline_p95_s: 0.019
baseline_windows: 34
critical: true
description: A visitor opens the cart.
journeys:
  - user_view_cart
measured_journey: user_view_cart
name: View cart
promise_min: 60
ENTERS:
  - "[[Service/frontend-proxy]]"
USES:
  - "[[Service/cart]]"
  - "[[Service/frontend]]"
  - "[[Service/frontend-proxy]]"
---
