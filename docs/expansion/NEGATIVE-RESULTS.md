# Measured negative optimization results

Keep rejected experiments reproducible and separate from qualified defaults.

## Exact binary16 sign-bit shortcut (2026-12-31)

Candidate modified only CPU binary16 scale decode: compose sign bit directly
for normal values, and OR the sign bit into the exact subnormal float value
instead of multiplying by ±1. It passed every one of the 65,536 encoded
half patterns against prior finite conversion or nonfinite rejection.
Built actual native candidate, no model/quantization change.

On the same pinned TinyStories exploratory 43-ID, eight-generated-token
resident HTTP benchmark with one CPU affinity and alternating three-way
order, baseline and candidate and pinned llama.cpp matched all five
measured token outputs plus warmup. However baseline median was 156.612 ms,
candidate 220.470 ms, paired median latency change **45.18% slower** (reduction
-45.18%). All five pairs slower. Host load is uncontrolled; exact reasons
for the regression not established. The local optimization gate failed.
Candidate discarded; existing conversion implementation retained. See
[raw negative receipt](../evidence/sprint-19-rejected-f16.json).

Do not retry this identical approach without new profiling evidence.
