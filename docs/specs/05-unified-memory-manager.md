# S05 — Unified memory manager

**Source:** [Canonical plan v8](../PLAN.md), G1–G4. **Status:** planned; real laptop budgets unmeasured.

## Goal and non-goals

Coordinate host RAM, discrete VRAM, shared memory, immutable mmap-backed weights, pinned staging, KV/native sequence state and scratch under one explicit allocation authority. Make impossible configurations fail before allocating, protect in-flight data, and permit measured placement changes without correctness loss. Baseline CPU allocator must work before optimization; one selected GPU backend extends it later. Do not build an OS replacement allocator, assume SSD is a fast tier, pin the whole model, bypass operating-system controls, or claim that mmap reservation equals physical residency. S11 decides adaptive cache value, S12 predicts transfers, S14 manages logical context state; S05 enforces their physical resource and lifetime invariants.

## Dependencies and outputs

- S02 supplies topology and observed capacity/pressure. S03 supplies immutable WeightRefs and packed bytes; S04 supplies native state and operator requirements.
- Initial S03/S04 loading and reference kernels can use the minimal CPU contract; S06/07 later register precise scratch/transfer requirements and backing capabilities. Do not wait for complete GPU kernels to build CPU admission.
- S08–S15 request leases and budget reservations; S10 asks whether candidate plans fit, S11–S12 propose residency/transfer changes, S14/S15 request state growth/checkpoints and S16/S17 enforce pressure and recovery.
- Produce versioned BudgetSnapshot and MemoryLease interfaces, allocator/residency/transfer accounting, stale-generation rejection and pressure diagnostics.

## Technical design

| Conceptual object | Required meaning |
|---|---|
| BudgetSnapshot | Timestamp/generation, observed host availability and constraints, distinct device limits, shared pool relationships, engine tracked committed/reserved bytes per purpose, pinned/staging limits, protected/pending amounts, OS safety headroom, telemetry uncertainty |
| MemoryLease | Allocation ID, generation, byte range/size/alignment, storage tier and owner/domain, access rights, lifecycle and pin/fence/ref state; a lease cannot outlive underlying storage |
| ResidencyEntry | ModelIdentity + tensor/representation (including format/device) + generation, canonical weight reference, valid mapped/resident/transformed copies, pending transfer state and mandatory/protected flags |
| StepTransaction | Reserve required allocations and output/state deltas as a unit, run with valid leases, then commit or roll back after completion/cancellation; no partial publish |

### Capacity accounting and admission

Track logical mapped size separately from observed residency and committed anonymous allocations. For host, use bounded model-mapping working-set estimates plus currently observed available memory, process/cgroup constraints and safety headroom. Existing OS availability readings already account for some resident allocations: reconcile rather than subtract the same committed memory twice. Count unique allocations by actual capacity pool and purpose; pinned bytes are a subset of physical RAM plus a separate pinning limit. On dGPU, VRAM is a distinct constrained pool and copies consume separate host/device bytes. Shared GPU allocations and CPU access on UMA draw from one physical capacity pool, with device and mapping constraints still enforced; GPU API-reported bytes are telemetry, not added to total RAM blindly. Distinguish file-backed page cache, anonymous/pinned allocations, driver/runtime overhead, virtual mappings and process RSS/PSS (overlapping observations are not a sum).

Reserve explicit mandatory weights/active tile footprint, native state/KV growth to admitted context, graph/runtime scratch, staging queues, temporary repacks and protected headroom. Model/context admission checks projected high-water marks across all involved pools, including simultaneously alive old/new copies during migration and maximum per-step scratch. A budget estimate never guarantees OS allocation success. Use checked byte arithmetic, conservative overhead allowances, versioned reservation leases and recheck just before allocating. If context/request cannot fit, give a precise memory reason and supported smaller scope; never silently shorten context or drop model experts. Adjust only at safe execution boundaries.

### Arenas and lifecycle

Create a small set of aligned reusable arenas (CPU scratch, device scratch, state, bounded staging, cache slots as required) based on qualified backend capabilities. Start with straightforward bounded slices and free-list/bump allocation for matching lifetimes; add sophisticated packing only when fragmentation or overhead is measured. Persistent workers reuse buffers. Store one authoritative mmap source; transformed caches are versioned by model hash, format, layout, kernel and device. Duplicate representation is permitted only when its measured benefit justifies additional memory. Zero-copy is a qualified backend property, not a default; lease lifetime spans all readers and producers.

