# Qualification matrix (v8 / S01, S18)

This is a runnable acceptance plan, not a performance victory or a release.
Run with a pinned native ALTRA binary, official llama.cpp b13368
(commit `7b923e60a`), and exact local model files. Set absolute variables:

```sh
ALTRA=/absolute/path/altra
LLAMA_SERVER=/absolute/path/llama-server
STORIES=/absolute/path/stories15M-q8_0.gguf
DENSE=/absolute/path/LFM2.5-2.6B-Q8_0.gguf
MOE=/absolute/path/LFM2-8B-A1B-Q8_0.gguf
```

## External quality matrix

Frozen `tests/benchmark_profiles.json` defines the exact official profile hashes,
raw prompt IDs, vocabulary, output counts and nominal context. The strict
adapter uses CPU only, intended single worker, fp32 comparator KV, greedy,
no speculative generation or prompt-cache hits. Actual comparator batch/ubatch
32 differs from ALTRA serial prompt stepping. A successful output quality
witness does **not** establish equivalent timing phases.

```sh
python3 tests/qualify_model_matrix.py --profile stories15m-q8 \
  --altra "$ALTRA" --server "$LLAMA_SERVER" --model "$STORIES" \
  --output stories-strict.json
python3 tests/qualify_model_matrix.py --profile lfm25-dense-q8 \
  --altra "$ALTRA" --server "$LLAMA_SERVER" --model "$DENSE" \
  --output dense-strict.json
python3 tests/qualify_model_matrix.py --profile lfm2-moe-q8 \
  --altra "$ALTRA" --server "$LLAMA_SERVER" --model "$MOE" \
  --output moe-strict.json
python3 tests/qualify_model_matrix.py --profile lfm25-dense-q8 \
  --track best_supported --workers 4 --altra "$ALTRA" \
  --server "$LLAMA_SERVER" --model "$DENSE" --output dense-tuned.json
```

The best-supported track is separate: ALTRA dense fused execution with
explicit requested workers and llama.cpp with the same requested worker
setting. ALTRA may clamp workers to the host quota. No automated claim that
these settings are optimal. Tiny and MoE have no documented tuned comparator
adapter and are rejected in that track. Missing MoE weights are reported
as blocked; the runner never downloads a model. `--smoke-repeats 1`
is an explicit preliminary check, not five-run acceptance.

Each raw response, exact argv, tool/provider identities, manifest hash,
token comparison, elapsed time, cache count, and failure remains in the
exclusive output file. The summary is deterministic given the retained
observations. Early EOS is unqualified rather than filled with fabricated IDs.
The external server is loopback-only with ephemeral API key, no proxy and
no public exposure. Never compare resident server engine phase times with
ALTRA's fresh process time as a relative speedup.

## Explicit arithmetic repair tracks (sprint 06)

The original commands remain unchanged, including their failed held-out comparisons.
The registered alternate modes preserve the frozen profile and require one worker.

```sh
python3 tests/qualify_model_matrix.py --profile stories15m-q8 --arithmetic x86-q8-activation \
  --altra "$ALTRA" --server "$LLAMA_SERVER" --model "$STORIES" --output stories-q8a.json
python3 tests/qualify_model_matrix.py --profile lfm25-dense-q8 --arithmetic x86-q8-activation-lanes \
  --altra "$ALTRA" --server "$LLAMA_SERVER" --model "$DENSE" --output dense-compat.json
```

Isolated actual native builds matched 15/15 TinyStories and 10/10 LFM dense measured
pairs in these explicitly selected modes, with raw token results, binary/model
identities and noncomparable timing boundaries recorded in
[evidence/sprint-06-tiny-quality.json](evidence/sprint-06-tiny-quality.json) and
[evidence/sprint-06-dense-quality.json](evidence/sprint-06-dense-quality.json).
These are frozen narrow exact-token quality gates, not full logit equality,
full-model MoE, speed comparisons or hardware qualification.

## Internal ablations

All rows require exact model/prompt/budget identity and valid output parity;
each path needs at least five alternating paired measured repeats, actual
hardware observations, and retained failures. Commands below are exact
implemented CLI entry points, not results. Use separate trace files and repeat
the same arguments. A shell loop alone does not confer matched quality.

