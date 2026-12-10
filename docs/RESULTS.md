# Results

Every number on this page is computed from the files in [`evidence/`](../evidence/) and the plan
vault by [`experiments/results_report.py`](../experiments/results_report.py).

## Traces (E0)

- 1037 traces, 1037 attributed to a function of the plan.
- 24 calls between components observed; 24 of them are in the published architecture and 0 are not.
- 10 declared calls appear in no trace: checkout -> flagd, email -> flagd, frontend -> currency, frontend -> shipping, frontend-proxy -> flagd, frontend-proxy -> flagd-ui, frontend-proxy -> image-provider, product-catalog -> flagd, recommendation -> flagd, shipping -> flagd.

## Findings on the plan

| View | Broken promises | Restore chains past the promise |
|---|---|---|
| Plan | 0: none | 0: none |
| Architecture | 5: Add to cart, Browse the shop, Place an order, View a product, View cart | 5: Add to cart (6 h), Browse the shop (6 h), Place an order (6 h), View a product (6 h), View cart (6 h) |
| Evidence | 3: Add to cart, Place an order, View a product | 4: Add to cart (5 h), Place an order (5 h 30 min), View a product (5 h), View cart (1 h 30 min) |

Dependencies the plan's own list leaves out (evidence view):

- Add to cart: astronomy-db (4 h), valkey-cart (30 min)
- Place an order: astronomy-db (4 h), kafka (2 h), product-catalog (30 min), quote (30 min), valkey-cart (30 min), flagd (15 min)
- Record orders in accounting: kafka (2 h)
- Screen orders for fraud: kafka (2 h)
- Show ads: flagd (15 min)
- Show recommendations: astronomy-db (4 h), product-catalog (30 min)
- View a product: astronomy-db (4 h)
- View cart: valkey-cart (30 min)

## Outage tests (E1 and E2)

Predictions were committed before the tests ran. A pair is one fault and one function; back-office
functions are left out of a test when no order was placed in its window. A function outage is a pair
where the function went down. The scores use the predictions frozen at 9505baf, computed from the plan
at 8211f9f. The corrections the tests wrote afterwards (one needed call, two survivable calls) change 5
of the 102 predictions; tests/test_claims.py takes them out of today's plan and gets the frozen
predictions back exactly.

### Stopping each component for 60 seconds (E1)

| View | Function outages predicted | False alarms | Precision | Recall | Tests exactly right |
|---|---|---|---|---|---|
| Plan | 25 of 40 | 3 | 89% | 62% | 11 of 20 |
| Architecture | 40 of 40 | 91 | 30% | 100% | 2 of 20 |
| Evidence | 39 of 40 | 4 | 91% | 98% | 15 of 20 |

| Fault | Functions measured down | Plan | Architecture | Evidence |
|---|---|---|---|---|
| accounting | none | 1 wrong | 1 wrong | 1 wrong |
| ad | Show ads | right | 6 wrong | right |
| cart | Add to cart, Place an order, View cart | right | 4 wrong | right |
| checkout | Place an order | right | 6 wrong | right |
| currency | Place an order | right | 6 wrong | right |
| email | none | 1 wrong | 7 wrong | 1 wrong |
| flagd | Place an order, Show ads | 2 wrong | 6 wrong | 1 wrong |
| flagd-ui | none | right | 7 wrong | right |
| fraud-detection | none | 1 wrong | 1 wrong | 1 wrong |
| frontend | Add to cart, Browse the shop, Place an order, Show ads, Show recommendations, View a product, View cart | right | right | right |
| frontend-proxy | Add to cart, Browse the shop, Place an order, Show ads, Show recommendations, View a product, View cart | right | right | right |
| image-provider | none | right | 7 wrong | right |
| kafka | Place an order, Record orders in accounting, Screen orders for fraud | 3 wrong | 6 wrong | 1 wrong |
| payment | Place an order | right | 6 wrong | right |
| product-catalog | Add to cart, Place an order, Show recommendations, View a product | 2 wrong | 3 wrong | right |
| quote | Place an order | 1 wrong | 6 wrong | right |
| recommendation | Show recommendations | right | 6 wrong | right |
| shipping | Place an order | right | 6 wrong | right |
| valkey-cart | Add to cart, Place an order, View cart | 3 wrong | 4 wrong | right |
| astronomy-db | Add to cart, Place an order, Show recommendations, View a product | 4 wrong | 3 wrong | right |

