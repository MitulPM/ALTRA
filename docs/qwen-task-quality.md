# Qwen2.5-0.5B-Instruct Q8 task-completion witness

This is a separately predeclared seven-task corpus for the exact official
Qwen2.5-0.5B-Instruct Q8_0 artifact SHA-256
`ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e`.
It does not replace existing failed teacher-forced log-probability gates or
the separate dense LFM reasoning-task corpus.

The witness compares ordinary native typed-chat prompt IDs and actual generation
with pinned llama.cpp b13368, CPU single thread, physical ubatch1, full F32
KV, greedy decoding, context384, no prompt cache/context shift, and the same
official template. Seven fixed tasks cover arithmetic, factual recall, Hindi,
Chinese, code comprehension, strict JSON and synthetic multi-record retrieval.
Each budget and answer is frozen in the test before execution. Correct means
exact case-sensitive answer except edge whitespace (or strict JSON field/value
types and no duplicate keys) **and actual EOS**. Native and comparator are
graded independently; raw generated token IDs and detokenized text are also
compared. Incomplete/wrong answers, model mismatches and control refusals are
kept visible. This is not an arbitrary-code-execution or tool invocation test.
The retrieval task qualifies only the disclosed prompt length in a 384-token
configured context, not long-context retrieval quality at model capacity.

Run on an already compiled BLOOD executable and official comparator:

```sh
python3 tests/verify_qwen_task_quality.py --binary /absolute/altra \
  --binary-sha <exact-build-sha256> --server /absolute/llama-server \
  --model /absolute/Qwen2.5-0.5B-Instruct-Q8_0.gguf --output /new/receipt.json
```

The script refuses a mismatched model/executable/reference version, stores the
protocol hash and preserves each actual result immediately. The Python witness
is independent testing tooling, not part of native inference. Its wall times
are descriptive only: comparator resident vs native fresh process is not a
fair speed comparison. No benchmark win, general quality approval, default
promotion, unsupported hardware, or C22-R3 whole-requirement acceptance follows.

For an unchanged single-task regression use `--task-id retrieval`. This
does not certify the complete seven-task gate. An explicit alternative
arithmetic policy may be tested with `--mode q8serial-swiglu`; it is a
separate diagnostic, not the historical mode. The existing native q8zen4
292-token retrieval negative remains a frozen separate witness.
