# Qwen3 distinct 2+3 decisive teacher-forced diagnostic

The prior separate AVX2 2+3 test reached correct EOS but full reasoning IDs
diverged at index22 (native220 versus independently controlled Haswell5256).
This test freezes the exact 18 prompt IDs and 22 common generated tokens.
First compare explicit Haswell CPU DSO context512/batch32/F32 KV with
physical ubatch32 versus physical ubatch1 to isolate the independent
reference's batch arithmetic, rather than immediately changing native
kernels. Preserve complete 151,936 raw F32 logits and exact current
decisive token margin. Only then align the actual native serial graph.

The new native qwen3-avx2-distinct-trace command accepts only the exact
published Qwen3 digest and the hard-coded public synthetic prefix. It
runs the same native AVX2 graph, no alternate implementation, and records
full raw final logits plus exact selected tensor digests at the decisive
step. Ordinary and serving paths have tracing disabled; they do not emit
customer content. Matched stride/visible attention rows use corresponding
logical order; trace absence or unequal shapes are never counted as
matches. This diagnostic is not a fix, acceptance threshold relaxation,
or new default. Retain previous initial and distinct negative receipts.

Compile the independent tests/reference/qwen3_distinct_trace.c against
pinned b13368 official headers and libraries. Run
tests/verify_qwen3_distinct_trace.py with --consumer, --model,
--haswell-plugin, --frozen-distinct and --output-dir. This writes two
reference raw logit files, compressed selected tensor traces, and
actual-reference-batch.json. For the exact subsequently built native
binary, repeat with --reuse-reference --binary --binary-sha to align the
same actual reference conditions and retain actual-native.json.
