# Sixth integration pass — explicit MoE comparator arithmetic

Base a58b79df0c3e08a8e4492b10151372ec505e4a20. The previous official full
LFM2-8B-A1B native run produced actual tokens but failed the exact held-out
comparison. This pass targets the numerical discrepancy, not the performance
or feature count.

The opt-in `moe-run-ids-compat` BLOOD track reuses the verified lane arithmetic,
F32 norm order, routing weights, Q8 activation projection and matching
attention/rotary/activation operation order. Default inference and the
original frozen profile remain intact. The harness registers this track
only for strict single-worker MoE; no automatic fallback or altered frozen
prompt. The hosted full-model run remains a narrow non-timing smoke, not
the five-pair gate.

An independent pinned GGML reference and native execution on actual verified
official selected layer-2 expert byte ranges agreed bit-for-bit on all
2,048 output floats, maximum absolute error zero. The retained sparse
witness does not qualify the full model. See
[the sparse comparator receipt](../evidence/sprint-11-moe-sparse-compat.json).
The ordinary range-bounded regression and exact comparator routing regression
also pass.

Integrated source check, 364/364 BLOOD native tests, build and 20/20
independent harness tests passed. Full-model hosted requalification
will be separate from this source proof.
