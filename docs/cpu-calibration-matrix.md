# Local CPU kernel calibration receipts

The native BLOOD CLI records a bounded calibration of an exact tensor-row prefix of a trusted local GGUF, using deterministic synthetic activations. It does not benchmark full-model generation or predict laptop performance.

```sh
mkdir -m 700 /absolute/private/calibration
altra calibrate-cpu-matrix /absolute/model.gguf <trusted-sha256> token_embd.weight 256 1 decode-matvec simd /absolute/private/calibration/embed-256.altra-cpu-calibration.json
altra check-cpu-matrix /absolute/private/calibration/embed-256.altra-cpu-calibration.json /absolute/model.gguf token_embd.weight 256 1 decode-matvec simd 288
```

Use the actual tensor width in the last argument. A successful calibration publishes the same canonical receipt to stdout and a new mode-0600 file. It never overwrites an existing record. The immediate directory must be private and symlink ancestors are refused.

| Phase | Candidate | Reference | Admitted packed formats | Workers |
|---|---|---|---|---|
| decode-matvec | scalar | scalar | F32, Q8_0, Q4_K | 1 |
| decode-matvec | simd | scalar | Q8_0 | 1 |
| decode-matvec | parallel | simd | Q8_0 | 2–8, subject to current affinity/quota/pool/row constraints |
| prefill-batch4 | tiled | repeated scalar | Q8_0, Q4_K | 1 |
| prefill-batch4 | tiled-simd | repeated simd | Q8_0 | 1 |

Rows 1–1024, width 1–8192; quant blocks must align. No unknown format, big-endian model, GPU backend, hidden worker clamping, or unsupported phase is admitted. The sampling interval excludes artifact hashing, setup, warmup and receipt publication. A failed measurement publishes no receipt.

Each receipt stores five chronological monotonic-interval samples per lane following one warmup pair. Order alternates. Scalar/SIMD numerical comparison uses an explicit relative-or-absolute tolerance of 1e−4; parallel and tiled comparisons use exact F32 bits. The recommendation requires numerical agreement and the maximum candidate duration to be less than 95% of the minimum reference duration. Otherwise retain the reference. Minimum/median/maximum are derived from raw samples. This is a deliberately conservative observed-run rule, not a population confidence interval.

The exact model SHA, executable SHA, observed hardware-class SHA and ISA flags, tensor, width, rows, type, requested/admitted workers, phase, candidate, and UTC timestamp are recorded. Readback checks exact shape, phase, worker, executable, hardware and model identity; it returns an explicit historical median and recommendation with receipt digest. A new calibration can differ due to scheduling, cache state or background activity. Historical costs are **not automatically applied** to the whole-model scheduler and never override current resource admission. There is no GPU, power, energy, whole-model quality or long-running thermal qualification implied by these records.

## Execute an explicitly approved measured operator plan

```sh
altra execute-cpu-matrix /absolute/private/calibration/embed-256.altra-cpu-calibration.json <trusted-receipt-file-sha256> /absolute/model.gguf token_embd.weight 256 1 decode-matvec simd 288
```

The trusted receipt SHA is the hash of the complete receipt file (not just its
payload). The operator is dispatched according to the same five-pair
selection rule and its sample-derived median cost. The receipt must be from
the currently observed UTC hour and not the future; executable, model,
observed hardware/ISA, worker bounds, tensor prefix, packed format, width,
phase and mode must match. A live reference execution verifies finite output
and numerical parity before the actual selected output fingerprint is
reported, together with the raw five selected cost samples and elapsed
dispatch duration. Changed inputs, stale or mismatched receipts, unavailable
resources, cancellation and parity failure refuse rather than silently using
historical measurements. The command has no model or calibration-file side
effects and is explicit opt-in.

This is a measured **operator** scheduler on exactly the benchmark's synthetic
activation workload, not evidence of calibrated whole-model scheduling or
accelerator performance. The receipt does not predict the duration of other
input distributions, shape classes, layers or cache states.
