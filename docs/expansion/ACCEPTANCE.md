# Completeness expansion acceptance ledger

Frozen approved scope: 180 bundles in REQUIREMENTS.md. This integration-pass ledger counts only complete bundles once all their acceptance evidence is established. Partial includes capabilities inherited from v8 and newly implemented source; it is not an implementation percentage. OPEN means no sufficient evidence recorded, not necessarily no code. Hardware, model and OS qualification remain separate.

| ID | Status | Current evidence and gap |
|---|---|---|
| C01-R1 | PARTIAL | gguf.blood + gguf_portable.blood: v2/v3 LE and v3 BE structural inspection; BE execution refused, v1 migration absent. |
| C01-R2 | PARTIAL | gguf.blood: bounded metadata/64-bit; nested and full schema breadth remain. |
| C01-R3 | PARTIAL | gguf.blood, unified.blood: retained metadata and family candidate checks; not generic runtime. |
| C01-R4 | PARTIAL | Actual four-shard inspect plus native LE split/merge roundtrip identical TinyStories file; split inference/automatic recovery and >4GiB actual witness remain open. |
| C01-R5 | PARTIAL | gguf.blood, gguf_tests.blood, split_inspect_tests.blood: defensive structure, spans and snapshot; BE and unknown format cells remain. |
| C01-R6 | PARTIAL | inspect-gguf detailed JSON metadata/tensors/histogram; inspect-split/verify-split, model-info, quant-formats; unified runtime availability and warnings incomplete. |
| C02-R1 | PARTIAL | quant_formats.blood row oracle: F32/F16/BF16; integer/F64 execution remains refused. |
| C02-R2 | PARTIAL | 32 pinned scalar storage codes, golden row/matvec tests; whole-model selected mixed encodings not qualified. |
| C02-R3 | PARTIAL | IQ1/2/3/4 row oracle; actual importance recipes/mixed model and GPU remain. |
| C02-R4 | PARTIAL | TQ/Q1/Q2/MX/NVFP4/F8/PTQ row oracle from pinned b13368; fork namespace and actual models remain. |
| C02-R5 | PARTIAL | Existing exact LFM tensor role checks and row codecs; no general mixed-model/GPU role matrix. |
| C02-R6 | PARTIAL | Explicit q8a vs fp32, F32 KV default and experimental quant KV; broader compute/cache/backend types remain. |
| C03-R1 | PARTIAL | unified candidate registry and metadata-driven Llama dense graph with checked roles/dims/GQA; broad registry and graph families incomplete. |
| C03-R2 | PARTIAL | TinyStories, dense LFM, experimental real SmolLM/GQA with 4/6 exact comparator cases; full MoE and other families remain. |
| C03-R3 | PARTIAL | Existing LFM MoE/shortconv/GQA and general dense Llama GQA/RoPE/SwiGLU; broader encoder, sparse/MLA/SSM family coverage incomplete. |
| C03-R4 | PARTIAL | Exact selected dense/LFM roles plus native Llama tied/explicit output and GQA; broader numerical semantics incomplete. |
| C03-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C03-R6 | PARTIAL | Official pinned actual SmolLM experimental intake with retained mismatch; generic source-linked family intake policy incomplete. |
| C04-R1 | PARTIAL | model-info, verify-model, existing identity; no HF acquisition/catalog/cache. |
| C04-R2 | PARTIAL | verify-model native trusted digest only; network acquisition/resume/unpack not implemented. |
| C04-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C04-R4 | PARTIAL | inspect-safetensors metadata preflight only; no conversion/import/config index. |
| C04-R5 | PARTIAL | No pickle or external model code in supported paths; optional adapters absent. |
| C04-R6 | PARTIAL | Pinned local artifact identity; adapter and multimodal provenance not implemented. |
| C05-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R2 | PARTIAL | quant_encode scalar row pack and overflow-safe quant-estimate; 9 supported codes, actual official golden byte parity; no whole-model recipes, K/IQ encoding, importance matrix or per-tensor override. |
| C05-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R4 | PARTIAL | Native LE split/merge preserved actual TinyStories artifact byte-for-byte and external payload comparison; metadata edit, auxiliary conversions and broader formats remain. |
| C05-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C06-R1 | PARTIAL | Existing bounded Tiny tokenizer and specific LFM BPE; general families absent. |
| C06-R2 | PARTIAL | Existing specific special-token semantics; no general policy/FIM. |
| C06-R3 | PARTIAL | LFM Unicode 127 official cases; broader multilingual/other tokenizer families remain. |
| C06-R4 | PARTIAL | detokenize and byte-safe sampled chunks; general UTF8 streaming not fully qualified. |
| C06-R5 | PARTIAL | tokenize-model, detokenize, existing LFM chat tokens; no SDK/general template. |
| C06-R6 | PARTIAL | unified.read_header + header-only tokenization; generic provenance/cache contract incomplete. |
| C07-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R2 | PARTIAL | Existing LFM native plain system/user/assistant template; tools and broader roles absent. |
| C07-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R4 | PARTIAL | Existing LFM chat tokenize and raw completion; truncation/override not universal. |
| C07-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R6 | PARTIAL | 127 official exact LFM cases; tool/agent and generic templates not verified. |
| C08-R1 | PARTIAL | sampling.blood seeded plus listed filters fixed order; adjustable order and cross-model acceptance incomplete. |
| C08-R2 | PARTIAL | penalties, bias, ban, EOS, exact stop implemented; DRY/Mirostat/XTC/dynamic temp missing. |
| C08-R3 | PARTIAL | sampling_cli JSONL, stop bytes, tokens, finish reason, deadline and top-logprobs; model-specific cap still narrow. |
| C08-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C08-R5 | PARTIAL | stochastic.blood exact discrete law and actual held-out serial trial; full stochastic spec/quality still open. |
| C08-R6 | PARTIAL | native parser validates options and effective sampler profile for two admitted reference shapes; broader models remain. |
| C09-R1 | PARTIAL | unified native fit and explicit context limits through 8192 (not full model max); long real workload qualification not complete. |
| C09-R2 | PARTIAL | F32 paged store and Q4/Q8 trial; Q4 divergence, Q8 single trial does not qualify, other precision absent. |
| C09-R3 | PARTIAL | existing exact prefix reuse and state identity; tenant/model server isolation and eviction incomplete. |
| C09-R4 | PARTIAL | existing explicit checkpoint/restore and page constraints; shift/sliding and full range missing. |
| C09-R5 | PARTIAL | existing revision-bound snapshot/recovery with no default persistence; audited encryption/retention open. |
| C09-R6 | PARTIAL | existing local restart parity, exact cache identity; full context lattice unqualified. |
| C10-R1 | PARTIAL | Linux x64 native only; no other OS/architecture artifact acceptance. |
| C10-R2 | PARTIAL | existing scalar/SIMD CPU; runtime full ISA ladder not qualified. |
| C10-R3 | PARTIAL | existing read-only Linux host profile; NUMA/heterogeneous details not comprehensive. |
| C10-R4 | PARTIAL | explicit thread request/clamp; separate phases/priority/affinity options incomplete. |
| C10-R5 | PARTIAL | native verify-model streaming SHA; platform abstraction still Linux-centric. |
| C10-R6 | PARTIAL | Linux package test only; cross-platform and >4GiB real installed validation incomplete. |
| C11-R1 | PARTIAL | OpenCL native source only, no physical device; all other backends unimplemented. |
| C11-R2 | PARTIAL | existing topology/CPU refusal and probe; real heterogeneous qualification open. |
| C11-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C11-R4 | PARTIAL | capabilities CLI lists narrowed actual evidence, not full hardware ABI/operator matrix. |
| C11-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C11-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C12-R1 | PARTIAL | unified generate strict options and explicit profile config; remaining flags/transport modes open. |
| C12-R2 | PARTIAL | unified --threads, existing OpenCL graph CLI/CPU mode; full backend, affinity and device syntax missing. |
| C12-R3 | PARTIAL | unified context, existing chunk/prefill and separate KV trial; all other flags not generalized. |
| C12-R4 | PARTIAL | existing mmap session/placement/graph budgets; no unified full memory/load flag contract. |
| C12-R5 | PARTIAL | existing exact speculation modes, seed/deadline/power/trace and profiles; draft model/device and complete flag contract remain. |
| C12-R6 | PARTIAL | config-example exact/fast/quiet and strict override; full tuning presets absent. |
| C13-R1 | PARTIAL | CPU weights/state/scratch/headroom fit estimate, actual observed memory upper bound; GPU estimates/SSD not included. |
| C13-R2 | PARTIAL | unified CPU admission, existing explicit context and generator limits; multi-request/placement not integrated. |
| C13-R3 | PARTIAL | plan JSON with estimates/actual available, no immutable model/device plan identity yet. |
| C13-R4 | PARTIAL | existing calibration routes, graph/worker mode selection; portable saved tuning incomplete. |
| C13-R5 | PARTIAL | existing fail-closed CPU/pressure and ownership boundaries; broad runtime telemetry not complete. |
| C13-R6 | PARTIAL | existing phase/thermal/power commands; real laptop energy and policies not qualified. |
| C14-R1 | PARTIAL | unified generate, model-info, tokenize-model, detokenize, doctor, score, plan, quant commands; many user verbs remain. |
| C14-R2 | PARTIAL | argv/raw IDs and JSONL scores/samples/plan; interactive/stdin/file input not complete. |
| C14-R3 | PARTIAL | strict CLI parser/help, config examples; completion and all alias/error contracts open. |
| C14-R4 | PARTIAL | actual sampled token output, explicit deadline; native interactive terminal UX not complete. |
| C14-R5 | PARTIAL | native CLI has no UI dependency; stable versioned complete command contract not yet. |
| C14-R6 | PARTIAL | model-info, plan, verify-model and doctor; full exact backend resource checks open. |
| C15-R1 | PARTIAL | Native serve-local authenticated HTTP fixed Tiny model health/models/capabilities and raw generation; no full readiness/model selection contract. |
| C15-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C15-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C15-R4 | PARTIAL | Bounded native HTTP body/header, auth, deadlines, serial cleanup and peer-reset recovery; inference cancellation only graph boundaries, no streaming/disconnect cancellation. |
| C15-R5 | PARTIAL | Native raw token endpoint with strict inputs; schema-constrained outputs, tools and streamed reasoning absent. |
| C15-R6 | PARTIAL | Versioned native custom /altra/v1 endpoints and local docs; NDJSON/Ollama/Kobold and OpenAPI absent. |
| C16-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R1 | PARTIAL | Actual fixed Tiny model mapped once in native HTTP, serial requests and idle/cap exit; load/unload/TTL dynamic lifecycle absent. |
| C17-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R4 | PARTIAL | Native independent request sessions and old exact-prefix state; no service-level reuse or multi-user owned cache. |
| C17-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R6 | PARTIAL | Bounded serial HTTP limits and startup readiness, existing memory admission/recovery; no multi-model graceful drain/restart state. |
| C18-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C18-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C18-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C18-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C18-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C18-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R4 | PARTIAL | scoring.blood native target probabilities and rank; no classification-specific architecture. |
| C19-R5 | PARTIAL | native teacher-forced scoring; FIM/classifier model paths absent. |
| C19-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C22-R1 | PARTIAL | existing pinned benchmark matrix and local internal ablations; full competitive hardware tests open. |
| C22-R2 | PARTIAL | Native score teacher-forced rank/probability/PPL and Llama score IDs; full logit export and per-layer oracle broader comparisons incomplete. |
| C22-R3 | PARTIAL | Native perplexity over explicit IDs; KLD/representative tasks/model quality suite incomplete. |
| C22-R4 | PARTIAL | Existing phase/telemetry/transfer and power unknown semantics; real hardware/concurrency not qualified. |
| C22-R5 | PARTIAL | Frozen comparator manifest exact raw token IDs and reproducibility; representative dataset/version coverage incomplete. |
| C22-R6 | PARTIAL | Existing CLI tracing/calibration plus score/model-info/quant-row; full redacted export missing. |
| C23-R1 | PARTIAL | Local-only, no hidden network/cloud; no independently qualified general service/TLS yet. |
| C23-R2 | PARTIAL | Native authenticated fixed loopback API with host/Origin guard, constant-time-shaped bearer check, caps and no logs of key; no scoped key/admin/rate-limit or broader production security. |
| C23-R3 | PARTIAL | Defensive GGUF/split/Safetensors preflight and no code execution; full threat-model and fuzz qualification incomplete. |
| C23-R4 | PARTIAL | Existing strict refusal/cancellation/recovery and native hash; physical device loss/restart gates open. |
| C23-R5 | PARTIAL | Read-only nofollow source, owner-scoped local checkpoints; no full platform sandboxing. |
| C23-R6 | PARTIAL | existing local privacy and limits; full cross-platform/security qualification incomplete. |
| C24-R1 | PARTIAL | Native doctor JSON redacts paths/prompts, actual build/model fingerprint, host/CPU/pressure/driver observations; full active execution config and backend identities not complete. |
| C24-R2 | PARTIAL | existing phase timing and host counters; physical GPU sensors unavailable. |
| C24-R3 | PARTIAL | Native health/ready and capability endpoints with serial request bounds; no IDs, queue latency/Prometheus or broad metrics. |
| C24-R4 | PARTIAL | existing explicit unknown and driver enumeration; broad error codes/diagnostics incomplete. |
| C24-R5 | PARTIAL | existing exact identity/qualification; full profiling/multi-OS validation incomplete. |
| C24-R6 | PARTIAL | Native doctor JSON and CLI memory/phase/status, explicit no physical GPU; UI and complete decision explanations open. |
| C25-R1 | PARTIAL | existing Linux reproducible package archive from same binary; other artifacts incomplete. |
| C25-R2 | PARTIAL | existing Linux build toolchain pinned; Windows/macOS packages absent. |
| C25-R3 | PARTIAL | Only Linux local package; no platform manager or OCI acceptance. |
| C25-R4 | PARTIAL | Linux minimal dependencies documented, doctor and explicit CPU path; other OS and ABI floor missing. |
| C25-R5 | PARTIAL | Existing archive hash and same-built-binary packaging reproducibility; signed SBOM/update/rollback absent. |
| C25-R6 | PARTIAL | Linux package separates weights and requires no Python/Node for core; optional backend distribution not implemented. |
| C26-R1 | PARTIAL | capabilities JSON + v8 trace; complete per-model/device evidence registry not implemented. |
| C26-R2 | PARTIAL | existing native tests and independent raw comparator witness; full real/hardware matrix missing. |
| C26-R3 | PARTIAL | existing explicit actual vs synthetic distinction; release CI grid not complete. |
| C26-R4 | PARTIAL | existing source/build proofs; actual cross-platform CI absent. |
| C26-R5 | PARTIAL | existing pinned manifests and SHA; candidate release promotion/certification missing. |
| C26-R6 | PARTIAL | Research inventory pinned upstream and no implicit download; automation and tracking contract not implemented. |
| C27-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C28-R1 | PARTIAL | Existing greedy lookup/off/adaptive and stochastic diagnostic; no separate draft artifacts or MTP. |
| C28-R2 | PARTIAL | Existing proposal/commit trace; separate draft device/KV/provenance absent. |
| C28-R3 | PARTIAL | Existing ordinary/paged GQA and selectable prefill, fused, graph modes; alternate attention variants absent. |
| C28-R4 | PARTIAL | Existing CPU expert cache, forecast and graph/placement controls; physical GPU/SSD qualification open. |
| C28-R5 | PARTIAL | Explicit FP32 vs q8a mode; existing calibration and clear unsupported modes; diverse precision policy open. |
| C28-R6 | PARTIAL | Native CLI help and strict effective config, explicit experimental flags; single generated schema incomplete. |
| C29-R1 | PARTIAL | config_file.blood profile read/strict keys/CLI override; profile persistence/catalog/rollback incomplete. |
| C29-R2 | PARTIAL | Local calibrations and generic presets, no persistent identity certificate. |
| C29-R3 | PARTIAL | Existing bounded calibration choices; no full persistent tune/apply rollback. |
| C29-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C29-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C29-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C30-R1 | PARTIAL | native modular source and narrow registry/entry points; stable ABI/backend contract incomplete. |
| C30-R2 | PARTIAL | existing graph/scheduler/ownership modules; generalized cross-platform plugin architecture incomplete. |
| C30-R3 | PARTIAL | existing pinned toolchain and tests; compatibility policy/contract incomplete. |
| C30-R4 | PARTIAL | source/license and frozen spec provenance; release/backward compatibility not complete. |
| C30-R5 | PARTIAL | Pinned BLOOD and applicable MIT license notices; automated inventory absent. |
| C30-R6 | PARTIAL | Existing issue templates and docs; unsupported-combination diagnostic contract remains incomplete. |
