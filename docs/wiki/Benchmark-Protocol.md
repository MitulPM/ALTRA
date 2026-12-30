# Benchmark protocol

ALTRA's objective is sustained valid inference on laptops, not a universal headline ranking.

- Match the hardware, build ID, model file/hash, quantization, tokenizer, context, prompt set, sampling, cache warmth and power mode.
- Run current qualified competitors under matched settings; report best-supported settings separately and disclose incompatibility.
- Use at least five paired or interleaved short repeats, then sustained tests with actual thermal conditions. Retain raw observations and failures.
- Track TTFT, prefill rate, committed output tokens/sec, task completion, tail latency, peak physical memory and energy only where valid measurements exist.
- Require reference correctness and relevant task quality; changed quantization or approximate routing is a separate experiment.
- Isolate each optimization with a feature-off comparison and measure real benefit instead of adding up microbenchmarks.

See [S01 harness](https://github.com/MitulPM/ALTRA/blob/main/docs/specs/01-competitive-benchmark-harness.md) and [S18 qualification](https://github.com/MitulPM/ALTRA/blob/main/docs/specs/18-integrated-performance-qualification.md). No ALTRA engine performance is currently claimed.