### Turning on each failure flag for 76 seconds (E2)

| View | Function outages predicted | False alarms | Precision | Recall | Tests exactly right |
|---|---|---|---|---|---|
| Plan | 5 of 9 | 12 | 29% | 56% | 6 of 14 |
| Architecture | 9 of 9 | 92 | 9% | 100% | 0 of 14 |
| Evidence | 9 of 9 | 16 | 36% | 100% | 5 of 14 |

| Fault | Functions measured down | Plan | Architecture | Evidence |
|---|---|---|---|---|
| adFailure | none | 1 wrong | 7 wrong | 1 wrong |
| adHighCpu | none | 1 wrong | 7 wrong | 1 wrong |
| adManualGc | Show ads | right | 6 wrong | right |
| cartFailure | Place an order | 2 wrong | 6 wrong | 2 wrong |
| emailMemoryLeak | none | 1 wrong | 7 wrong | 1 wrong |
| failedReadinessProbe | none | 3 wrong | 7 wrong | 3 wrong |
| imageSlowLoad | none | right | 7 wrong | right |
| intlShippingSlowdown | Place an order | right | 6 wrong | right |
| kafkaQueueProblems | none | right | 9 wrong | 2 wrong |
| paymentFailure | Place an order | right | 6 wrong | right |
| paymentUnreachable | Place an order | right | 6 wrong | right |
| productCatalogFailure | none | 2 wrong | 7 wrong | 4 wrong |
| productCatalogLockContention | Add to cart, Place an order, Show recommendations, View a product | 5 wrong | 4 wrong | 1 wrong |
| recommendationCacheFailure | none | 1 wrong | 7 wrong | 1 wrong |

Measured recovery after a restart, over 37 affected journeys: longest 10.9 s (user_checkout_single after cart).

Stop tests that left a journey down until the services were restarted:

- kafka: user_checkout_single

## Partial faults (E3)

Predictions of both views were committed before E3 ran (plan at 9c5100b,
[`evidence/e3-predictions.json`](../evidence/e3-predictions.json)). A window is one fault, or one phase of the
restore-order tests; it is scored like an E1 or E2 test.

| View | Function outages predicted | False alarms | Precision | Recall | Windows exactly right |
|---|---|---|---|---|---|
| Evidence (depends on) | 9 of 10 | 14 | 39% | 90% | 5 of 16 |
| Impact (goes down) | 10 of 10 | 0 | 100% | 100% | 16 of 16 |

On a full stop the impact view gives the evidence view's answer. On the 20 stop tests (E1), with today's plan, it names 40 of 40 function outages with 2 false alarms, 18 of 20 tests exactly right. That is in sample: the plan's three corrections came from those tests.

| Window | Fault | Measured down | Evidence | Impact |
|---|---|---|---|---|
| e3-01 | currency answers 200 ms late | none | 1 wrong | right |
| e3-02 | currency answers 800 ms late | Place an order | right | right |
| e3-03 | cart answers 110 ms late | Place an order | 2 wrong | right |
| e3-04 | kafka answers 2 s late | none | 3 wrong | right |
| e3-05 | email frozen | Place an order | 1 wrong | right |
| e3-06 | ad frozen | Show ads | right | right |
| e3-07 | recommendation frozen | Show recommendations | right | right |
| e3-08 | accounting frozen for 150 s | none | 1 wrong | right |
| e3-09 | fraud-detection frozen for 60 s | none | 1 wrong | right |
| e3-10 | 1 charge in 10 fails | none | 1 wrong | right |
| e3-11 | half the charges fail | Place an order | right | right |
| e3-12 | 1 EmptyCart in 4 hangs | Place an order | 2 wrong | right |
| e3-13:both faults | currency 200 ms late and recommendation frozen; currency repaired first | Show recommendations | 1 wrong | right |
| e3-13:after the first repair | currency 200 ms late and recommendation frozen; currency repaired first | Show recommendations | right | right |
| e3-14:both faults | currency 200 ms late and recommendation frozen; recommendation repaired first | Show recommendations | 1 wrong | right |
| e3-14:after the first repair | currency 200 ms late and recommendation frozen; recommendation repaired first | none | 1 wrong | right |

