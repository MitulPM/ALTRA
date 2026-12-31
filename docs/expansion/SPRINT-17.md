# Acceptance sprint 17 — close whole requirements

Exact baseline develop 17c21e9, 345 tracked blobs independently verified. Native BLOOD source check, 396/396 native tests, 43 independent Python checks, actual combined build SHA-256 c05a4a22be523009130815abcc9162946344272b137721327d50748255f47e8c. The ten candidates were evaluated against the frozen 180-bundle wording, not a new target.

Eight requirements now accepted locally: C04-R5 safe format admission (optional adapters deliberately absent), C14-R5 semantic CLI, C16-R6 tested offline integration guides, C18-R5 SDK negotiation/version compatibility, C22-R5 reproducible test corpus, C22-R6 redacted developer tools, C26-R6 actual upstream metadata update, C30-R5 dependency/license inventory. Actual integrated evidence under docs/evidence/sprint-23-*.

- 151 native command names, 152 forms, 19 stable workflows; six malformed-case refusals.
- Old and new SDK wheels offline installed and tested on the same native binary: zero runtime dependencies, real native raw/text generation, authenticated service + SSE, refusal of incompatible future API major.
- Tiny corpus: 15/15 exact measured token comparisons in matched resident workload with pinned llama.cpp. Not a full performance or task-quality gate. Raw failed optimization receipt retained.
- Redacted benchmark: five exact matched internal pairs; actual LFM layer trace redacted input/output across 60 prefill layer rows; local CPU calibration and same-identity recheck. OS syscall tracing not permitted in this environment.
- Native live capabilities and offline OpenAPI documentation verified independently on real Tiny scalar/Q8A and Qwen2.5 resident. 32 actual Tiny/Qwen OpenAPI request checks. C26-R3 and C15-R6 remain partial until hosted MoE verification passes.
- Actual official GitHub metadata-only inventory discovered 129 llama.cpp changes, explicit Khronos OpenCL/Vulkan header baselines. Deterministic reviewed dependency lock verified offline and mutation refusals. No implicit acquisition, upstream code transplant or model redistribution.

Current 16 accepted, 122 partial, 42 open. Future acceptance is strictly separate from this sprint. Frozen v8 plan and profiles preserved; main and releases unchanged.
