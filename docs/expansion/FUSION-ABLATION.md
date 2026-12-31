# Explicit actual dense FFN pairing ablation

The exact pinned LFM2.5 Q8 model uses its existing CPU fast/SIMD arithmetic
and ordinary generation schedule in both arms (skip only unused prefill heads).
The paired arm invokes the existing fused Q8 gate/up projection on terminal
prefill and decode positions; the separate arm invokes the same independent
matvecs. A completed pair counter increments after actual kernel/join success,
not on planned work. No alternate scalar/comparator arithmetic, GPU, or
graph-capture implementation is inferred.

Six resident passes follow AB BA AB order to compare three paired samples.
Each carries the complete realized KV payload, committed recurrent-state and
available full logits fingerprints at every committed position; exact output
and all authoritative states must agree. Measured whole-token computation
includes prefill, scalar scheduling, projection and greedy selection but
excludes diagnostic hash/JSON work; diagnostic wall and process memory
observations are reported separately. The private model mapping is shared,
actual state payload and admitted reserve are explicit, per-pass RSS is
observed process-wide and peak RSS is cumulative rather than per-node.

The independent short and longer frozen workloads compare the actual ordinary
fast CLI outside measured pairs. Eligibility requires exact parity and every
paired sample at least 5% faster on both workloads. No automatic promotion or
physical laptop performance promise follows even if this gate wins. Isolated
projection microbench results no longer automatically enable fusion in legacy
auto/chat; the explicit fused diagnostic/ordinary override remains selectable
for experimentation. GPU graph capture explicitly refuses before model I/O.
