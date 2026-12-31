# Completeness sprint 01 (31 December 2026)

Original baseline: `d334aaaed76375dbe721cb63cc13f2dc3c83d26d`. Scope: approved 180 bundles, working toward completeness without conflating scalar row correctness, real model execution and actual device support. All engine, runtime, codec, CLI, parser, HTTP and evaluation source is BLOOD; independent reference orchestration is a test harness, not a runtime dependency.

## v8 repair and qualification

- TinyStories original F32 activation modes preserved. New `run-ids-q8a` explicitly uses comparator-style x86 Q8 activation arithmetic. 15/15 measured frozen TinyStories pairs and three warmups matched pinned official llama.cpp b13368. Original manifest remains unchanged. Quality only, no comparable speed boundary.
- Dense `lfm-run-ids-compat` explicitly selects Q8 activation lane-order arithmetic plus comparator-style RMS rounding. All 10/10 measured pairs (five BOS, five Hello) and two warmups matched in isolated actual native runs; separate arithmetic state prevents checkpoint or GPU mode mixing. Full logit equality is not established.
- Stochastic trial: exact finite integer categorical rejection law over 441 distribution pairs; actual LFM target-only, forced accepted and rejected proposal steps. Explicit serial trial, not grouped acceleration.
- Quantized KV: actual dense prefix trial Q4 changes greedy output; Q8 matches one trial only. Keep exact F32 state default.
- Explicit host transfer overlap probe: real disjoint model ranges, exact digest and computed foreground output, 5 joined worker runs each. Tiny 3/5 and dense 4/5 positive measured overlap intervals; both 3/5 faster under warm OS cache. No SSD throughput, GPU overlap or automatic policy qualification. Worker admission bounded, cancellation/fence/digest preserved. Sync default.
- Actual cloud OpenCL: no platform, zero devices. `gpu-qualify` refuses unavailable hardware; generic GPU enumeration alone remains not a pass. Whole official MoE file cannot fit remaining storage. Physical hybrid/laptop sustained, battery/energy, full-model MoE and broader competitor gates remain open.

## 180-bundle expansion increment

- GGUF v2/v3 LE plus v3 BE header preflight; real TinyStories 4-shard structure and per-shard SHA checked independently. Shard and BE execution remains refused.
- Safetensors bounded single-file structural preflight; no converter or model import claim.
- 32 scalar row codecs with independent pinned GGML b13368 golden blocks (F32/F16/BF16; Q4/5/8, K, IQ, ternary and float formats). Native `quant-formats` and `quant-row` expose reference row operations. Existing exact graph validators retain their numerical/shape contracts; this is not 32 whole-model formats or GPU support.
- 9 scalar row encoders and overflow-safe size estimates; byte-exact independent reference for tested quantized blocks and conversion witnesses. No K/IQ encode or whole model conversion.
- Unified CPU `generate`, strict profile options, `model-info`, `plan`, `tokenize-model`, `detokenize`, `score`, `verify-model`, `doctor`, `capabilities`. Context explicit up to existing 8192 state cap for the dense path; memory plan is an estimate, not admission or full advertised model context proof.
- Explicit seeded sampler with stop bytes, core sampling filters/penalties/bias, token output and logprobs. Verified real Tiny and LFM same-seed runs; unsupported advanced grammars and sampler methods remain open.
- Native authenticated loopback HTTP service for fixed TinyStories CPU reference: actual raw-token requests, connection cap, request bounds, timeout, no cloud fallback. Custom API, not OpenAI/Anthropic, no streaming or general model lifecycle.
- The [acceptance ledger](ACCEPTANCE.md) is a strict bundle inventory. Partial rows include earlier v8 work; they are not new completed requirements. Full acceptance is not declared.

## Reproduce

```sh
blood check
blood test --engine native
blood build -o /tmp/altra
python3 -m unittest discover -s tests -p 'test_*.py' -q
python3 tests/verify_local_http.py /tmp/altra /absolute/stories15M-q8_0.gguf
```

See `../QUALIFICATION-MATRIX.md` for the original benchmark protocol. Run the explicit arithmetic selector only for its registered model and one worker. Keep raw comparator reports with exact artifact hashes and case IDs. No public release, weights or tags are part of this development increment.

## Integrated qualification

Candidate binary SHA-256 `c8227d63d942ab00baa41c02179eaca6d65d511794e93e8d4301517c045a0b79` (Linux x86_64, BLOOD 0.0.28).

- Native check/build passed; **277/277** native tests passed. Independent Python harness **19/19** passed. Lint returns 1 with existing and new unused/advice warnings; not reported clean.
- Integrated TinyStories and dense compatibility held-out raw outputs matched their isolated reference runs, including unified `generate` explicit mode. Native row decoding, row encoding, strict config, native SHA, GGUF metadata, teacher-forced scoring and repeat seed output exercised via compiled CLI.
- Integrated HTTP: 14 actual connections, loopback-only; 5.020s absolute stalled-header timeout, expected 200/401/400/404/413/408 responses, abrupt disconnect recovery, two exact independent 8-token inferences, clean exit and no secret in logs.
- Integrated signal/deadline cancellation and clean restart passed ([evidence](../evidence/sprint-06-cancel.json)); fresh local archive same-binary reproducible packaging and exact model generation passed ([evidence](../evidence/sprint-06-package.json)). Archive 1,191,547 bytes; no weights; independent compiler rebuild reproducibility not established.
- Cloud GPU gate returned exit 2, hardware-unavailable with zero OpenCL platforms/devices.
