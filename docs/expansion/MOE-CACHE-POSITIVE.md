# Actual positive MoE cache evidence (C12-R4 partial)

Hosted b88ef96 (run 53027928289) observed all three explicit cache controls
and exact output [37009,730] with 1,320 direct expert matrix reads each.
Even at 32 MiB with prediction enabled, it observed no queued predictions,
bytes moved, cache hits or resident bytes. That is not positive cache
qualification. Five token positions (3 prefill, 2 decode) supply only one
phase-local post-minimum forecast opportunity per routed layer, because
forecasting occurs before observing the current route and the minimum is
two observations. The old receipt cannot identify the particular denial.
Predictions also require measured direct-over-resident savings, positive
expected value after movement/contention margins, budget and deadline.

This candidate adds counters for actual forecast windows, available expert
predictions, eligible parts, missing measured profiles, no positive
direct-read savings, combined transfer/cache policy refusal, already-ready
parts, queued/refused and completed/expired/cancelled transfers. It changes
no thresholds, forecast semantics, policy admission or scheduling defaults.

A separate strict hosted test uses the same official artifact and eight
repeated prefill positions plus bounded output. It compares zero cache to
256 MiB prediction-enabled, exact committed IDs, actual bytes and hits.
A second explicit diagnostic performs sixteen planned repeats of one actual
routed-layer input. It may warm at most one range selected by the real
router, only after real calibration and existing measured-cost admission.
It reuses the production verified provider and actual layer math, requires
at least fifteen real cache hits and bit-exact repeated output coordinates,
and preserves the source. This is a known repeated demand, not predictive
prefetch, a full-graph acceleration claim or fabricated reuse. The hosted
gate reports both qualifications separately; either missing positive result
keeps the combined gate held (exit 2), retaining the actual observations.