Downtime from the fault's start (seconds), for each function measured down:

- e3-01: none
- e3-02: Place an order 60.8
- e3-03: Place an order 61.1
- e3-04: none
- e3-05: Place an order 59.7
- e3-06: Show ads 60
- e3-07: Show recommendations 60.1
- e3-08: none
- e3-09: none
- e3-10: none
- e3-11: Place an order 58.9
- e3-12: Place an order 61.9
- e3-13: Show recommendations 120.1
- e3-14: Show recommendations 60.1

Promise (e3-08): Record orders in accounting within 120 s, from the order's confirmation. 75 orders confirmed while accounting was frozen: 75 recorded, 0 lost, 16 late (longest 150.3 s).

Predicted and measured, for every function the impact view expected a fault to reach (95th-percentile latency in seconds; failed attempts in percentage points above the baseline):

| Window | Function | Predicted | Predicted p95 | Measured p95, baseline then fault | Predicted rise in failures | Measured rise | Measured down |
|---|---|---|---|---|---|---|---|
| e3-01 | Place an order | slowed | 0.474 | 0.574 then 0.878 | 0 | 0 | no |
| e3-02 | Place an order | down | 1.674 | 0.527 then 1.921 | 0 | 0 | yes |
| e3-03 | Add to cart | slowed | 0.697 | 0.035 then 0.697 | 0 | 0 | no |
| e3-03 | Place an order | down | 1.394 | 0.189 then 1.603 | 0 | 0 | yes |
| e3-03 | View cart | slowed | 0.239 | 0.018 then 0.239 | 0 | 0 | no |
| e3-04 | Place an order | reached | 0.074 | 0.251 then 0.232 | 0 | 0 | no |
| e3-05 | Place an order | down | 1.074 | 0.184 then 1.251 | 0 | 0 | yes |
| e3-06 | Show ads | down | 10.000 | 0.024 then 10.040 | 99 | 83 | yes |
| e3-07 | Show recommendations | down | 10.000 | 0.030 then 10.025 | 96 | 83 | yes |
| e3-10 | Place an order | slowed | 0.074 | 0.089 then 0.096 | 10 | 10 | no |
| e3-11 | Place an order | down | 0.074 | 0.086 then 0.091 | 50 | 47 | yes |
| e3-12 | Add to cart | reached | 0.037 | 0.035 then 0.035 | 0 | 0 | no |
| e3-12 | Place an order | down | 10.000 | 0.075 then 10.042 | 25 | 50 | yes |
| e3-12 | View cart | reached | 0.019 | 0.012 then 0.017 | 0 | 0 | no |
| e3-13:both faults | Place an order | slowed | 0.474 | 0.090 then 0.475 | 0 | 0 | no |
| e3-13:both faults | Show recommendations | down | 10.000 | 0.029 then 10.025 | 96 | 100 | yes |
| e3-13:after the first repair | Show recommendations | down | 10.000 | 10.011 then 10.028 | 96 | 70 | yes |
| e3-14:both faults | Place an order | slowed | 0.474 | 0.088 then 0.490 | 0 | 0 | no |
| e3-14:both faults | Show recommendations | down | 10.000 | 0.029 then 10.029 | 96 | 71 | yes |
| e3-14:after the first repair | Place an order | slowed | 0.474 | 0.489 then 0.487 | 0 | 0 | no |

## Agent evaluation

| How the model answered | Correct | Median seconds | Output tokens per answer | Tool calls | Prompt tokens |
|---|---|---|---|---|---|
| Reading the plan's own documents | 19 of 36 (53%) | 79.2 | 10,055 | 0 | 67,578 |
| Reading the Slowest Link vault's notes | 36 of 36 (100%) | 38.8 | 5,702 | 0 | 421,062 |
| With the Slowest Link tools on Relate | 31 of 36 (86%) | 11.2 | 924 | 187 | 353,142 |
