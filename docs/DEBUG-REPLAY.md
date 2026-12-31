# Bounded native CPU debug snapshots, replay and profiling

These diagnostic commands are **explicit** and read-only with respect to model
files. The first qualified graph is the exact pinned TinyStories Q8_0 artifact
(SHA-256 `2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`),
with scalar or fast F32 CPU arithmetic, 1–32 raw prompt IDs and 1–8 output IDs.
No model loading from remote sources, arbitrary executable, hidden CPU/GPU
fallback, shell evaluation or default trace is used. The observed hardware
identity uses the existing Linux CPU-affinity class witness; unavailable
identity refuses. Other hardware and architectures remain separately qualified.

## Capture and replay

Create an explicit private receipt using a private parent and shell umask:

```sh
umask 077
altra debug-snapshot /absolute/stories15M-q8_0.gguf MODEL_SHA 3 scalar 1 9038 2501 > /absolute/private/snapshot.json
sha256sum /absolute/private/snapshot.json
altra debug-replay /absolute/private/snapshot.json SNAPSHOT_SHA /absolute/stories15M-q8_0.gguf 1 9038 2501
```

The versioned canonical JSON binds exact model, native executable, observed
hardware class, arithmetic mode, input/output counts, input/output SHA-256 and
two actual state boundaries: prefill and final. At each boundary the native
tool hashes committed position, full fixed-capacity key and value F32 arrays
in little-endian bit representation, and all 32,000 F32 logits. The final state
is after the prompt and all generated IDs except the terminal predicted token,
matching ordinary autoregressive decode. Replay requires the same input IDs,
receipt bytes and separately supplied receipt SHA; reruns the graph from empty
state and compares exact prefill/final state, logits and output digests. A
canonical-but-forged state hash cannot authorize a successful replay.

The receipt does not store raw prompts, generated IDs, KV bytes, logits,
paths, credentials or device serials. A digest is not anonymization: short
or predictable inputs can still be guessed against it. Keep receipts
private. Replay rejects non-private or symlinked receipts, changed model,
executable or observed hardware, wrong IDs, unknown/altered schema and
oversized or out-of-bound inputs. It writes no receipt or model itself;
stdout is the explicitly requested artifact.

This is **debug state fingerprint/recomputation**, not raw state restoration
or an alternate generation engine. Existing `lfm-checkpoint-save` and
`lfm-checkpoint-resume` are the separate raw state checkpoint operations
already exercised by the original LFM restart gate. This tool provides exact
Tiny state diagnosis without exporting private state bytes.

## Profile a bounded real workload

```sh
altra debug-profile /absolute/stories15M-q8_0.gguf MODEL_SHA 3 scalar 1 9038 2501
```

The tool maps and verifies model SHA once, then runs two independent empty-state
CPU executions: untraced baseline followed by traced. Exact state/logits/output
fingerprints must agree before any success report. Each execution has at most
32 prompt IDs and eight generated IDs, two fixed state/logit checkpoints, fixed
capacity state arrays, one setup/model digest, and bounded timing output.
Only the traced run records at most eight per-output clock stamps, with no
per-token filesystem reads, GPU enumeration or memory sampling. Model setup
and actual hash cost are reported separately from compute boundaries. The
reported extra traced compute time is the nonnegative observed difference in
one paired local run, not a statistically controlled speed/overhead guarantee;
second-pass cache warmth and host load can change timing. The instrumented
diagnostic deliberately performs two executions and does not change ordinary
generation. There is no hard wall-clock guarantee.

GPU enumeration distinguishes no OpenCL platform/device from unsupported or
failed observation and an available-but-unqualified reported OpenCL GPU.
The native route performs zero GPU operations and zero transfer bytes, with
GPU timing null (not zero measured latency). This is not proof that all physical
GPUs are absent: it is a bounded OpenCL observation. CPU executed step count is
actual; optional process RSS/PSS values are sampled once at the boundary and
unavailable values remain null. No physical GPU execution is claimed.

Run `python3 tests/verify_debug_snapshot.py /absolute/altra /exact/stories15M-q8_0.gguf`
to verify actual scalar/fast state replay, independent output digest calculation,
wrong inputs/affinity/receipt digest/forged state refusal, private receipt and
bounds, exact two-pass profiling, hardware-observation semantics and unchanged
original model. Tests require two available CPU-affinity classes.
