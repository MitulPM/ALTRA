# Separate prefill/decode CPU worker dispatch

Explicit Linux inherited-affinity policy now admits independent counts for the exact official LFM2.5 dense Q8 model in ordinary fast SIMD arithmetic:

```
altra cpu-policy-run inherit 2 inherit inherit cpu cpu --model /model.gguf --sha256 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9 --mode fast --context 8 --max-tokens 2 --threads 1 --ids 124894 585
```

The positional count controls all prompt positions (including first-logits production), while `--threads` controls actual later generated-token continuations. Shared native LFM state and graph execution use the same SIMD Q8 row arithmetic whether serial or partitioned. Successful each-matvec row partition joins are counted by the actual kernel after transactional publication; receipt `ALTRA cpu-phase-dispatch` records per-phase positions, matrix counts, rows, serial calls, and joined partition counts/min/max. Counts must match the requested explicit policy (no silent thread-cap reduction). No claim of physically simultaneous worker threads or throughput speedup.

Only Linux inherited affinity; both requested counts separately fit the allowed mask, known quota and task pool. Exact model identity and full graph/memory admission still required. Scope context ≤128, output ≤16, raw IDs. Independent policy with no executed decode refuses rather than claim both phases. NUMA and priority only inherit, CPU device/backend only; no OS mutation. Other generators keep the previous shared-worker requirements. Ordinary default generation is unchanged. Polling, OS power-plan changes, BLAS/Accelerate and cross-platform independent phase dispatch remain unqualified; C10-R4 is partial.
