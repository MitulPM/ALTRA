# Big native sprint — graph, routing, persistence and measurement

The earlier [sprint 3](sprint-03.md) evidence remains historical. This checkpoint is development software, not production acceptance. Model weights are never included.

## Integrated CPU and graph

- Compiled model-bound LFM graph validates the source mapping once, resolves shapes and packed spans, then uses layer descriptors per token. Normal, prefill-head elision, trace and explicit offload share the checked state transition.
- Actual LFM2.5-2.6B Q8_0 prompt IDs [124894,35808] generated [585,1278,1278] on fixed SIMD, optimized prefill, compiled graph and fused 4-worker FFN. The [124894] compiled parallel prompt generated [124894,72,585]. These are short continuations, not full quality certification.
- Actual paired LFM prefill experiment: one output token, two prompt IDs, five alternating measured pairs and two warmups, all outputs matched exactly. Prior-build full-head median 7.035 s vs head-elision median 5.512 s (startup included, uncontrolled cloud load/page cache); p95 10.604 s vs 6.822 s. No universal speedup claim.
- Actual auto CPU policy selected the paired FFN on one calibration of official packed weights: separate 2,082,072 ns, paired 896,587 ns, exact outputs. It selected four-worker ceiling and emitted the same raw Hello continuation. Pair selection is gated by measured benefit at operating worker count.
- Prior-build phase measurement for 2 prompt IDs + 3 output tokens, 4-worker SIMD CPU: setup 9.365 ms, prefill 2.8423 s, first token ready 2.8518 s, next-token compute 1.324 s and 0.712 s, in-process total 4.888 s, observed process peak RSS 2,879,393,792 bytes. Energy unknown. One run with process-local timing, no comparison ratio.
- Per-layer timing is redacted by default; critical-path estimator serializes unless simultaneous costs are independently qualified.

## Native checkpoint and restart

Actual LFM checkpoint saved to a dedicated mode-0700 disposable directory at revision 1; restarted process reused exact one-token prefix (computed=0), emitted [124894,72] and saved revision 3. Independent lane compared next logits bitwise to fresh actual two-token prefill. Duplicate save and incompatible precision were refused in the lane. SHA-256 detects corruption, not authentication; expected revision must be supplied. No automatic rollback detection or untrusted-writer guarantee. Checkpoint files contain token IDs/state; explicitly opt in and protect directory ancestry.

## Host transfers and actual routed FFN

- Real range probe consumed 69,632 packed bytes across two LFM embedding ranges; mandatory before speculation, verified byte and CPU result equality. Prior integrated measured serial execution times 40,380 ns + 24,706 ns (verification and bookkeeping included; not storage bandwidth or overlap).
- Capacity-matched replay accepts numeric trace input with synthetic vs caller-attested label; LRU, frequency, cost, protected-cost and bounded exact oracle. Synthetic smoke is not MoE performance evidence.
- Official [LiquidAI LFM2-8B-A1B GGUF](https://huggingface.co/LiquidAI/LFM2-8B-A1B-GGUF) Q8_0 revision 145e98524a2ed11d35a45e0080febcee063749b6, declared 8,868,428,480 B. Header and selected payload requests returned identical revision and linked ETag 3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20; no full-model SHA validation claimed.
- Header-only inspection verified all 22 routed layers; each of three matrices has 32 expert ranges, each 3,899,392 B. Actual routed layer 2 uses native sigmoid selection with expert bias, unbiased normalized weights and SwiGLU. Fifteen scoped official weight requests fetched 47,063,168 B (norm, gate, bias and four experts' three matrices). A sparse disposable artifact held only required official ranges; other regions are holes, NOT a complete model.
- Independent native witness selected [27,6,30,29], weights [0.26370689,0.26172966,0.24335538,0.23120806]. File-backed probe read 51,257,472 B including 4 MiB header; largest range 4 MiB. All 2,048 output floats compared to independent NumPy dequantized FP32 reference: max absolute error 9.78e-9, MSE 8.07e-18. No full generation or performance result inferred.
- A single regular file descriptor is read in bounded ranges, with stat before/after. Snapshot consistency is not cryptographic range verification without a trusted range digest. Expert cache is a separate working executor; full MoE graph/cache/prefetch integration remains unfinished.

## GPU and thermal boundaries

Explicit LFM offload runs compatible packed matvecs through bounded GPU chunks or fixed mixed row partitions while normalization, attention and recurrent state remain CPU. It refuses here due to no OpenCL platform; no silent CPU replacement. Actual GPU device, topology, driver, performance and numerical output need laptop proof. Resident cache owns two bounded tensor slots, connected to model-range probe, not graph-wide residency. Read-only domain telemetry refuses overlapping energy sums and treats ambiguous wrap/reset as unknown; battery/pressure advice only changes application worker ceilings. No OS policy writes.

## Independent comparator

Official pinned llama.cpp server b13368 quality harness (Python independent test oracle, not runtime) performed 15 measured pairs over three TinyStories prompts plus three warmups. Two prompts matched all 10/10 measured pairs. Third [1,306,1724] diverged 5/5: ALTRA scalar, fast and independent NumPy reference agree on [471,278,8760,29889,739,471,263,1407]; llama.cpp [471,14610,3026,13,3421,5637,471,11223]. Oracle second-token margin 0.0270395; plausible numeric/activation-precision difference, not isolated. Full exact-token gate correctly fails. Fresh-process ALTRA and resident llama server phase timings remain separate, no cross-boundary speed claim. No server prompt cache reuse observed.

Original v8 plan and all 18 specs remain unchanged; acceptance stays open.

## Final combined verification

BLOOD check passed; **130/130 native tests passed**; build passed. The final binary SHA-256 was 089d177a44f19cc96ee9660d78bdc27b5c7bb920833ed2cde94488acd52ae881 (1,271,664 bytes). Five independent comparator-harness tests passed separately.

Final integrated MOE header inspection verified all 22 routed layers from the extracted 4 MiB official header range. Actual integrated layer probe used the sparse selected-range artifact and read 63,840,384 B including its 16 MiB header read, selected exactly [27,6,30,29] with matching weights, produced width 2048 and finite sum -0.29078167846091674. This is not a full-model run. Final fused dense LFM returned the same three reference tokens. Final phase profile for one prompt token/three output tokens (4-worker SIMD) recorded setup 13.705 ms, prefill 970.863 ms, first token ready 984.708 ms, in-process total 3.262 s, process peak RSS 2,879,418,368 B, energy unknown. Driver and full-LFM hybrid probes returned explicit unavailable (exit 2).

No smoke result from the cloud substitutes for actual laptop qualification.

Final local development archive (644,962 bytes) was created and checksum verified after extraction; independently extracted executable generated TinyStories output. Combined lint recorded 35 warnings and 10 advisories, primarily unmapped exports/style/large descriptors; native build and tests passed, lint is not a green whole-engine gate. No published release.
