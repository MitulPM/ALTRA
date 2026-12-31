# Longer record retrieval witness

The predeclared synthetic corpus is 56 distinct records, middle target JASPER at record 31, expected archive number 684. The strict rubric is exact answer after surrounding whitespace removal and real EOS, 12 generated tokens, no repairs/retries/rubric changes. The model receives the natural Qwen chat template and real 1024+ input tokens within context2048, F32 K/V, deterministic greedy and one CPU worker. Native explicit q8compat and pinned independent llama.cpp b13368 physical ubatch1 are compared at actual exact input IDs and all emitted IDs; backend observations and full outputs remain in the evidence.

S61 actual (binary 1552270c2cf607f7d0215ff985a839e2333b43c73feafdd8a5b62b999872b44b) received 1321 identical real token IDs. Both native and independent reference incorrectly answered 107 rather than 684, both stopped at real EOS and their complete token streams matched exactly. This is a negative semantic-quality result on a genuinely longer context, not a passed task. Prior short/292-input task results and numerical gates remain unchanged.

`python3 tests/verify_qwen_long_retrieval.py --binary PATH --binary-sha SHA --server PINNED_B13368_SERVER --model EXACT_QWEN --output NEW_RECEIPT --mode q8compat`

The report retains full corpus, prompt/emitted IDs, expected/generated text, actual finish/exit, model and binary digests, protocol digest and reference observations. No model-family quality, speed or full long-context acceptance.
