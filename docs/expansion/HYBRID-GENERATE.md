# Explicit laptop CPU + GPU generation candidate

The experimental ordinary `generate` entry point on Linux x64 can request a
fixed GPU row prefix and a CPU suffix for the publisher-pinned LiquidAI
LFM2.5-2.6B Q8_0 GGUF. No automatic device choice, fallback, private driver
installation, lossy quantization, text/sampling/agent adapter, arbitrary model,
physical GPU qualification or speed claim is implied. CPU generation is unchanged.

```sh
altra generate --model /absolute/path/LFM2.5-2.6B-Q8_0.gguf \
  --sha256 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9 \
  --backend opencl --device gpu --hybrid-percent 25 \
  --hybrid-placement resident --ram-limit 6442450944 \
  --vram-limit 1073741824 --host-staging-limit 134217728 \
  --context 16 --max-tokens 4 --deadline 120000 --overlap true \
  --fallback refuse --mode scalar --ids 124894
```

All caps are bytes and mandatory. A driver-enumerated GPU is required before
opening the model. Driver allocations remain separately bounded. Unknown memory
topology is conservatively accounted: model mapping, state/quality trial/scratch,
full declared device and staging caps, and reserved headroom must fit both the
explicit RAM limit and observed available host RAM. This does not assert actual
physical/UMA RSS. `stream` is a lower-commitment alternative (device cap <=512 MiB,
staging >= device cap); `resident` admits the planned packed GPU prefixes as a
whole or refuses. `--overlap false` is the matched serial control. The first
complete decoder step must match scalar CPU logits and state exactly and actually
execute both row types. Model bytes are rehashed before buffered output becomes
visible. Deadlines/signals are checked at resource-safe boundaries, not arbitrary
in-flight driver calls.

The JSON receipts report actual row counts, device timing samples, transfer
bytes, CPU/wait measurements, resident admissions/reuses, caps and final source
identity. Do not confuse driver-reported device execution with independent
physical-GPU, UMA or speed qualification.

## Required physical laptop witness

On a real target laptop, independently record the driver/version/device ID,
actual GPU hardware, physical shared-memory topology and available memory. Use
the exact native binary and publisher SHA above. Capture CPU scalar control at
the identical context/prompt/output cap and arithmetic, stream serial/overlap,
and resident serial/overlap. Require matching generated IDs and independent
full-state/logit samples, no fallback, both row counts positive, bounded peak
RSS and device allocations, repeated matched total latency/TTFT/decode and
memory/thermal observations; report any unsupported counter as unknown. Report
cold admission separately from warmed per-token work. If strict equality or fit
fails, retain the refusal and do not claim the candidate is qualified.

On a Linux no-GPU host, run the independent negative-path witness:
`python tests/verify_hybrid_generate_refusals.py /path/to/altra --receipt /tmp/hybrid-refusal.json`.
The counterfeit exact-size sparse model must never be opened or accessed.
