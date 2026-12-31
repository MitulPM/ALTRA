# Sprint 52 — actual modern client compatibility and hosted native evidence

118/180 expansion accepted, 42 partial, 20 open. No new full requirement closure; frozen v8 53/112. Exact native binary SHA-256 `3e74cb9ef603a177f3b3a53f48ae9030977874d3a46cfca8007cca7d5c8b1317`, native 510/510, independent 53/53.

Actual official LangChain wrapper identified a real incompatibility: Qwen2 Chat rejected the modern max_completion_tokens field. Native parser now accepts the exact bounded mutually exclusive alias without relaxing any other field/limit. Real Chat and Responses sync+stream agreement and actual normalized MiniLM embeddings passed via local loopback. Finite tool wrapper emits strict:false despite requesting strict; native correctly refuses (400); no external tool executed. Named coding-agent qualification remains unverified.

Actual hosted Windows x64 v2 ABI from S49/S50: same exact 45 exports, real independent C11 consumer plus native model reference, rollback/cancellation/thread and batch tests. S50 Windows hard affinity 4→1→4 exact disposable processor restriction/restoration. S50 Linux ARM64 native 508 cases plus actual installed model generation. macOS v2 link and actual runtime still pending. Receipts in docs/evidence; no unsupported platform promotion.
