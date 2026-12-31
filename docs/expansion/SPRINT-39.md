# Sprint 39 — Scoped offline process restriction, durable owner queue and actual calibration matrix

Base `367c645ad0c1fce279d39d66de30fc615b636d96`; final exact native
binary SHA-256 `5aa973afe5ab772e24b4b554381374f151ef79c1a4abeb1df6c981244d50b2f8`.
483/483 native, 47 independent tests; CLI 311 commands/324 forms/62 stable
wire verbs. Feature inventory and actual help agree, prior Linux hosted
feature-flags discrepancy corrected (all declared manual-memory flags now
listed and expected exactly). Native feature/schema and managed-reclaim
lock/recovery regressions pass locally; hosted qualification separate.

- Actual Linux default-deny offline sandbox: system libseccomp dynamically
  loaded, TSYNC, kernel count1→2, NoNewPrivs and seccomp2 actual, write-open,
  network socket and exec EPERM. Exact Tiny [9038,2501,263,931] matches
  ordinary generation, no persistent files, private sentinel untouched,
  missing/wrong SHA, symlink and multiworker refused. Unsupported OS or
  filter failure refuses; filesystem read confidentiality is **not** claimed.
- Actual five admitted tokenizer profiles: 78 exact multilingual independent
  b13368 ID-and-byte vectors, 2 Smol reference lossy refusal, 20 malformed
  UTF-8 terminal refusals with raw byte preservation, 5 exact NUL round trip.
  Exact S38 evidence of unchanged tokenizer algorithms, no generalized model
  family claim.
- Real persistent calibration matrix: three local representative Tiny story
  sequences, 42 token samples, 4,608 pooled F64 columns independent graph
  parity, exact ordered merge and checksum-bound private save/show/reuse;
  native changed6/preserved51 weights, 3,409/3,456 weighted blocks improved,
  none worse, independent32k logits maximum absolute error1.66893e-5 and
  actual [263,931]. 20 refusal cases, source unchanged; original direct
  independent recipe exact regression. Optional target optimizer not enabled.
- Exact admitted CPU role audit: 405 tensors across Tiny Q8, Q4_K_M and
  Qwen2; 663 complete first/last packed/decoded row hashes match pinned
  independent GGML, three structurally legal unknown roles and wrong SHA
  denied. Actual explicit 675,710,816-byte Qwen Linux sealed anonymous
  mapping with seal mask15, five real external EPERM mutation probes and
  exact eight ordinary IDs [14582,220,16,25,3555,374,279,6672]. Default
  mapping and broader physical backends, MoE/aux/projector roles unqualified.
- Distinct native draft artifact verifies actual 10 proposed,7 accepted,
  1 mismatch window, all8 committed target IDs exact independent ordinary
  greedy. Explicit depth0/confidence100% no proposals, 9 negative cases;
  bounded CPU same-header variant, no performance/learned-drafter/MTP claim.
- Native durable dual queue authorized drain, exact complete-only owner
  journal, safe restart result retrieval, real Linux signal143/SIGTERM and
  130/SIGINT. Owner isolation, duplicate rejection, raw bearer not stored,
  cancelling omits record. Additional actual 174-response witness: real
  expiry and cancel omit history, immutable journal collision refuses
  publish with zero IDs, marker unchanged and corrupt/duplicate restart
  refused. Legacy dual45 and single83 regressions pass.
- Independent hosted native ASan/UBSan workflow added for exact pinned
  compiler and matching compiler-rt (local archives genuinely missing).
  Sanitizer result pending; no fake success or release signing.

**94/180 accepted (52.2%), 56 partial,30 open; 56 original partials remain.**
Four closures: C06-R3, C23-R5, C17-R6 (original cohort) and C05-R3
(previously open). No main/tag/release or physical GPU claims.
