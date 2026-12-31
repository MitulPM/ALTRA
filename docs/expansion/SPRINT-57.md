# Sprint 57 — correct compatibility prefill, hosted desktop ABI and backend-specific diagnosis

122/180 accepted, 41 partial, 17 open. Original v8 53/112. Exact final native SHA-256 `9c27c139f79777a803f2c562d53205c74500543069dfa06e5a3ac34d358c0d85` (whitespace-clean rebuilt exact same binary); 518/518 native and 53/53 independent.

- C18-R2: actual previously cancelled desktop v2 rerun now passed Mac ARM64 shared/static and Windows x64 normalized DLL. Actual exact 45 exports, model C11/ctypes callbacks, cancellation and thread/lifecycle; Mac same-host CLI parity, two independent shared/static C11 consumers. Existing Linux x64/ARM64 shared/static already qualified. This accepts documented supported build types, not unsupported Windows static engine or optional model/platform claims.
- C28-R3 / C22-R3: explicit q8compat-measure/prefill actual correct arithmetic and longer retrieval, eight actual paired runs, exact full native logits/KV and generated IDs/finish/state; correct previously independently pinned answers42/726. Retrieval median26.197s→17.672s (32.5% less observed prefill), arithmetic2.789s→1.940s, no broad laptop/competitor performance claim or default promotion.
- Qwen3 official comparator numerical difference controlled: selected single Haswell AVX2 DSO reproduces all112 historical comparator IDs; selected Zen4 AVX512 DSO reproduces all99 native IDs including EOS. Same artifact/prompt/context/batch/F32 and first difference index35. The hosted loaded DSO was not recorded. Historical cross-backend gate remains failed; explicit AVX2 native path must be separately qualified.
- C12-R4: explicit CPU-only MoE cache/prefetch/share/read/placement/resource constraints, actual15 local pre-content refusals and legacy/startup regressions. Full official artifact test wired to existing hosted workflow; no local full model or physical GPU claim.
- S56/S57 additional actual Linux ARM64 and x64 installed Unicode/read-only/sparse range receipts.

No main/releases changes. Receipts in docs/evidence; no unsupported hardware claims.
