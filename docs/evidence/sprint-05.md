# Frozen scope implementation sprint — actual and conditional evidence

The [requirement trace](../REQUIREMENT-TRACE.md) maps all 112 original acceptance IDs. It does NOT mark 112 passed. All production runtime code remains native BLOOD, with Python used only as an independent qualification/oracle tool. No weights are shipped.

## Actual model and native operator evidence

- Actual LFM2.5-2.6B Q8 system SHA-256 identity matches the pinned official artifact: 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9, 2,874,779,648 bytes, GGUF v3, 266 tensors. Template SHA ea663864491de7ade391839479860ca95541f892f72665c73251fbd4643b1bef. Prior identity measurement parse 275.1 ms and full hash 8.33 s on this contended cloud host.
- Actual native paged dense prefill/verified grouped proposal: initial [124894] with proposal [124894,72] committed [124894,72,585], two accepted, no replay, equal target-state logit array to serial target verification. Wrong [124894,10] caused replay and committed [124894,72], one accepted, equal target/state logits. Fixed batch 2 on prompt [124894,35808] yielded [585,1278]. No speculative performance winner claimed.
- Native packed batched Q8/Q4 operator tests are bit-exact against their independent per-token reference. Isolated measured shape witnesses showed 4-token crossover improvement on this cloud, not full-model acceleration; numerical policy and exact check control selection. Dense actual long-context capacity is capped at 8192 with paged admission; full long-context model quality remains unqualified.
- Optional actual Q4 KV codec/round-trip trial: one prefix token, 4,608 B encoded payload versus 32,768 B native KV payload, next-logit max absolute difference 0.42756033, same greedy for this one observation, reconstructed trial slower. No production quantized KV mode enabled, no claim of realized runtime memory savings.
- Full Unicode category projection plus plain multi-turn pinned LFM template: 127/127 independent actual official llama.cpp comparator comparisons in the tokenizer lane (112 full-Unicode cases/round trips + 15 genuine Jinja multi-turn comparisons; explicitly controlled BOS and no-prefill/no-reasoning-preserve settings). Tools/other templates/shards explicitly refused.
- Full pinned official LFM2-8B-A1B CPU graph source validates all 24 native layers, 22 routed, 2 dense, six attention, 256 tensor descriptors. Complete synthetic hybrid graph tested versus an independent NumPy implementation; transactional failed budget retry and grouped prefill/state/logit equivalence. Full run requires the actual 8,868,428,480-byte artifact and official model SHA. A partial sparse artifact is refused, not presented as model generation. User must obtain official artifact and qualify it.
- Trusted selected-range runtime from actual official layer proof: 47,063,168 bytes across selected expert tensors; all 2048 output values match independent NumPy within maximum absolute error 9.78e-9. Explicit hybrid attempt made six CPU fallback pairs; zero GPU execution. Runtime now includes measured CPU/transfer costs, phase-local forecasts, safe mandatory upgrade/cancel/duplicate suppression, grouped and cache paths.

## GPU, scheduler, thermal and memory

Native OpenCL Q8_0/Q4_K packed shader source compiled under Clang OpenCL syntax, focused lane tests 25/25 including linear owning multi-resident state and >2 GiB budget fit logic. Cloud loader reports no platform, so physical device arithmetic, simultaneous execution, full resident allocation and performance remain unknown.

Actual CPU graph-auto calibrated 3 samples, GPU and hybrid candidates returned failure with zero samples, selected CPU and returned target token 124894. Source implements static streaming, row hybrid, independent expert pairs, resident and full multi-tensor residency when actual device and host admission fit. Per-shape model calibration and exact full-step trial prevent unverified automatic device choice. Explicit CPU fallback reports actual CPU rows. Source includes adaptive hot-set setter and per-layer expert planner, but no physical device claim.

Read-only thermal/energy domain probes preserve unknowns. Measured latency/cap and worker controls do not change clocks, fan, voltage or OS policies. Actual package/RSS/profile observations below are cloud only. UMA direct access remains unqualified; conservative memory admission is preferred to guessing physical topology.

## Reliability and qualification