| v8 question | Baseline / variant commands | Acceptance hold |
|---|---|---|
| CPU scalar vs SIMD | `$ALTRA bench "$ALTRA" "$STORIES" 8 5 1 9038 2501` | internal process pair; no external speed claim |
| Dense scalar vs SIMD | `$ALTRA lfm-bench "$ALTRA" "$DENSE" 3 5 124894 35808` | native model, may take time |
| Dense prefill optimized vs baseline | `$ALTRA lfm-bench-prefill "$ALTRA" "$DENSE" 3 5 124894 35808` | output parity + same boundaries |
| Fused vs serial | `$ALTRA lfm-run-ids-fast "$DENSE" 3 124894 35808` / `$ALTRA lfm-run-ids-fused "$DENSE" 3 4 124894 35808` | compare worker setting and trace real run |
| Worker parallelism | `$ALTRA lfm-run-ids-parallel "$DENSE" 3 4 124894 35808` | store effective workers; no synthetic crossover claim |
| Actual phase costs | `$ALTRA tiny-profile-run "$STORIES" 8 fast 1 9038 2501` / `$ALTRA lfm-profile-run "$DENSE" 3 1 124894 35808` | setup/prefill/first-ready/decode boundaries differ from server TTFT |
| Batched prefill | `$ALTRA lfm-batched "$DENSE" 3 1 fast 124894 35808` / same with chunk `8` | include longer common supported prompt |
| Speculation modes | `$ALTRA lfm-speculate "$DENSE" 3 off 0 124894 35808` / `fixed 2` / `adaptive 2` in same position | verified target output, drafts/committed counts, end-to-end time |
| Native prefix reuse | `$ALTRA lfm-checkpoint-save "$DENSE" PRIVATE_DIR 128 124894 35808` then `$ALTRA lfm-checkpoint-resume "$DENSE" PRIVATE_DIR REVISION 3 124894 35808` | use exact receipt revision, private disposable path; compare equivalent state |
| CPU/GPU split and overlap | `$ALTRA gpu-probe`; `$ALTRA lfm-graph "$DENSE" 3 30 256 128 serial refuse 124894 35808` / same with `overlap` | actual qualified GPU required, refuse if absent; overlap timing, transfer bytes, no phantom GPU |
| Scoped expert/cache policies | `$ALTRA cache-replay synthetic CALIBRATION_CSV EVALUATION_CSV 67108864` / `attested` only when real expert trace exists | never treat trace replay as actual model latency; separate learned/held-out trace |
| Full official MoE | `$ALTRA moe-run-ids "$MOE" 3 1` | actual whole official file, hash, memory fit; unavailable file blocks |
| Sustained/pressure | `python3 tests/qualify_sustained.py --binary "$ALTRA" --model "$STORIES" --output sustained.jsonl` | default >=600s per condition; smoke mode is not sustained/laptop |
| Recovery/cancel | `python3 tests/verify_cancel.py --binary "$ALTRA" --model "$STORIES" --output cancel.json` | actual signal and cleanup checks only for tested CPU path |
| Reproducible package | `python3 tests/verify_package.py --package-script scripts/package-linux.sh --binary "$ALTRA" --model "$STORIES" --output package.json` | reproducible archive from same binary, not independently reproduced compiler build |

## Unqualified matrix cells

- Actual laptop CPU/GPU/hybrid, GPU-only, thermally stabilized and battery
  operation: equipment and measurements required.
- Pithos, PolyStrata, Strata, and other competitors: require separately pinned
  compatible adapters and artifacts, currently unavailable in this harness.
- Long-context 512/2K/8K, code/summarization/retrieval and conversation
  workloads: test only when the selected model's actual supported context and
  template permit them. Common raw token cases are not user-task validation.
- Static-vs-adaptive full runtime policy, cache-disabled/LRU/frequency/
  cost-weighted, predictive prefetch, alternate KV precision, verified GPU
  and energy mode require identical ordinary workload and measured traces.
  Source policy fixtures or replay evidence cannot satisfy end-to-end gates.
- Full external quality and performance gates remain distinct. No sum of
  isolated speedups, no universal performance claim.
