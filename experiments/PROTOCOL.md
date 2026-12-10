# Experiment protocol

The experiments run the OpenTelemetry Astronomy Shop 3.1.0 (images `ghcr.io/open-telemetry/demo:3.1.0-*`) with its
standard compose files: `compose.yaml`, `compose.full.yaml`, `compose.observability.yaml` and `compose.extras.yaml`.
Each step's raw output is committed under `evidence/`.

## Order

1. **Plan frozen.** The plan's inputs (`sources/`) are committed before the shop first runs.
2. **E0, traces.** The healthy shop runs under its own load generator. Traces are exported from Jaeger, and each call
   between components is recorded with the journeys whose traces contain it.
3. **Predictions frozen.** For every fault in E1 and E2, each view of the graph (plan, architecture, evidence)
   predicts which journeys it reaches. The predictions are committed before E1 and E2 run.
4. **E1, stop tests.** Each component is stopped for a fixed window, then started again.
5. **E2, flag tests.** Each failure flag that targets a running service is turned on for a fixed window, then off.
6. **Score.** Each (fault, journey) pair is compared: predicted reached against measured affected.

## Measuring a journey

A prober replays each user journey of the shop's load generator through the front door (`http://localhost:8080`), at
a fixed rate, and records the status and latency of every request. A journey attempt fails when any of its requests
returns an error status or times out (10 s).

A journey is **affected** in a fault window when, compared with the baseline window just before it:

- its failure rate is at least 20 percentage points higher, or
- its 95th-percentile latency is at least twice the baseline and above 1 second.

The journeys are the shop's load generator tasks, with the same requests: `user_index`, `user_browse_product`,
`user_add_to_cart`, `user_view_cart`, `user_checkout_single`, `user_get_recommendations` and `user_get_ads`, one per
function of the plan. Checkout runs every 2 seconds, the others every second. The shop's own load generator is
stopped during E1 and E2, so the prober's traffic is the only traffic.

## Measuring the back-office functions

"Record orders in accounting" and "Screen orders for fraud" serve the orders the prober places. For each window, an
order placed in it counts as served when its id appears in the accounting ledger (`accounting.order` in
`astronomy-db`) or in the fraud detection log, checked 90 seconds after the test ends. The function is affected when
its served share is at least 20 percentage points below the baseline window's. A window in which no order was placed
cannot be judged, and that pair is left out of the score.

## Timings

- Stop tests: 40 s baseline, 60 s with the component stopped, then up to 180 s of recovery.
- Flag tests: 40 s baseline, the flag on for 76 s (the variant in `flags.csv`), then 60 s with it off.
- Between tests, every journey must succeed 10 times in a row before the next baseline starts.

## Recovery

After a stopped component starts again, the prober keeps running. A journey's **recovery time** is the time from the
start command to its first run of 5 consecutive successful attempts. A journey that has not recovered after 180
seconds is recorded as not recovered on its own; the app services are then restarted so the next test starts healthy,
and the restart is recorded.

## Faults

- E1 stops each of the plan's 20 components.
- E2 turns on the 14 failure flags in `flags.csv`. Each row names the component where the shop's code injects the
  fault. The flags file's other entries are left out: two target the agent service, which this compose set does not
  run, one controls telemetry content, and one makes the load generator flood the home page.

## E3: partial faults (fixed 9 December 2026, before any E3 test ran)

E1 and E2 asked whether a function **depends on** a component. E3 asks whether a fault smaller than a full stop takes
the function **down**. The faults are in [`e3_tests.json`](e3_tests.json): four slow components, three frozen ones
(their callers' connections stay open and get no answer), two frozen consumers, three failure flags at partial
strength, and one pair of tests that repair the same two faults in opposite orders. None of them ran in E1 or E2.

- **Injection.** A slow component: `tc qdisc ... netem delay` in its network namespace, from a helper container
  (`nicolaka/netshoot`), so every packet it sends leaves later. A frozen component: `docker pause`. A flag: as in E2.
  Nothing in the shop is changed.
- **Predictions frozen first.** [`e3_predict.py`](e3_predict.py) writes `evidence/e3-predictions.json` from the plan as
  committed with this section: for every scored window, the functions the evidence view reaches and the functions the
  impact view expects to go down. The file is committed before the first E3 test starts.
- **Timings.** 40 s baseline, then the steps at their offsets from the fault start (60 s for most tests, 150 s for the
  frozen accounting service, 120 s for the restore-order pair), then up to 180 s of recovery after the last repair.
- **Scoring.** Each window is scored like an E1 or E2 test: same prober, same baseline window, same bars (20 points of
  failed attempts; a 95th percentile at least twice the baseline's and above 1 second; 20 points fewer orders served
  by the back office, checked 90 seconds after the test).
- **Downtime.** For each function, the time from the fault's start (not from a repair or a restart) until it is back:
  the start of its first 5 good attempts in a row after its last bad one. An attempt is bad when it fails, or takes
  longer than 1 second and twice the baseline's 95th percentile.
- **A promise with a clock.** The frozen accounting test states a promise, every order recorded in the ledger within
  120 s of its confirmation, and the clock starts at the order's confirmation (prober start time plus latency). The
  ledger is polled every 2 seconds for each order's first appearance.

### How E3 ran (10 December 2026)

- **A healthy start.** product-catalog and checkout run with a 16 MiB `GOMEMLIMIT` and slow down when their heap nears
  it; a restart brings them back. Before every baseline, each journey's 95th percentile over the last 30 seconds must
  be under 0.5 seconds; if not, the runner restarts product-catalog (for e3-10 to e3-14, checkout too) and checks again,
  at most three times. Every restart is recorded in the test's timeline (`gate`). The gate looks only at the healthy
  shop, never at a fault window.
- **Flags.** Before a flag test, flagd is restarted so that it reads its file afresh, the file is written only when a
  flag changes, and the test runs only once flagd confirms the flag's variant (`flags_confirmed` in the timeline).
- **Scored windows**, from three sessions, each with its own prober stream: e3-01 to e3-09
  ([`e3/tests-01-09/`](../evidence/e3/tests-01-09/)), e3-13 and e3-14 ([`e3/tests-13-14/`](../evidence/e3/tests-13-14/)),
  e3-10 to e3-12 ([`e3/tests-10-12/`](../evidence/e3/tests-10-12/)). `python experiments/score_e3.py --run
  evidence/e3/tests-01-09 evidence/e3/tests-13-14 evidence/e3/tests-10-12` writes
  [`evidence/e3-results.json`](../evidence/e3-results.json).
- **The predictions file.** It was committed at `673e339` (23:58 CET on 9 December), before the first E3 test, and its
  SHA-256 was sent to four OpenTimestamps calendars. Bitcoin block 979483 (01:08 CET on 10 December) confirms that the
  file has not changed since ([`e3-predictions.json.ots`](../evidence/e3-predictions.json.ots); `ots verify` checks it).
