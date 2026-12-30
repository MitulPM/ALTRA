# Connected sprint — CPU and heterogeneous foundations

This is a development checkpoint layered on the native reference evidence, not production acceptance. Cloud host: AMD EPYC 9V74, 9 visible logical CPUs, no GPU nodes, no OpenCL platform, no qualified temperature or energy counters.

## Actual integrated observations

- BLOOD check and 95 native tests passed; final executable 980,856 bytes, SHA-256 `7c1a14d466abd412d6a2cd8f2a8574b59144d6e302819f470e1b500b48f23ca3` for this environment's exact build.
- Official LFM checkpoint raw prompt ID 124894, 3 requested greedy tokens: fixed SIMD, explicit 4-worker parallel, and revision-bound context/draft path all emitted `124894,72,585`. Context reports one computed and one reused token on repeated exact prefill. This is one short integrated observation, not generalized numerical parity.
- Earlier build's sequential and parallel single-run wall times were 17.712 s and 4.459 s, respectively. This was not an alternating controlled experiment; contention and page-cache state were uncontrolled, so no speedup claim is made.
- Final LFM auto path measured representative SIMD at 474,673 ns scalar vs 277,251 ns SIMD; 2,048-row test measured 2,549,234 ns sequential SIMD vs 1,414,494 ns four-worker SIMD, exact row output match. This selected a four-worker ceiling, subject to conservative pressure advice. Raw continuation of Hello: `200 years years`.
- Bounded pinned chat branch ran on actual model in the prior integrated build; simple user input `Say hello.` returned the four-token fragment `The user is` (short generation, not instruction-following quality evaluation).
- Independent tokenizer lane: 44/44 exact official llama.cpp b13368 comparisons (32 plain-text Unicode/BOS cases and 12 pinned simple-chat/parse-special cases). Coverage is 45,473 assigned scalars / 371 category ranges, not full Unicode or general history/tool templating. Template SHA-256 `ea663864491de7ade391839479860ca95541f892f72665c73251fbd4643b1bef`. The template branch was checked directly against source; independent Jinja renderer not run.
- GPU discovery returned `no-platform`. Actual model probe returned exit 2, correctly refusing unqualified hardware. OpenCL F32 and packed Q8_0 kernel sources passed separate Clang OpenCL 1.2 syntax validation; no GPU arithmetic actually ran on this host. The serial partition function is not overlapping execution.

## Benchmark boundaries

Prior integrated executable ran TinyStories ID prompt [1,9038], 8 output tokens, five alternating scalar/fast pairs plus warmups. All records matched; startup-inclusive scalar p50 211.693 ms, fast p50 117.533 ms; p95 412.238 ms and 158.330 ms. Cloud load and OS page cache uncontrolled; neither is a competitor benchmark.

The final executable ran pinned llama-bench b13368 (build 7b923e60a), TinyStories exact same model hash, 2 synthetic prompt tokens / 4 synthetic generation tokens, five repeats, CPU-only 1 thread, F32 KV, flash off, batch/ubatch 1. Synthetic compute samples (ns): 13,542,810; 15,995,691; 26,458,351; 22,658,636; 19,680,276. Full external process 206,021,516 ns. Inputs stable; synthetic compute boundaries and token identities differ from ALTRA full-process measurements, so report explicitly says NOT_MATCHED. No speedup or competitive position is established.

No GPU, laptop battery, memory high-water, sustained thermal, true MoE transfer or full product acceptance evidence is claimed.

Local Linux archive built without publishing; archive + manifest SHA-256 checks passed after independent extraction. The extracted binary ran TinyStories four-token generation (`there was a little`). This proves a disposable host-local install smoke, not actual target laptop compatibility.
