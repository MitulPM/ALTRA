# Sprint 47 — Explicit longer-context diagnostic, direct I/O and optional provider ABI

Base `389d35f40521ada4a104519c9d3c3be5960377dc`.
Exact final candidate native SHA-256
`eef99f99befa3803f6a68cef79e82453c6d7dc311760b3c6c5b5d285a0f7db57`.
501/501 native tests and 53/53 independent tooling tests. Exact CLI,
feature/optimization inventory, CPU constraints, optimization and native
runtime-floor regressions passed.

- **C16-R3:** Actual official OpenAI 3.77.0 and Anthropic 2.25.0 SDK
  using explicit pinned local model/loopback/API auth on exact S46 binary,
  real typed Responses/Messages/tool result replay, SSE, token usage,
  one-use refusal; official OpenAI client actual two normalized 384D
  MiniLM embeddings. Disposable SDK-driven repository task: genuine
  finite native call, validated fixed status.json modification, initial
  failing test corrected, genuine test output returned to native model,
  repeated receipt refused, exact outside sentinel/source unchanged,
  no cloud dispatch. No named hosted agent qualification.
- C16-R1 moves open to partial: official SDKs actually observed, named
  harnesses remain unqualified. Actual restricted OpenCode evaluation
  preflight failed before download/run (official release digest recorded):
  disconnected network namespace denied loopback enable, actual isolated
  TCP connect errno101 despite listener bind. No sandbox bypass, no
  external model/service, zero agent HTTP calls.
- **C18-R6:** optional versioned declarative native provider (40
  application exports + five runtime hooks), same native projection
  code as fixed isolated CLI worker; owned exact manifest, private
  owner-thread lifetime, caller-owned output and exact artifact digest.
  Actual pinned Tiny GGUF three and official MiniLM safetensors four
  fields match worker receipt bytes; incompatible manifest, format,
  buffer, stale/type/foreign owner and digest controls, real worker
  death/timeout/invalid reply isolation. No arbitrary executable
  plugins, dynamic backend loading or general architecture extension.
- Explicit actual native Linux x86-64 direct to sealed immutable
  copy, verified O_DIRECT descriptor and aligned read buffer (64KiB
  alignment/1MiB windows), exact partial EOF and complete artifact SHA,
  no fallback, reserved scratch/copy/headroom. Real Tiny 26,671,328
  and Qwen 675,710,816 bytes copied, identical native reference IDs,
  kernel seals, exact independent EOF and wrong-digest/symlink/malformed/
  one-byte-under cap refusals. Small-file physical lock remains
  separate; full-model lock and physical cache-bypass measurement
  remain held.
- Explicit 128-context developer diagnostic, prior modes and
  production default unchanged. Predeclared independent official
  comparator batch32 held-out gate **failed**: three 16/17/80-token
  prompts, 384,000 normalized LP values, all six native greedy IDs
  exact, only one strict distribution pass. 16-token max error
  3.442e-6 vs2e-6; 80-token KL .000673029928/max .227234248.
  Actual source diagnosis shows exact independent comparator
  **serial** ubatch1 raw 80-token logits byte-identical to native,
  but serial vs frozen batch32 has the same failure. This distinguishes
  execution arithmetic without changing the frozen gate. Broader
  quality and performance still held.
- Optional upstream SDK witness now registers all nine exact official
  selected-wheel hashes/licensing and separate observed inherited
  host dependency versions in deterministic inventory. Actual
  current-lock OSV query no returned active matches for 18 exact Python
  direct-package pins and two action commits; 27 unmapped direct
  artifacts and observed host advisory matches remain held. No new
  application runtime dependencies or blanket security clearance.
- Cross-target guard repair: detected real Windows compiler reachability
  error inherited from Linux-only model-lock call; explicit platform
  guards added to mlock and direct I/O. Actual full Windows x64 cross-IR
  verification of exact combined root source, 217 shards inspected with
  no leaked Linux-only calls; cross-IR is source/target evidence only,
  not actual Windows execution.
  Exact combined macOS ARM64 cross-IR also passed (216 shards).
  Both targets contain no leaked Linux-only ALTRA lock/direct/affinity
  calls; legitimate platform standard library dependencies remain.
  No actual link/run certification inferred.
