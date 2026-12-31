# Independent draft CPU workers

`--spec-type separate --draft-threads 1|2` (default 1) explicitly selects
the native Tiny CPU draft's scalar projection execution; the target is
still the original one-calling-thread F32 verifier. Both the ordinary
raw-ID command and direct `tiny-draft-verify` accept the setting. Two-worker
mode is restricted to Linux with at least two effective inherited CPUs and
native task pool width; unsupported affinity/quota/worker counts are refused
before model header access. No host settings or affinity are changed.

Each two-worker draft projection partitions its actual packed weight rows
into two disjoint contiguous slices. Each task uses the same validated
scalar F32/Q8_0/Q4_K row arithmetic as the one-worker path, borrows the
immutable weight and input slices, owns its output chunk, and joins before
ordered publication. Task failure or cancellation refuses output rather
than substituting a serial/SIMD path. The draft's independent F32/F16/BF16
KV state and target verification semantics are unchanged. An extra
524,288 bytes is conservatively reserved for parallel temporary output
chunks and allocation overhead (not a process-RSS guarantee); the budget
adds this charge before mapping.

Native stderr emits a typed `ALTRA draft-worker-final` receipt only after
actual completed joins and exact projection-count/row geometry checks.
The first and each output-head projection's task return contains a
read-only Linux thread observation; only aggregate sample counts and
distinct observed thread count are emitted, never actual TIDs. A count
does not prove physical simultaneity, CPU-core pairing, energy savings or
performance superiority. Unknown observations remain counted separately.

The actual independent witness compares complete proposals, confidence and
committed token traces against one worker on both Q4_K converted and
deliberately mismatched Q8 exact-header drafts, across all three cache
types under inherited two-CPU `taskset`. It also checks actual joins,
observed distinct OS threads, full geometry and format counts, exact
budget and one-byte-under refusal, and one-CPU affinity refusal. See
`tests/verify_draft_workers.py`. GPU, larger worker counts, non-Linux
parallel execution and physical performance remain separate.
