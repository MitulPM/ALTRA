# Sprint 49 — grouped prefill, scoped LoRA, dynamic queue and ABI portability

Integrated expansion ledger: 114 accepted / 44 partial / 22 open (180). Original v8: 53/112 accepted; no blanket production or GPU acceptance.

Exact final combined native executable SHA-256: `e52e8b036796cafc127ff66de561f1194a4c166787b858796064194611ae26b8`. 505 native cases, and independent harness regression. See the individual machine-readable receipts in docs/evidence.

- C19-R6: explicit pinned Tiny output-head F32 low-rank adapters; actual independent 192,000 raw logits bit-exact; apply, switch, scale, remove, cache identity, refusal and original source integrity exercised. Not a claim of generic trained-adapter semantics.
- C17-R3: actual native two-lane retained Tiny CPU queue; 19 overlap and 16 mixed prefill/decode quanta, exact independent serial tokens, cancellation isolation, scope and backpressure. Real pending deadline expires before dispatch. The earlier deterministic stale identity handshake race was repaired; bounded authenticated final 503 then exit 2 observed, with serial queue regression.
- C12-R3 remains partial: actual logical/microbatch sizes on nine-token Tiny prompt, all four state/logit hashes exact, actual packed row reuse; context shifting remains separate.
- C18-R2 remains partial: native Linux x64 static/shared C11 consumers and actual four hosted-interface regression consumers; Linux ARM64, macOS ARM64 and Windows x64 cross-IR only for combined CLI sources. Target link and runtime require hosted qualification.
- Hosted S48 Windows topology actually passed; macOS remains unverified at publication.
- C22-R3 remains partial. Five short chat prompts on S48 returned exact serial reference logits and token sequences but no complete answers. A separately declared extended arithmetic run on final1 `fb7c676a89c5203332d814bc7e1a9a804a44e2fa6a91d449692009adbb9032a0` passed both exact answer and reference IDs; native median fresh-process wall was 79.82s versus reference 31.82s, not a speed win. Remaining tasks pending. Final2 differences confined to queue handshake; no broader quality claim.

No default promotion, main/release modification, physical GPU claim or synthetic benchmark presented as whole-model acceleration.
