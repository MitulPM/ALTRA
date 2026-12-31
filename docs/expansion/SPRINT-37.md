# Sprint 37 — Real two-model residence, auto prompt mode and calibrated cache

Base `2bb18e6717b3102f0c365881e50a10296c724c00`; exact integrated native
binary SHA `185ba6f4bfcf004cc5fdc715c74c752878306be0db9fbd7caf1df9b081848993`.
479/479 native and 47 independent tests; 300 CLI commands/312 forms/62 stable
wire verbs and six invalid cases. Actual support and feature checks passed.

- **C17-R2 accepted:** two exact simultaneously resident native Tiny/Qwen
  mappings confirmed in 46 real Linux process map observations, independent
  pending capacity [1,2], 47 schema responses, exact model alias/SHA and
  vocabulary, no substitution, two owner FIFO/RR dispatches [3,4,5], real
  active cancellation without partial output. Actual outputs Tiny
  [9038,2501,263]/[526,366,2599] and Qwen [271,40,1079]. Additional actual
  100ms dual deadline behind active Qwen, expiry before dispatch, cancel
  and next Tiny recovery, four startup refusals; previous single queue
  regression 74 responses passed. Serial CPU worker, not parallel graphs.
- **C13-R4 accepted:** actual same-arithmetic guarded positive calibration
  and exact cached certificate selection tied to current model/build/host/
  profile revision, 9,449,472-byte reservation reduction, identical full
  initialized KV/logits/output. Six wrong/pressure/manual constraints
  explicitly refuse, actual fresh guarded retune, unavailable finite thermal
  limit refuses, explicit unlimited thermal admission, byte-identical
  registry and no OS mutation. Physical thermal/GPU qualification separate.
- **C07-R5 accepted (previously open):** actual five exact known model
  profiles selecting Tiny completion, LFM/Smol/Qwen instruction and role
  chat via exact templates, explicit raw IDs and completion override, Coder
  FIM native PSM identical actual insertion to previous adapter. 24 wrong
  request/digest/control/capacity refusals, no filename guess or fallback.
- Actual kernel-visible Linux hardware discovery normal9/logical and9
  visible package/core pairs, restricted taskset CPU0 1/1, hypervisor flag
  true, independent memory total10,451,402,752 and null unavailable
  NUMA/P-E/cgroup/powercap. No claim physical topology, unavailable sensors
  or cross-OS certification. C10-R3 remains partial.
- Independent read-only audit of frozen original v8 112 criteria, all18 spec
  hashes independently matched. `docs/V8-ACCEPTANCE-GAP.md` and CSV cover
  exact preceding committed candidate; 46 documentary scoped,31 partial,
  30 external hardware/target,5 quality held. Separate from expansion ledger
  and not a fresh installed acceptance run. Current new evidence recorded in
  expansion ledger; do not inflate the v8 count without criterion review.

**87/180 fully accepted (48.3%), 63 partial, 30 open; 62 original partials
remain.** No public release, OS signing or physical accelerator claim.
