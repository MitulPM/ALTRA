# Explicit native Qwen2.5 raw CPU resident witness
Base integration task: develop `5e43ffe`. New `serve-local-qwen` is an explicit route for the official pinned Qwen2.5-0.5B-Instruct Q8_0 (675710816 bytes, SHA-256 `ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e`). It retains a checked read-only mapped Program and reservation, validates shape and full digest once before readiness, runs an exact startup token smoke, and creates one new bounded F32 KV state for each authenticated serial request. Checking path/FD metadata before, around each graph step, and after request is conservative lifecycle validation; it is not protection against an uncooperative writer truncating an mmap. The 30-second monotonic inference deadline is checked at token boundaries; it is not syscall or kernel preemption. No partial result, text generation, chat/template, OpenAI route, persistent KV, concurrent inference, or alternate model/backend fallback. Model mapping is retained, not a guarantee all OS pages are physically resident. Tiny/MoE routes unchanged.

## Actual evidence
Candidate binary SHA-256 `ec2ad464e8ea6f2ada81963e3bb2151444bf172898b5956be44f0a51feda3112`. BLOOD source check and native build passed. Python independent resident-harness unit tests 9/9. Actual startup refusal (wrong model, invalid port, invalid connection count, invalid bearer) 4/4. Actual A→B→A same-service raw output exact: [271,40,1079], [220,17,198], [271,40,1079]. Finite connection cap exits normally. No full model fallback.

Separate exploratory manifest `tests/qwen_resident_exploratory.json`; frozen v8 unchanged. `qualify_resident_cpu.py --profile qwen25-raw-exploratory --mode qwen-q8zen4 --manifest tests/qwen_resident_exploratory.json` uses pinned llama.cpp b13368 (7b923e60a), one logical CPU for both, same actual raw prompts and fixed output counts, no KV reuse, both models loaded before timed requests. 15/15 measured pairs and 3/3 warmups exact. Comparator requested context128; real comparator startup log confirmed slot256. ALTRA requested context128 and enforced small raw request bounds. Thus compare complete request time on this specific workload, not identical internal phase or memory usage.

| Case | ALTRA median HTTP ms | llama.cpp median HTTP ms |
| --- | ---: | ---: |
| Hello (1 prompt token, 3 output) | 473.024 | 163.643 |
| Capital (5 prompt tokens, 3 output) | 1047.139 | 260.784 |
| Arithmetic (5 prompt tokens, 3 output) | 2796.038 | 416.419 |

Slower than comparator on all cases, host variability visible in raw receipt. No v8 performance gate, universal Qwen compatibility, laptop GPU, energy, concurrency, or long-context claims. Receipt has local path prefixes redacted only.

Final regression: 10/10 native `altra.local_http` parser tests and 2/2 native `altra.http_cli` tests, preserving the separately added bearer mutation regression. Actual unchanged Tiny local HTTP, OpenAI subset and incremental SSE tests all passed, including cancellation and stale disposable model refusal.

Integrated binary independently passed the same A→B→A request sequence and all four startup refusals. The timings above characterize the earlier isolated candidate, not the integrated lane-FMA build.