Each allocation uses state transitions: reserved → allocated → valid/in-flight → retired → freed. Track fence or CPU completion witness for every operation; pending transfer destination is not valid or evictable until completed and published atomically. Reference/generation validation guards stale access, retry, device loss and model unload. Refuse eviction while leases or fences remain outstanding. Memory addresses are resolved only within a valid domain-specific lease; FFI/GPU operations must prove sizes/alignment and retained lifetime. CPU and GPU tasks may overlap while ownership permits, not while racing a writable region.

### Pressure control

Use current OS/device budget observations and coarse pressure signals to shrink evictable caches or temporarily stop admissions, prioritize mandatory working state, reduce optional scratch/concurrency, and stop speculative prefetch/drafting before destructive page pressure. S11 ranks evictable candidates; S05 validates safety, actual bytes freed and enforcement. S14 owns exact sequence-state validity; memory manager cannot discard native state or shorten a context behind its back. If safe reduction is impossible, cancel/refuse with reason. Migration/fallback must allocate destination only when it fits, complete transfer, validate state then switch ownership; on failure retain original where safe. No attempt to guarantee zero OS swapping, but avoid intentionally triggering sustained swap storms.

## Implementation sequence

1. CPU-only accounting and aligned bounded scratch allocations with leases/generation checks, rollback and high-water telemetry.
2. Wire S03 mapped weights and S04 native state reservations; correct baseline context admission.
3. Connect selected qualified GPU backend via S07, distinct/shared capacity handling, bounded host staging, fences and cleanup.
4. Wire S08 step transactions and S09 hybrid lifetimes; pressure injection and device-failure witnesses.
5. Expose policy-safe interfaces to S10–S12/14/15, including atomic migration, admission snapshots and reversible resizing governed by evidence.

## Failure and recovery

On OOM/failed pin/failed migration, release partial reservations, invalidate incomplete destinations and preserve committed state. Cancel transfers where safely supported; otherwise drain and prevent freeing in-flight storage. Device loss may invalidate device-only state; use CPU fallback only if its resource fit and correct committed recovery/replay are proven, otherwise explicitly terminate/reset. Mark stale lease/budget generation errors; no double free, stale pointer or partially published residency. Test adversarial late completion and repeated cancellation.

## Metrics and ablations

Track peak unique physical allocation by purpose, observed RSS/PSS and device memory separately, measured mapped/resident bytes, transient high-water, scratch reuse, allocation count/latency and fragmentation, pinned pool use, queue depth, page faults and pressure/cancellation outcomes. Compare fresh allocations versus reusable arenas, duplicate pack versus shared source, single vs double staging, and fixed vs pressure-aware reservation. Include cache/state competition via S11/14 without claiming cache hit rate alone improves latency.

## Acceptance checklist and evidence

- [ ] **S05-AC01:** Resource ledger distinguishes mapped/resident/committed/reserved and per-purpose bytes; shared pools not double-counted, pinning bounded.
- [ ] **S05-AC02:** CPU baseline admits valid model/context and rejects exceeding budget before destructive allocation; mandatory state/scratch/headroom protected.
- [ ] **S05-AC03:** Actual GPU transfers and concurrent CPU leases obey fence/generation lifetimes; stale pointers and in-flight eviction rejected.
- [ ] **S05-AC04:** Partial allocation, cancellation, failed migration and device loss leave no leaked reservations or inconsistent published residency.
- [ ] **S05-AC05:** Ordinary pressure enables safe reduction or explicit refusal without silently dropping experts/context; existing committed state preserved or explicitly discarded.
- [ ] **S05-AC06:** Measured peak/overhead and high-water traces verify budget accuracy on actual target hardware, with limitations marked; synthetic failures separately labelled.

Evidence: allocation ledger fixtures, pressure/fault tests, measured RSS/PSS/device trace, high-water/rollback records, and actual qualified device lifecycle witness.

## Sources and empirical decisions

[Keyhole architecture](https://github.com/iTroy0/Keyhole/blob/main/docs/architecture.md), [Zwaan memory planning](https://github.com/zwaan-labs/zwaan-inference/blob/main/docs/architecture/memory-planning.md), [FreeToken cache and decode design](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [llama.cpp MoE cache](https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md). Determine real memory overheads, UMA semantics, context sizes, staging/pin limits, headroom, allocator fragmentation and fallback viability experimentally.
