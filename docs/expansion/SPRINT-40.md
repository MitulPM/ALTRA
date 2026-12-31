# Sprint 40 — Numerical policy, native operator contract, local signed candidates

Base `74f94ac056df7f28522361b93d4e4f41b5a9aec1`; exact integrated binary
SHA-256 `161e654e009156db0bb6d27d581a7ef93f1fae12e630581259408db475cd28cf`.
486/486 native tests, 47 independent; CLI 319 commands/332 forms/64 stable
wire verbs. Exact feature inventory and Tiny/Qwen2/Qwen3/Smol precision
regressions passed.

- **C28-R5 accepted:** actual explicit native Tiny strict/manual/auto/off
  numerical policy. Strict scalar bitwise repeated; strict typed F16/BF16
  candidate rejected with no tokens; safe auto selects strict F32 without
  relaxing the gate. Explicit bounded typed candidate measured max initialized
  K/V error 0.00883865 and logit error 0.02448702, exact independent ordinary
  typed and baseline output [263,931,29892]; tighter bound and invalid policy
  refusal. No whole-model quality or speed claim.
- **C30-R1 accepted:** versioned native operator registry 481 unique actual
  graph-mode/kernel/operator/storage cells, 32 exact independent layouts,
  18 incompatibility refusals. Five actual Tiny scalar/Q8, mixed generic,
  Qwen2 and dense LFM generation/precision receipts and full role audits
  crosschecked with native contract. Physical backend/plugin equivalence
  unavailable, not inferred.
- Actual explicit pressure-bound Tiny immutable context shrink25/17,
  retains prefix4/2 and recent tail18/12, removes21/29 and actually rebuilds
  then emits [931,29892,727] in each case. Eight negative tests and old
  checkpoint exact independent resume. No architecture-native sliding window.
- Actual exact author-pinned BERT uncased WordPiece metadata: 42 primary
  Google independent reference vectors with configured publisher limit100,
  11 refusals; scoped Unicode15 normalization and explicit unsupported cases.
  No BERT encoder inference, Unigram or arbitrary tokenizer variants.
- Four actual descriptive metadata-copy operations preserve all57 raw tensor
  descriptors and25,944,192 payload bytes; source unchanged, exact drop
  roundtrip, native inference exact. Explicit tokenizer-exact draft permits
  descriptive-only string differences and verifies real target commits;
  strict-header and mismatched tokenizer rejected, eight invariant-key
  and five unsafe-copy refusals. Auxiliary multimodal conversion held.
- Actual two-candidate detached Ed25519 local signed lifecycle: independently
  generated disposable keys destroyed, native + OpenSSL verification,
  exact source/archive/declared CycloneDX SBOM/license/receipt/log binding;
  actual S39/S40 archives installed, each eight expected native tokens,
  signed promotion, historical CAS rollback/reinstall old and exact owner
  explicit uninstall. Wrong key/changed signatures/files/receipt/manifest
  and unexpected data refused. External model/cache unchanged. No official
  release identity/signature, complete OS SBOM or reproducible compiler claim.
- S39 exact hosted sanitizer [run 53007450651](https://github.com/MitulPM/ALTRA/actions/runs/53007450651)
  matching Ubuntu clang19/compiler-rt availability passed; 4/4 native ASan
  and4/4 UBSan malformed parser tests. Actual advisory feed and release
  operational qualification still held. S39 Native Linux reference fixed
  and hosted green, plus hosted ARM64 CPU, dense, MoE and other scoped jobs.
- **C15-R3 accepted:** actual opt-in typed native Qwen Responses and Messages
  tool items, event sequencing, 13-route OpenAPI contract, 16 JSON and36 SSE
  validations. Actual constrained CLI and resident tool arguments
  {level:1,ok:true}, rendered176/output19 tokens, exact client-supplied
  result replay222 tokens→[785,1482]. Genuine native incremental argument
  SSE 1.228s/1.574s before last token. Ordered mismatch/delimiter/duplicate
  refusal and actual RST incomplete call not registered. No external tool
  execution, stateful previous_response_id, arbitrary parallel/media/reasoning
  claim. Existing text profiles unchanged.

**97/180 accepted (53.9%), 53 partial,30 open; 53 original partials remain.**
No main/tags/release or unqualified physical-device claims.
