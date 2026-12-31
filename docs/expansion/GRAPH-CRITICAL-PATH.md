# Redacted actual Tiny serial graph critical-path trace

`tiny-graph-profile` operates only on the exact pinned Tiny artifact and the
existing CPU scalar/SIMD reference graph. It records actual embedding,
layer-specific attention/KV and feed-forward operator groups, final normalization,
output projection, state commit and greedy selection. The same native reference
step body executes with observer disabled and enabled. Records describe actual
serial dependency order, monotonic host start/end, inter-node gaps, phase and
CPU placement; they do not claim a measured driver queue wait or distinguish OS
preemption from observer/host bookkeeping. No GPU or asynchronous fence
qualification is implied. Logical packed tensor reads, KV reads/writes and
primary output payload are independently reconstructible from the exact GGUF
role shapes, not physical memory bandwidth. Per-node scratch is unknown;
the admitted aggregate workspace, actual allocated KV payload and observed
process RSS are reported separately.

Two disabled and two enabled passes are timed in ABBA order over the same
immutable model. Internal output/logit/state digests must agree across runs
and are not exposed. Only counts and model/build/observed hardware identities
are serialized, never raw prompt/output IDs, those digests, logits or private
paths. The bounded observer retains at most 512 records per trace, explicitly
counts overflow without stopping compute, and distinguishes complete-path
reconstruction from retained-prefix reconstruction. Measured overhead is a
paired observation, not a universal ceiling or product speed claim.
