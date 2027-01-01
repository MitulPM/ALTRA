# Physical Linux laptop LFM hybrid benchmark

This experimental native BLOOD route benchmarks the exact LiquidAI LFM2.5-2.6B Q8_0 checkpoint (2,874,779,648 bytes, SHA256 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9). It makes no downloads and changes no host policy. Use a regular read-only local model, not a symlink.

```sh
altra lfm-hybrid-bench /absolute/path/LFM2.5-2.6B-Q8_0.gguf 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9 8 3 50 512 256 stream 124894 > hybrid.json
python3 tests/verify_lfm_hybrid_bench.py --binary /absolute/path/altra --receipt hybrid.json
```

The native command first verifies that the selected OpenCL GPU exposes the exact Khronos PCI bus extension and correlates that identity/vendor to a Linux kernel graphics-class PCI device, driver and visible DRM render node. It rejects named software ICDs and checks actual packed and hybrid operator fixtures before any model path lookup. Unsupported drivers or targets stay held; an exposed GPU-like API or software PoCL CPU is not hardware proof. Independent hardware activity/energy and laptop identity must be documented separately; driver-reported unified-memory flag is not a physical memory-topology determination.

One descriptor-bound mapping and initial exact SHA256 is shared across *all* runs. Each arm gets a fresh graph runtime and KV/recurrent state with identical prompt, arithmetic and greedy generation. CPU graph, fixed-percentage hybrid forced serial and fixed-percentage hybrid overlap rotate in interleaved triplets, with one separately marked warmup group. Only the two hybrid arms use the specified identical residency and stream budgets. With `full-prefix`, the first MiB argument is the explicit 1–8192 MiB device budget and the second is the 1–512 MiB host staging budget; whole-prefix fit is preflighted and actual admissions remain strict. Both hybrid arms use the same fit policy; CPU control retains the same mapping. Full-prefix resident counts, bytes and dispatches are reported separately. Runtime creation, prefill/first token, actual decode intervals, runtime cleanup, projection row counts, committed CPU/GPU matrix activity, transfer bytes, resident hits and sampled event timings are reported. Program mapping/hash/compile and final source validation are separately timed. Device event clocks are not conflated with host wall clock. The full prompt IDs are intentionally present; use synthetic prompt IDs only when sharing receipts.

Qualification requires 3–7 complete paired repetitions, identical full generated IDs in every warmup and measured mode, at least two committed outputs, no fallback, actual CPU and GPU projection rows and complete device-event samples for every hybrid prefill/decode phase, successful runtime close, and unchanged source/device fingerprints. Early EOS with insufficient decode work is HELD. Failures emit explicit held JSON, not fabricated timing. The CPU control is the same reference graph backend, not the fastest ordinary optimized CPU generation path; 100% GPU projection, independent competitor benchmarks, actual concurrent overlap benefit, sustained battery/thermal behavior and shared-memory contention remain separate measured controls. No speed victory/default promotion follows merely from a complete receipt.

CPU OpenCL or absent-device qualification:
```sh
python3 tests/verify_lfm_hybrid_bench.py --binary /absolute/path/altra --no-device
```

This negative test verifies five strict native refusals with a disposable FIFO that must not be accessed as a model. Positive physical GPU proof is not runnable on the currently connected driverless cloud.
