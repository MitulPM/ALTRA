# Dense LFM teacher-forced reference diagnostic

The native command `lfm-reference-score MODEL SHA fast|compat TOP_K summary|full TOKEN_IDS...` accepts only the pinned official LFM2.5-2.6B Q8_0 digest. It scores 2–9 supplied exact token IDs with a fixed 128-position context and one CPU worker. For each prefix it emits the next-token target's probability and rank, top-k candidates, the full 128,000-entry logits vector fingerprint and optional raw F32LE hex. It verifies the exact model and tokenizer metadata hashes; no sampling, hidden comparator call or persistent history occurs.

The two modes deliberately preserve the different existing numerical policies: `fast` is ordinary FP32-activation execution and `compat` explicitly uses the comparator arithmetic. Neither silently changes the ordinary default. A diagnostic invocation does not certify model quality.

The independent comparator harness `tests/verify_dense_reference_score.py` runs official llama.cpp b13368 offline, with fixed CPU-only, F32-KV, batch32, no prompt-cache reuse and explicit sampling settings. The server returns actual pre-sampling log-probabilities for all 128,000 token IDs, not raw logits. The harness aligns the same vocabulary and exact teacher-forced IDs, verifies native raw bits/digest, derives independent rank/normalization and compares distributions using FP64 renormalized log-probabilities, KL divergence and a small forced-sequence perplexity. The historical prompt containing token 35808 (Hello) must preserve the known divergence: fast greedy 1278 at the decisive position, compat and reference 22. It is not a broad accuracy or quality regression corpus. It must not be used to claim full family, quantization, hardware or representative task accuracy.

To generate a new disposable comparator cache and compare exact native build:

```sh
python tests/verify_dense_reference_score.py --server "$LLAMA_SERVER" --model "$DENSE" \
  --reference-cache "$CACHE" --reference-only
python tests/verify_dense_reference_score.py --server "$LLAMA_SERVER" --model "$DENSE" \
  --reference-cache "$CACHE" --reference-sha "$CACHE_SHA" --binary "$ALTRA" --output "$REPORT"
```

Set CACHE_SHA to the actual hash printed by the first invocation. The harness validates the comparator binary/library identities and all flags before accepting the cached data; it never silently downloads another model or comparator.

### Factorized diagnostic (no default change)

The existing fast and compat outputs are frozen. Separate `q8-only` and `rms-only` diagnostic-only native states isolate the two policy axes: activation quantization/lane dot vs FP32 activation, and F32 product/scale RMS vs wider reference normalization. No ordinary session, model, cache or default policy changes. `verify_dense_reference_score.py --ablations` compares all four against the same independently hash-bound 128k vocabulary reference cache, recording full-distribution KL, NLL, exact greedy IDs and decisive margin. A narrow improvement does not establish broad accuracy or qualify a new runtime mode.
