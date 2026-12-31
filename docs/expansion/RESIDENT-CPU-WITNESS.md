# Narrow matched resident CPU completed-task witness

Base develop `63a2fe716e71fa73cf7b81b7771a4060b8b62a0f`. ALTRA's
engine remains BLOOD. This deliberately closes only one missing measurement
boundary, not the whole S18 laptop/sustained/performance gate.

Both resident server processes loaded the exact TinyStories Q8_0 model hash
`2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6` before
the measured interval. Pin both child processes and Python client to the same
one logical CPU; sequential request order; per frozen profile, one warmup plus
five measured pairs with alternating order. The same client monotonic clock
starts immediately before the HTTP request and stops after the fully parsed
response. Startup, model hashing, readiness, and process shutdown are outside
this matched boundary for both engines. All raw IDs, fixed output counts, exact
artifact identities and pinned llama.cpp build 13368 commit 7b923e60a, returned
greedy settings, no prompt cache, and stable before/after hashes were checked.
ALTRA fresh request state, llama.cpp actual cache_n=0. Both completed cleanup.
OS page cache and host background load are uncontrolled. Different
HTTP response payload shapes and numerical kernels remain explicit;
no engine internal-phase comparison, speed ratio or winner is emitted.

The default scalar resident path failed exact token quality on every held-out
case (0/5), retained in `resident-scalar.json`. Its two other cases matched
5/5 each. The explicitly selected q8-activation-compatible raw route
`serve-local-q8a` passed all 3 warmups and 15/15 measured comparisons.
The native route uses existing `.X86Q8Activation` arithmetic; the ordinary
`serve-local` and existing OpenAI text/stream paths remain F32 scalar.
The metadata model backend identifies the native raw route. Actual
loopback HTTP, OpenAI subset and SSE tests also passed on the new binary.

| Frozen prompt | ALTRA median (ms) | llama.cpp median (ms) | ALTRA min–max (ms) | llama.cpp min–max (ms) | exact |
|---|---:|---:|---:|---:|---:|
| BOS | 160.660 | 23.546 | 144.867–182.647 | 20.125–26.981 | 5/5 |
| Once upon | 209.938 | 32.587 | 189.267–291.075 | 27.003–40.105 | 5/5 |
| Held-out raw | 182.190 | 24.775 | 179.354–259.427 | 24.186–28.213 | 5/5 |

These observations show ALTRA is slower on this tiny CPU reference task and
host; do not extrapolate to a model family, laptop, sustained load or GPU.
The raw receipt includes medians, MAD, all pair measurements, both outputs,
pinned library SHA identities and cleanup status. Scalar binary SHA
`96e7d9698e5ad668ad90a5117e3655359fdb876907a1f26b5c9fea55df23dfc5`; opt-in
candidate SHA `70d186bcdf79027b4cc4d23cd53d3de580716600e97af24157afbb7b22b1ef95`.
Paths in retained copies redacted. No model weights or keys in receipts.

Reproduce on the same supported Linux CPU class:

```sh
blood build -o /absolute/altra
python3 tests/qualify_resident_cpu.py \
  --altra /absolute/altra --server /pinned/llama-server \
  --model /exact/stories15M-q8_0.gguf --mode x86-q8-activation \
  --repeats 5 --output /new/report.json
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

All 26 independent harness tests passed including six new tests for missing
pairs, quality/identity mismatch, timing, warmup, startup/cleanup and gate
classification. Source check/build passed. Whole v8 acceptance and physical
GPU, long-context, sustained, energy and actual laptop qualification remain open.