- Prior combined native tests 174/174, independent benchmark parsers 16/16. Cooperative actual TinyStories disposable signal test: loading SIGTERM exit 143 zero emitted, prefill SIGTERM exit 143 zero emitted, decode SIGINT exit 130 exactly one emitted token [263], cleanup reported released; deadline exit 124 no token, clean restart produced eight oracle tokens and original model SHA unchanged.
- Reproducible packaging test with two independently assembled archives from the same compiled binary passed, archive SHA identical; extraction, SHA256SUMS and actual eight-token generation passed. This does not assert independently reproducible compiler builds.
- Actual short controlled sustained-harness smoke on TinyStories (3 s target per condition, 4 MiB page-touched pressure and 10% CPU duty): 20 measured paired runs (11 normal, 9 pressure), 40 exact observations against frozen independent reference, all passed. A genuine >=10 minute workload is implemented but not claimed to have run here.
- Exact external comparator is not green: earlier TinyStories gate 10/15 measured matches, 5/15 deterministic divergence. New pinned dense strict smoke 4 successful paired observations, no cache hits: BOS [124894,72,585] matched twice; Hello input [124894,35808] produced ALTRA [585,1278,1278] vs comparator [585,22,358] twice under the pinned f32-KV/batch32/no-cache settings. Different configuration from earlier short witness; cause not isolated. This is a quality failure, NOT a speed comparison.
- Actual official full MoE comparator manifest correctly reports model missing. No model automatically downloaded. Fresh-process and resident-server timings remain separate. The actual laptop, dGPU/UMA qualification, sustained thermal/power regime and comparable competitor performance remain unavailable.

Original plan SHA-256 838f00067bb671bebf46913b41b51570301f3f575622295e4963b16988284fb6 and 18 individual source hashes recorded in the trace. No release, main change, model binary, or published hardware/performance claim.

## Final integrated build and smokes

- Final central combined check/build: native **181/181 tests passed**; independent Python harness regressions **16/16 passed**. Native executable 1,831,280 bytes, SHA-256 db7284d615fd6c09afe69ae94bb6170068a2616c6210e51b6f42fbe513918e4e.
- Actual final dense causal 2-token batch continued [585,1278]; fixed fused 4-worker continued [585,1278,1278]. Final source-resident mode explicitly refused (exit 2, no physical OpenCL device).
- Final official MoE header parse covered all 22 routed layers. Selected-layer positional witness read 63,840,384 bytes (including 16 MiB header span), routed exactly [27,6,30,29]. Separate final adaptive MoE witness on the same actual official selected ranges: local GPU qualification false, zero GPU trials, zero GPU attempts or fallback pairs, six CPU pairs, 47,063,168 actual selected-range bytes, all 2,048 outputs maximum absolute error 9.78e-9 vs NumPy. This is not full model execution.
- Final actual CPU graph one-token execution traced 167 matvecs, 1,055,744 CPU rows, zero GPU rows, no fallback, 167 bounded trace records/no dropped. Mapped 2,874,779,648 bytes, reserved workspace 202,588,160 bytes, native state payload 1,261,568 bytes, active read lease 1. Timings are single cloud observations and distinct from device clocks.
- Final typed plain multi-turn Unicode tokenizer smoke passed. Final disposable actual cancellation and reproducible local package tests both passed on the final binary. No model weights, captured private prompt data, or published artifacts in the repository.
- Final packaging: two identical archives, 892,923 bytes, SHA-256 261ff50494cd513f740b301aca2946cbe4fde94253e4de3274ad1648bd13f25f; extracted exact CPU inference and checksum manifest verified.
- Final cancellation loading: SIGTERM, exit 143, 0 committed; signal-to-exit 1430267 ns, explicit cleanup.
- Final cancellation prefill: SIGTERM, exit 143, 0 committed; signal-to-exit 15394155 ns, explicit cleanup.
- Final cancellation decode: SIGINT, exit 130, 1 committed; signal-to-exit 11899209 ns, explicit cleanup.
- Final deadline and clean restart checks passed; model unchanged.
- Final actual dense durable checkpoint used system artifact SHA identity, saved revision 1, restarted and reused the exact one-token prefix (computed=0), emitted [124894,72] and saved revision 3. Both processes exited 0.
