# S17 — Runtime reliability & distribution

**Baseline:** PLAN.md v8, sections 6–7. **Status:** specification only. **Gate:** baseline lifecycle at G1; qualified packaging at G7.

## Goal and non-goals

Deliver a small, dependable native CLI engine that an ordinary Linux laptop user can install and run without conducting an engineering experiment. The runtime must protect model data, produce only committed valid output, and fail clearly under unsupported hardware, corrupt input, unavailable dependencies or insufficient memory.

Start Linux x86-64, one qualified GPU backend, one single local sequence, no privileged setup. BLOOD is the pinned native control plane and CPU-kernel candidate; qualify compiler, memory/ownership, threads, SIMD and FFI instead of assuming language purity is an advantage. Distribution must retain compatible third-party notices and model-license terms; no external API, UI, automatic model fetch, telemetry service, network server, agent integration, or multi-user scheduling in v8. Do not use unaudited pre-alpha BLOOD cryptography/TLS for production security.

## Dependencies and boundaries

- S01/02 own benchmark/run provenance and capability detection.
- S03/04 validate files, layouts, tokenizer and model-specific state.
- S05 owns memory leases, budgets and allocation tracking.
- S06/07 expose checked kernel/backend capabilities; S08 owns graph submission, fences and StepTransaction.
- S09–16 supply optional optimized schedules; S17 must support baseline paths without requiring all optimizations.
- S18 verifies actual packaged behavior. A smoke test on a compiler is not product acceptance.

Conceptual interfaces (not verified BLOOD API):
- RuntimeConfig: explicit model path, backend selection (auto, CPU, qualified GPU/hybrid), context/generation limit, resource budget, seed/sampling configuration, numerical mode, optimization overrides, diagnostics level.
- ModelIdentity/TensorDesc: immutable source and model/tokenizer identity from S03/S04; use a vetted hash implementation; not a claim of cryptographic authenticity.
- ExecutionPlan/BudgetSnapshot: verified capabilities and resource admission from S05/S10.
- StepTransaction: committed token position, state identity, tentative state/leases and pending completion events from S08; engine coordinator advances only once at commit.
- TraceRecord: structured timings, feature decisions, error code and memory/energy accounting; do not emit private prompt or token contents by default.
- RuntimeResult: completed, cancelled, unsupported, invalid-input, resource-exceeded, I/O-failure, device-failure or internal-invariant-failure; nonzero exit on failure.

## Technical design

### Native toolchain and boundaries

Pin the identified BLOOD release with project-local activation and required Clang version; archive integrity and fresh native build/readiness were verified for BLOOD 0.0.28 + Clang 19, but language and GPU FFI still require G0/G2 qualification. Reproducible build recipe documents compiler version, dependencies, target ISA, kernel ABI and license inventory. Use stable, checked FFI interfaces: validate lengths, alignments, supported dtypes, resource ownership and error propagation at the boundary; never leak foreign handles outside their owner. FFI/resource lifetime tests precede use in live execution. Preserve dependency licenses and attribution, no implicit permission to distribute model weights.

### Runtime state machine

Created → inspecting model → admitted → loading → ready → prefill → decoding → completed, with explicit cancelled/error transitions. Admission uses physical budget and projected context growth. Concurrent device work is owned by the execution transaction; only publish a token after target verification and state commit. An operation must never roll back an already emitted token. A retry either resumes from a compatible committed checkpoint or starts a new explicitly identified generation; no silent duplicate output.

At safe boundaries handle cancellation, model invalidation, context exhaustion and pressure. Cancel tentative work, drain/wait for in-flight operations where required, then release leases. On device loss, if safe cleanup and committed state can be reconstituted and CPU budget permits, allow a clearly reported CPU fallback; otherwise end with structured error while preserving prior committed tokens. Do not promise transparent recovery if model/backend state is incompatible.

### User-facing CLI (working contract only)

- Default invocation accepts a local model, prompt/stdin and explicit context/output limits; prints generated text to stdout and diagnostic status to stderr.
- Capability inspection identifies supported backend/model types, reasons for fallback, exact toolchain and current build version without loading full weights.
- Benchmark invocation uses S01 schema and writes machine-readable logs to an explicit path, separate from normal private generation. 
- Useful flags: backend, budget, context, threads (override), seed, no-speculation, no-prefetch, diagnostic detail. Only expose supported behavior; preserve reproducibility and help text. CLI syntax finalized during implementation rather than locking untested APIs now.
- Bad option values fail before loading. No implicit downloads, network calls, root access or writes outside declared output/cache locations. On partial output, exit/status explicitly distinguishes completion from failure.

