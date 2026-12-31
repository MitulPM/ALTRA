# Sprint 50 — recoverable generation, context shift and deterministic adapter export

Expansion: 117/180 accepted, 42 partial, 21 open. Frozen v8 acceptance remains 53/112. Exact combined native executable SHA-256 `275e89a7b43cc81e31d1c365357558e93b1fbb327d331223e8d0ba8b93a347e0`. Native 508/508 and independent 53/53. Individual exact receipts in docs/evidence.

- C05-R6: pinned local Tiny LoRA import and deterministic merged export, 9,216,000 F32 values bit-exact to independent NumPy, 56 other tensors unchanged, 64,000 actual logits within prospective tolerance, actual greedy parity, 18 refusals and exact repeated artifact digests. License provenance and local derivative only.
- C09-R4: ordinary explicit anchored context shift, 12 outputs and five actual shift events; each independent ordinary token and pre/post state/logit hash exact, explicit position remap/history loss, cap and deadline refusals. Combined with existing checkpoint/restore and pressure-aware shrink; no architecture-native sliding-window or full-history quality claim.
- C17-R4: actual owner/session-scoped native SSE reconnect after TCP reset, exact acknowledged and empty-ack replay, independent serial parity, no redundant graph computation, distinct cross-owner output, exact prefix extension reuse and safe process-restart refusal. Existing fair multi-model switch remains a separate admitted profile; not a durable partial or cross-model prefix claim.
- C10-R3: actual S48 hosted ARM64 macOS topology passes against independent sysctl; S50 scoped Windows process/thread/system affinity implemented and combined cross-target IR verified (219 shards each Windows/Linux), actual Linux topology and constrained CPU floor pass. Hosted Windows hard-affinity proof pending.
- C12-R3: actual context-shift controls and grouped prefill now exercised; physical attention/offload remain unqualified.
- No main/release changes, GPU or universal family claims, or performance/default promotion.

