# Matched LFM CPU gap against llama.cpp b13368

This independent test consumer compares native ALTRA (all engine code stays BLOOD) against official pinned b13368 (commit 7b923e60af99239b876f33c192b736623ab573cf). It performs no downloads; provide the exact existing source model, official comparator archive and small API headers. The wrapper verifies the archive, seven headers, known reference libraries and exact native binary, compiles the independent existing `tests/reference/lfm_serial_benchmark.c` in a disposable directory, and executes the two isolated processes sequentially with identical single-core affinity and raw prompts.

Preconditions: Linux x86-64; ordinary C compiler and OpenSSL headers installed; official model already available (2,874,779,648 bytes); archive from https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-ubuntu-x64.tar.gz SHA256 20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83; header directory with `include/llama.h` and the six GGML headers from `ggml/include/` at the exact source commit above (store by basename; SHA256s are frozen in test script). No installed dependency or model is changed.

```sh
python3 tests/verify_lfm_paired_benchmark.py \
  --binary /absolute/path/altra --binary-sha256 <verified-binary-SHA256> \
  --model /absolute/path/LFM2.5-2.6B-Q8_0.gguf \
  --archive /absolute/path/llama-b13368-bin-ubuntu-x64.tar.gz \
  --headers /absolute/path/b13368-headers \
  --workload hello --steps 8 --repeats 5 --cpu <allowed-CPU> \
  --output /absolute/private/path/lfm-paired-hello.json
```

Frozen workloads: BOS alone, raw Hello, raw mixed eight-token sequence. One paired warmup, five to nine alternating paired trials, identical context 128, 1 CPU thread, F32 KV, no GPU/flash, serial one-token prefill, explicit greedy generation. Every run must agree on complete output IDs, EOS/length and first full raw logits SHA to compare medians. An early first-token EOS is held as insufficient decode evidence. Actual per-child peak process RSS comes from Linux `wait4` (`ru_maxrss` KiB converted to bytes), not cumulative subprocess maxima. External process wall time includes integrity verification asymmetry: native performs complete source digests before and after its model execution; reference source verification occurs outside its child. Both resident-prefill and decode-loop measurements exclude setup and explicit first-logit hash/export. **Neither existing backend timestamps first emitted token; true TTFT remains null, not first-logits latency mislabeled as TTFT.** All raw samples and separate medians remain available; no generic benchmark victory is promoted.

Historical S49 exact raw/ID arithmetic task (two observed pairs, uncontrolled shared host) had ALTRA external process median 79.82s versus pinned reference 31.82s; matched prefill 13.996s versus 9.565s and decode loop 59.877s versus 21.102s. Five tasks matched reference IDs/raw arithmetic but only one met prespecified semantic answer criteria. This old unfavorable baseline is not overwritten by internal scalar-vs-SIMD measurements or by a newly prepared harness. Current matched CPU evidence, genuine physical laptop/accelerator measurements, sustained energy/thermal behavior, wider contexts and task-quality qualification remain distinct.
