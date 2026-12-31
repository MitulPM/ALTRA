# Sprint 38 — Role-compatible GGUF, precise actual CPU memory and policy

Base `aef855b558aa06ff5d89cae46f81e5b3dbd2cceb`; exact final native binary
SHA-256 `478075448a0c2689197b26acbe8ba14ca746b60469665a131a20b65474778334`.
481/481 native and 47 independent tests, 301 CLI commands/314 forms/62 stable
wire verbs, exact feature schema. Initial native parser test caught a real
path suffix mismatch in smaps; fixed by parsing all five mandatory fields
and matching the full absolute path, retained the failed assertion and new
adversarial tests. Final native suite green.

- **C02-R6 accepted:** actual independent precision receipts from all
  supported CPU reference graph families, additional actual Qwen3 q8zen4
  310 tensors/token1479 and Smol272/token56 at S37; actual official 8.868GB
  MoE hosted [run 53003567198](https://github.com/MitulPM/ALTRA/actions/runs/53003567198),
  exact scalar and moe-compat tokens37009, 256 tensors and 8,866,035,456 packed
  bytes. Supported explicit storage/compute/activation/accumulator/KV paths,
  fail-closed unsupported types, no silent lossy fallback or full model
  float expansion. Broader physical accelerator/numerical quality separate.
- **C24-R2 accepted:** actual process VmRSS700,067,840, VmSize715,849,728,
  PSS248,029,184 and kernel Referenced700,067,840; model smaps independent
  exact Tiny16,842,752 and Qwen675,713,024; reservations33,554,432 and
  23,950,336. Actual committed context0→1→2→3, stage and cancel/recovery,
  39 wire validations and owner/admin redaction, 47 dual and80 legacy
  single regression responses. No persistent KV/cache in this queue;
  actual CPU GPU transfer zero; pressure/battery/thermal unavailable null.
- Known graph-role trailing-singleton normalization now admits actual
  upstream Q4_K_M GGUF without changing raw descriptor/bytes. All57
  padded descriptors and packed tensor bytes exact, native/upstream 32k
  logit bytes identical and IDs [471,278], three deceptive equal-element
  nonlogical shapes structurally inspectable but runtime-refused. Source
  rank retained; earlier S36 raw container refusal superseded by actual
  this narrow fix. General imatrix/UD, unknown roles/architectures remain.
- Actual explicit Tiny scalar mmap and Linux sealed read with fit/RAM
  constraints, named profile and output parity. Reservation313,653,472
  vs341,373,376 bytes includes copy, one-byte-under-limit refusal before
  content read, 10 invalid/unimplemented controls refused. No mlock,
  direct-I/O, physical accelerator or RSS claim. C12-R4 partial.
- S37 hosted Native Linux failed actual managed-store crash witness race
  (did not observe lock before process exit). Fixed the independent test
  to observe actual Linux kernel-held PID lock, stop the disposable
  process while lock remains, verify competing native busy, kill and
  verify recovery. Actual exact S37 and S38 tests pass, no relaxed gate or
  production delay. Hosted requalification pending. S37 macOS ARM64,
  Windows x64 and ARM64 installed portable tests green.
- **C07-R6 accepted:** official pinned Qwen Jinja reference long history
  26/340 IDs and25/326 byte/token exact; initial tool declaration exact.
  Two actual native parallel model-generated calls followed by ordered
  client results, semantic JSON and framing exact, canonical comparator
  reserializes JSON differently (not a byte exact claim). Original actual
  emitted bytes and complete234-token replay comparator-tokenized exact,
  actual continuation [785] and three invalid receipts/results refuse.
  External agent host remains unqualified.
- Actual 2×2 dense arithmetic ablation 2,048,000 aligned values. Only
  combined Q8 activation lane and f32 RMS compat matches all4 greedy;
  fast, q8-only, rms-only each3/4. Decisive reference token22 vs fast1278,
  margin fast−.274529, q8-only−.299869, rms-only−.274526, compat+.0656605;
  KL .006530039/.005514343/.006530205/.002743649. Both original modes
  exactly preserved. Qwen independent reference batch32/2 equal, ub1 worse,
  b1/ub1 upstream abort; strict classifier numerical gate remains held.

**90/180 accepted (50.0%), 60 partial,30 open; 59 original partials remain.**
No main/tags/releases, no physical hardware claim.
