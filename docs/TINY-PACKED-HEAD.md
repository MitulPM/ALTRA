# Exact lossless output-head ablation (TinyStories only)

`altra tiny-packed-head-run MODEL SHA aos-v1|soa-v1 RAM_CAP_BYTES STEPS --ids ID ...`
executes the complete pinned TinyStories scalar graph for every prompt and decode position.
The candidate prepares a 9,792,000-byte lossless separate scale/payload-plane layout of
the 288×32,000 Q8_0 output head, checks byte-for-byte identity back to the source,
and executes the original scalar block accumulation order using that layout. The
reference executes the ordinary scalar graph and original AoS weight layout. The
candidate uses the same full transformer, KV state and final normalization functions;
no skipped transformer work, quantization rewrite, float expansion or automatic selection.
Only local ephemeral state exists, and no output receipt is returned for incomplete
execution. The entire source remains mapped and immutable; the packed head is an
additional allocation, not a memory saving. Both variants charge exact conservative
admission and bound context/steps; source/shape/unsupported options fail closed.

`tests/verify_packed_head_graph.py BINARY MODEL` performs fresh-process repeated
forward/reverse pairs at short (3 raw IDs) and longer (25 raw IDs) context, with
one pinned inherited CPU, and compares every full raw logit/K/V digest and emitted
token against the reference and ordinary scalar generation. The native report
separates layout construction + byte validation from whole-graph step time; raw
per-step timings and OS wait4 max RSS/wall time are retained. Digest instrumentation
is outside graph timing. Native preparation includes layout construction and
byte-level equality validation; external wall additionally includes load, fingerprint,
OS/startup and diagnostic cost. Linux only; neither hardware counters nor
controlled clocks/thermals are claimed. This scope measures one output shape, one
scalar ISA path and one worker, alongside independent multi-shape/ISA/thread
profiles elsewhere. It does not qualify other models or acceleration.

The candidate is eligible for further qualification only if **both** workloads'
median whole graph + preparation time is at least 5% lower, with every repeated
paired candidate faster; otherwise reject performance promotion and retain AoS.
No automatic/default change either way. Retain negative timing, memory cost,
and all raw pairs.

## S74 measured result

Eight exact paired whole-graph runs had bit-identical raw logits, K/V and IDs at every position, and matched ordinary scalar generation. All five refusals passed. Median graph + preparation short: 152.09 to 146.86 ms (3.44% lower); longer: 482.64 to 470.47 ms (2.52% lower, two candidate pairs slower). Extra allocation 9,792,000 bytes; preparation 4.83/5.22 ms; noisy peak RSS showed no demonstrated improvement. **Performance promotion rejected** under the frozen both-workloads >=5% and every-pair-faster gate; ordinary AoS remains default. Full raw pairs: [receipt](evidence/packed-head-s74-local.json).

The corrected exact S74 integrated binary repeated all eight pairs and five refusals with identical full state/logits and ordinary IDs. Short graph + preparation median 196.15 to 205.40 ms (+4.71%); longer 473.37 to 476.07 ms (+0.57%). Candidate rejected again; exact [corrected receipt](evidence/packed-head-s74-sparse-fixed.json).
