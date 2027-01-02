# Native local benchmark

The built-in `bench-native` measures actual graph steps, not a synthetic kernel,
external process benchmark, or an inferred speedup. It supports the exact
pinned TinyStories and Qwen2.5 CPU artifacts with their admitted native paths.
Use disposable raw token IDs; benchmark output deliberately records exact input
and output IDs for reproducibility. No file/network history is created.

```sh
altra bench-native tiny /local/stories15M-q8_0.gguf \
  2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 \
  128 4 2 2 json scalar 1 9038 2501 > tiny-native.json

altra bench-native qwen2 /local/qwen2.5-0.5b-instruct-q8_0.gguf \
  ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e \
  128 4 2 2 csv q8zen4 9707 271 > qwen-native.csv
```

Arguments are model kind, exact local model path and SHA, configured context,
maximum output tokens, repeat count, warm offered clients, output format,
arithmetic mode, and actual raw IDs. Bounds: 1–64 prompt IDs, 1–16 output,
1–5 repeats, 1–2 warm clients, total within requested context. Tiny reserves
its fixed 128-token native state, scalar or fast; Qwen2 uses its exact native
q8zen4 streaming graph and explicit context 1–128. The configured context is the
actual graph allocation, not a model-card maximum. Greedy is deterministic and
uses no random seed; the report explicitly marks seed unused. Model identity,
shape and resource admission remain mandatory. An early EOS is recorded,
never padded with fabricated output. Invalid arguments refuse before mapping;
failed admission/inconsistent outputs return exit 2; completed samples are not
silently replaced by new values.

## Measurement boundaries

Each repeat creates a new mapping, verifies exact artifact and initializes the
native graph, then runs one cold model request. Cold means a newly admitted
model in this benchmark process, **not** a flushed OS page cache, power cycle,
or guaranteed cold disk. It includes actual model setup and hash verification.
The warm batch reuses that admitted mapping and graph but each request obtains
fresh KV/state. No persistent KV or prefix reuse is assumed.

With two warm clients the native task scheduler runs two independent submission
tasks; their requests enter an in-process FIFO batch with measured real arrival
and dispatch timestamps. One graph consumer serves each request serially. This
exercises offered concurrent work and real queue wait, not parallel graph
execution, network transport, or measured physical producer overlap. Single
client is available where two task workers are not supported; if two are
requested but unavailable the command refuses, rather than pretending.

Each raw sample records model setup, queue wait, state setup, prefill,
first token ready, subsequent decode intervals (one per additional committed
token), decode aggregate, actual request elapsed and end-to-end submission
elapsed in monotonic nanoseconds. First token includes state initialization,
actual prompt graph work and first greedy selection; it is not first displayed
character/HTTP arrival. Cold and warm submission timings include model setup
or queue wait respectively. The report includes exact binary SHA, byte size
and descriptor identity scope, OS/architecture, model hash, prompt/output IDs,
arithmetic, context, repeat and queue settings, and actual completion reason.
CSV preserves the same per-sample fields, with semicolon-separated lists and
empty seed. It is an independently executed format, never a fabricated copy of
another run's timings. Raw samples are intended for reproducible offline
analysis, not benchmark victory claims.

`tests/verify_native_benchmark.py` runs the native workflow against exact
local models, compares every output with the separate ordinary `generate`
command, verifies queue wait and timing identities, checks two prompt lengths
and different output/context options, verifies both machine formats and tests
negative identity/configuration. Real HTTP queue behavior, official model
quality, physical GPU/CPU hybrid, power, thermal and matched competitor
performance are separate qualification cells. Existing frozen `bench`,
`external-bench` and comparator profiles remain unchanged.

## Opt-in observed process telemetry

Use `json-telemetry` instead of `json` to add read-only sampling at before,
loaded-after-warm (once per completed repeat, while the model is retained),
and after-close boundaries. The default JSON and CSV wire contracts are
unchanged. Sampling is deliberately outside the timed graph intervals.
Linux observations come from procfs/sysfs: RSS, peak RSS, PSS, swap PSS,
allowed logical CPUs, conservative available RAM, process read and context
switch counters, and **main-thread** scheduler runtime/wait/timeslices.
They are not estimates of physical CPU utilization or storage device latency.
RSS and VmHWM are raw kernel observations, not exact allocator counters;
raw decreases are preserved rather than silently clamped.
Top-level powercap domains remain separate; ambiguous/reset/wrapped readings
are null, never added together. Thermal zones are raw OS-reported observations;
missing energy/noise/GPU transfer or isolated kernel timing is explicitly null.
Graph counters aggregate completed samples only, with actual prompt/decode
operations and real queue delays; no persistent prefix cache exists in this
benchmark. This is neither a device energy claim nor model speed victory.

`tests/verify_benchmark_telemetry.py` independently observes the actual
child process mapping and RSS, compares ordinary model output, validates
counter and timing conservation and sensor unknown semantics. Physical
laptop, GPU, acoustic and hardware-counter qualification are separate.

The opt-in `measurement_contract` separates the expected model SHA-256 (the
input) from the digest verified across a complete, consistent run. On refusal
the latter and both rate bases are null, even if some requests finished.
Cold/warm bases report separate actual prompt, generated and post-first decode
token counts and sums of their matching intervals. Single-token output has
zero decode tokens and zero decode time; no decode rate can be inferred.
These are per-request sums, not concurrent wall-clock throughput. The
legacy `model_sha256` field remains the expected digest in all formats.
The largest observed boundary PSS is labeled as such; it is not a true
process-lifetime PSS peak. Per-process VRAM, peak VRAM and unsampled peak PSS
are null, with device-memory sampling explicitly false.
