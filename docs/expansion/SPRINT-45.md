# Sprint 45 — Actual embedding batch/ABI, reasoning transport and dense diagnostics

Base `0db6c345c05c9955681032b58d4858436ed7bd76`.
Exact integrated native SHA
`a0ca081071997eed2c81d9aeaf1065ca3320b1db181819db1f864dc02fe97184`.
495/495 native BLOOD tests and 53 independent tests.
Exact prior CPU controls, CLI, feature/optimization inventory and native
optimization regression passed.

- **C19-R1:** actual dedicated official MiniLM full encoder with contextual
  token and sentence vectors, four pooling/normalization modes, one prepared
  model snapshot for bounded 1–4-input batches, explicit dimension and
  length checking, atomic refusal. Four actual inputs × four modes, 21,888
  independently compared coordinates, max error 1.92069e-6 within 1.5e-4,
  min cosine 0.999999999999606, eight exact individual sentence vectors,
  actual 128-token boundary, eight atomic refusals. Previous individual
  native verifier also passed (seven inputs, 2,688 coordinates,14 refusals).
- Additive v2 native MiniLM C ABI: exact integrated shared library SHA
  `d7720cb7af5f4e56bdf164c44c2356de8af24b41008e70a68499b0687bf7ba43`.
  29 application exports and five runtime hooks; exact generated header,
  archive manifest, actual C11 and independent ctypes 2,304 CLI-identical
  values including 128 IDs, independent NumPy max error 7.7845e-7 and
  13 refusal cases. Native Tiny callback/batch/independent overlapping
  owner-thread regression unchanged. Template rendering remains held.
- **C15-R5:** actual authenticated model-specific Qwen3 reasoning HTTP
  six-route API; native raw IDs and distinct genuine emitted reasoning/text
  channels, exact sync/SSE parity to native CLI for closed, disabled and
  open-cap cases, 16 JSON and 144 SSE events, real live first output
  precedes final generation. Mid-reasoning reset does not falsely finish;
  actual service recovery and unsupported/auth/model refusal. Existing
  Qwen2 structured tool/error/replay transport remains separate, and no
  universally compatible provider, generic tools, or fabricated reasoning
  claim. Receipts retain only channel hashes/counts.
- Explicit separate developer-only dense diagnostic arithmetic: 4/4 real
  greedy choices, first three actual full-vocabulary distributions nearly
  exact (KL 3.85e-14 / 3.15e-14 / 5.00e-15), fourth still numerically
  held at KL 0.0011078 (prior 0.0016475). Actual independent comparator
  arithmetic source proof 1,290,240 SwiGLU and 180,224 convolution values
  bit-exact, five prior activation quantization threshold differences
  explained. No old mode/default or tolerance change. Quality hold remains.
- First hosted S43 dense role audit stopped solely on missing NumPy in
  comparator subprocess; prior native operator/resource checks passed.
  Workflow now provisions the already hash-pinned numeric oracle in a
  private venv and invokes the role audit through it. This is a repair,
  not a claimed hosted rerun pass.
