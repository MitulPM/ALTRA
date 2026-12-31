# Sprint 42 — Embedded lifecycle, explicit controls and measured provenance

Base `0d878f6af388da7c0d75b9d2b134ceca5b92ed95`.
Actual integrated native build SHA-256
`b0c03cb58fe1e8a592ce21feb52488f3c32b2d1a3e85b1393de869e0a8e284f6`;
491/491 native tests and 53 independent tooling tests passed. Independent actual
CLI, feature registry, optimization, packed KV and adapter tests passed.
The observed-build receipt binds the actual source, toolchain, binary and
qualification inputs without claiming official release authority.

- **C12-R5:** all scoped ordinary optimization switches now share the typed
  machine inventory, help and shell completions. Fixed real prompt-value
  dispatch collision (four option-like literal prompts); exact invalid flag
  and physical-mode refusal, actual off/lookup/separate target token parity.
  Physical power/thermal settings and unsupported adaptive algorithms remain
  held separately; no unsupported control silently activates.
- **C18-R1:** exact integrated native v2 C ABI, SHA-256
  `6c36cbc3dd54594e88c7f59587a0bacd103b888373968fc70e9bf576bd5bafb6`.
  25 application exports, five runtime hooks, ten package hashes, independent
  C11 and ctypes callbacks, cancel/error rollback and simultaneous isolated
  owner threads. Both actual callbacks rendezvoused on two OS threads for
  two rounds, all 16 opaque handles explicitly closed; caller-owned output,
  foreign-owner/reentrant refusal. Bounded synchronous four-lane batch
  stages every lane before commit; actual two-lane exact Tiny outputs and
  continuation. No async/shared-handle or general continuous batching claim.
- Native block32 K/V storage (Q8 and Q4 independently selected) has actual
  packed bytes and F32 scales, no F32 shadow; two independent numerical
  codecs and three full128-context cache runs verified. **Five of six actual
  quality layouts diverged**; one Q8-K/F32-V layout matched narrow discrete
  generation. These experimental paths remain explicit, and default
  precision/quality gates remain unchanged.
- Persistent owner-pinned declarative adapter catalog: three revisions, two
  module kinds, genuine GGUF and derived safetensors structural projection,
  13 corrupt/unknown/ownership refusals and ordinary recovered execution.
  Prior worker death, timeout and invalid protocol regressions passed.
  No arbitrary executable architecture or backend plugin acceptance.
- Observed local compiler provenance: exact 92 official BLOOD archive
  members, source/toolchain unchanged before and after, 230 source-manifest
  files, actual exact clang/linker/shared-library fingerprints; 65.116s
  measured build with explicit reused cache. Local signed schema2 candidate
  bound the exact provenance and build log, verified native Ed25519 and
  independent OpenSSL. Actual install8 IDs, promotion/uninstall,
  missing/tampered/preflight/mismatched receipt refusal and external data
  preserved. No official signing identity, public release or broad SBOM.
- Actual native Qwen Responses and Messages error replay: 13 routes, 15 JSON and seven SSE events validated; exact 224-token replay context and [40,2776] native continuation. Canonical order/whitespace accepted, duplicate/noninteger/injected error and one-use receipt replay refused. Qwen2 explicitly refuses an unsupported reasoning channel; Qwen3 metadata observation alone is not inference qualification.
- An actual separate empty-cache compiler build reproduced the first 7,102,664-byte executable byte-for-byte (same source, official archive, compiler/libraries and flags; warm 65.116s versus fresh 124.925s). Separate C ABI build also byte-identical. Advances frozen v8 S17-AC01 within same-host Linux scope, not independent host bootstrap or release qualification.
- Installed actual CPU resource-cycle qualification: 3,257,558-byte archive and 7,102,664-byte executable, six startup and eight exact generation repeats with per-child CPU/RSS/wall, two authenticated server idle windows around real generation, measured server SIGINT termination and separate actual cooperative loading/prefill/decode cancellation, deadline124 and exact restart. Advances S17-AC08. Shared Linux CPU timing, no physical laptop or thermal claim.