### Packaging and diagnostics

Produce a versioned, native Linux x86-64 build and checksummed archive with executable, necessary runtime/driver instructions, license/notice files, minimal usage docs and reproducible build metadata. Do not bundle models unless separately licensed and authorized. Measure artifact size, runtime startup, idle CPU/RAM, dynamic library footprint and cold/warm load. Keep runtime dependencies minimal and consider a separately named GPU backend module if it reduces ordinary CPU footprint without complicating qualification. Native GPU drivers are external; CPU fallback must remain independently usable. Default runtime diagnostics omit prompt/token content; opt-in low-level tracing needs clear handling of private inputs. Keep local logs bounded.

## Implementation sequence (proposed)

1. Define config validation, status and error taxonomy; qualify basic model lifecycle through CPU reference.
2. Implement ownership/transaction lifecycle with cleanup order, signals and no duplicate commit; qualify errors with disposable data.
3. Add auto/explicit backend admission and tested fail-closed fallback; use direct FFI only after invariants are tested.
4. Compose documented CLI and structured benchmark mode; validate stdout/stderr behavior and invocation from normal shell.
5. Create minimal build/packaging procedure and include attribution/SBOM-like manifest of pinned dependencies; verify install/run/uninstall in clean disposable environment.
6. Qualify actual packaged native binary on laptop, including cold/warm operation and injected failures. Remain local; no public release authorized here.

## Failure and recovery

Invalid GGUF, IO truncation, unsupported model or quantization, missing GPU driver, OOM, task cancel, signal during loading/prefill/decode, device timeout/loss, stale cache identity, incompatible checkpoint, write permission failures and corrupt optional cache artifacts have explicit tests. Model files are read-only. Never silently remove a user's model or other files. Release resources deterministically; abort rather than using stale state. If optional persistence is later implemented, atomic replace of engine-owned files only; preserve valid previous version on interrupted writes and checksum/identity mismatch.

## Metrics, ablation and qualification

Measure native startup, binary/archive bytes, dependency inventory, RSS/PSS and VRAM idle/resident, error time-to-feedback, latency of cancellation to safe cleanup, memory after repeated run/cancel, CPU fallback startup/quality, and diagnostic overhead with traces on/off. Compare minimal CLI with optional features disabled/enabled and document why each dependency is necessary. No fake minimal runtime size that excludes mandatory components. Run correct generation from installed path; test not merely linked executable.

## Acceptance checklist (all pending)

- [ ] **S17-AC01** Compiler + native ABI reproducible, pinned and documented; actual install smoke does not equal engine acceptance.
- [ ] **S17-AC02** Model data immutable; invalid config/model rejected early and explicit capabilities/limits.
- [ ] **S17-AC03** Committed token/state exactly once; cancel/interrupt and release tests cover loading, prefill and decode, with no stale handles or leases.
- [ ] **S17-AC04** Device failure/OOM recovery only if verified safe; unsupported fallback clearly reported.
- [ ] **S17-AC05** Console/stdout/stderr/exit semantics correct; privacy default and no surprise download/network/system writes.
- [ ] **S17-AC06** Archive checksummed, versioned, dependencies and licenses accounted for; clean disposable Linux install and actual generation with CPU path.
- [ ] **S17-AC07** Actual qualified laptop installation/operation tested; precise force-CPU and GPU behavior; portability claims bounded.
- [ ] **S17-AC08** Measured size, startup, idle, cancellation and repeated invocation resource behavior; retain only necessary dependencies.

## Evidence and references

Build manifest, dependency/license inventory, native test and fault-injection logs, install recipe and artifact SHA, exact model/config identity, runtime trace summaries and actual laptop recordings. Pending decisions include final CLI names, model family, backend, artifact format, checkpoint persistence and CPU ISA packaging. Source of language setup and limitations: [BLOOD upstream](https://github.com/anomalyco/blood), [BLOOD skill](https://github.com/anomalyco/blood/blob/dev/skills/blood/SKILL.md); project plan v8 is authoritative.
