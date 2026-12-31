# Exact last-token-only Q8 resident prefill

Baseline develop `edf9ee4` (explicit native Q8 resident mode with SIMD dot).
Scope: exact pinned TinyStories Q8 artifact and the existing opt-in native
raw route `serve-local-q8a`; no scalar, OpenAI, SSE, CLI or non-pinned raw
artifact behavior change. The model's ordinary startup executes a complete
output head and verifies digest on the retained mapped file. Only when the
explicit raw Q8 arithmetic and verified digest both match does the raw
request skip vocabulary projection for nonterminal prefill positions.

The shared transformer body still computes all 6 layers, updates K/V,
evaluates final RMSNorm, validates output tensor shape/type/span and the
same activation block finiteness/binary16 scaling prerequisites. The
startup projection establishes finite immutable Q8 output scales; given
two finite half scales <=65504 and signed block product sum <=32*128*127,
nine accumulated output terms cannot overflow F32. Consequently no
discarded logits could fail finiteness on admitted pinned artifact. The
position commits only after these checks; malformed/unadmitted artifacts
continue through ordinary full logits. As before, tentative slots after a
failed step are excluded by committed position and overwritten on retry.
Final prompt token and every generated step retain actual logits; all KV
and arithmetic before output projection remain unchanged.

## Verification

- Native source check/build passed. Native reference focused 3/3 tests,
  including synthetic shared-body KV and 32,000 terminal logits bit
  equality plus malformed output shape/token rejection without commit
  and exact retry. Tiny quant focused 12/12 tests including new matching
  activation refusal for bad length, NaN, Infinity, half-scale overflow.
- Independent actual BLOOD state witness built as a separate disposable
  program, no production command. On exact full official TinyStories
  model: **9,732,096 KV F32 checks and 96,000 terminal-logit checks
  bit-identical**, 3 prompts including one length 16. Receipt
  [prefill state receipt](../evidence/sprint-17-prefill-state.json). Copy `prefill_state_witness.blood` and
  `verify_prefill_state.sh` to tests/ for repeatable actual proof (the
  wrapper copies only source, not weights).
- Actual default native loopback HTTP, OpenAI subset, and SSE smoke suites
  passed on candidate, including cancellation, malformed requests and
  changed-artifact safety.
- Frozen 3-way resident timing witness: 15/15 measured comparisons + 3
  warmups exact across prior ALTRA, candidate, and pinned llama.cpp. Same
  one logical CPU affinity, raw IDs, fixed greedy output count, model
  digest, resident HTTP request→parsed-response boundary, no KV reuse,
  alternating/rotated order, stable identities and clean cleanup.
  Prior→candidate median latency (ms): BOS 30.338→26.732 (paired median
  13.29% reduction), once-upon 39.725→39.664 (5.69%), held-out-raw
  38.168→35.272 (13.13%). BOS has no nonterminal prefill, so its observed
  improvement is noise; ranges overlap on short tasks and no strong
  short-case advantage is claimed. All raw samples in [frozen receipt](../evidence/sprint-17-prefill-frozen.json).
- Separate exploratory manifest, not a change to frozen profiles:
  43 input IDs and 8 generated tokens, all 5 measured comparisons + warmup
  exact across all three engines. Prior ALTRA median **169.914ms → 91.586ms**
  candidate; paired median latency reduction **43.74%**, range 41.28–49.89%,
  candidate spread 89.159–101.710ms vs baseline 151.841–186.209ms, with
  llama.cpp median 41.067ms. Thus strong same-model prefill benefit on
  intended longer prompt, not a competitor win. Receipt [long receipt](../evidence/sprint-17-prefill-long.json).
  Both reports include raw pairs, SHA identities, settings and cleanup.

The matched short-task harness reports its local threshold result true,
but v8 performance gate remains false. No actual laptop, GPU, sustained,
energy, long-context model-general or universal performance claim.
Benchmark binaries: baseline sha256
`09f88a226404d759b1230ba3aefd7d454c954cee529a285c0de77643ae86628b`,
candidate `085bdf4d9157d6cb83baaee447c0da15ff44b7e19db8bfcffc810a7a370dac39`.
Candidate benchmark predates only the additional test-only activation
validation test; engine source identical.

Reproduce using previously integrated matched triple harness:

```sh
# Build baseline and candidate from exact commits, then:
python3 tests/qualify_q8_activation_optimization.py --baseline /old/altra \
  --candidate /new/altra --server /pinned/llama-server \
  --model /exact/stories15M-q8_0.gguf --output /new/frozen.json
python3 tests/qualify_q8_activation_optimization.py --manifest tests/altra-prefill-exploratory-manifest.json \
  --baseline /old/altra --candidate /new/altra --server /pinned/llama-server \
  --model /exact/stories15M-q8_0.gguf --output /new/long.json
bash tests/verify_prefill_state.sh /exact/stories15M-q8_0.gguf
```
