---
type: Function
baseline_p95_s: 0.02
baseline_windows: 34
critical: true
description: A visitor opens the shop's home page.
journeys:
  - user_index
  - user_session_start
measured_journey: user_index
name: Browse the shop
promise_min: 60
ENTERS:
  - "[[Service/frontend-proxy]]"
USES:
  - "[[Service/frontend]]"
  - "[[Service/frontend-proxy]]"
---
