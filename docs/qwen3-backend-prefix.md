# Frozen Qwen3 hosted numerical divergence: backend factor experiment

The hosted x86-64 S50 run used an observed AMD EPYC 7763 class CPU with
AVX2/FMA but no AVX512F. The earlier local successful comparator used a
different CPU class with AVX512F/VNNI. The pinned b13368 comparator
distribution ships several CPU DSOs; release/build identity alone does
not identify the numerical backend chosen at runtime.

This independent experiment explicitly registers one official CPU
plugin at a time (haswell AVX2 or zen4 AVX512) in a test-only C consumer,
with zero pre-registered backends, exactly one CPU device and no GPU
offload. It compares the first 40 generated IDs across the decisive
frozen failure index35, same 18 prompt IDs, same official Qwen3 model,
CPU single-worker, batch/physical microbatch32, context512 and F32 KV.
The actual loaded plugin and digest are recorded. This is not proof of
which DSO the prior hosted server selected (its startup log was not
retained), not a new hosted run, and not a replacement for the prior
failed exact-parity test. The negative hosted evidence remains frozen.

Compile tests/reference/qwen3_backend_prefix.c against the pinned
b13368 headers and official comparator DSOs, then use
tests/verify_qwen3_backend_prefix.py with --consumer, --model,
--comparator-dir, --hosted-negative and --output. The independent
consumer uses no ALTRA engine code or runtime dependency.
