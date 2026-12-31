# Native advanced sampling

The bounded `sample-ids` CLI supports optional DRY repeated-sequence penalty,
entropy-based dynamic temperature, XTC (exclude top choices), and Mirostat
v2 adaptive sampling on its admitted TinyStories and dense LFM CPU routes.
The latter route requires separate real-model qualification; the math and
native Tiny witness do not establish other model families or server parity.
The ordinary `generate` defaults and frozen greedy paths remain unchanged.

```sh
altra sample-ids tiny /path/to/stories15M-q8_0.gguf 16 \
  --temperature 0.8 --seed 42 --top-k 40 \
  --dry-multiplier 0.7 --dry-base 1.75 --dry-allowed-length 2 --dry-last-n 64 \
  --dynatemp-range 0.3 --dynatemp-exponent 1 \
  --xtc-probability 0.5 --xtc-threshold 0.1 \
  --mirostat-tau 3 --mirostat-eta 0.1 --top-logprobs 8 -- 1
```

All advanced policies default off and compose explicitly in the default order:
logit bias and bans; repetition, presence, frequency and DRY penalties;
sigma and top-k; dynamic temperature and normalized min-p, top-p,
typical-p; XTC; Mirostat v2; categorical draw. In the absence of advanced
flags the old categorical draw and greedy tie-breaking are preserved.
The optional `--sampler-order` can safely permute the four probability filters; see [Sampler contract](SAMPLER-CONTRACT.md) for sequencing and context rules.
`--preflight` validates the precise file header without mapping payloads,
reports requested settings, and marks runtime validation false. A normal
run emits the advanced configuration and actual normalized post-filter
logprobs; `mirostat_mu_after` reports observed post-draw state (or null).

- **DRY**: For each potential next token, find the longest current-history
  suffix previously followed by that token within `dry-last-n` (at most
  128 tokens). For matching suffix length `L >= allowed-length`, subtract
  `min(1000, multiplier * base^(L-allowed-length))` from the adjusted logit.
  This is token-level DRY; no string/sequence breakers or unbounded search.
- **Dynamic temperature**: Calculate normalized Shannon entropy `h` at
  base temperature on the adjusted logits surviving sigma/top-k. For `n>1`,
  `T = base-range + 2*range*h^exponent` (`h=H/log(n)`, clamped to [0,1]).
  The allowed range is checked before touching the model; no iterative
  temperature adaptation or external implementation parity is claimed.
- **XTC**: Consume one uniform variate from the seeded SplitMix64 stream
  when enabled and at least two candidates remain. With probability
  `xtc-probability`, identify the sorted prefix whose normalized probability
  meets `xtc-threshold`. If at least two qualify, exclude all but the last
  qualifying candidate, retain the remaining tail and normalize. One or
  zero eligible candidates is a deliberate no-op, never empty support.
- **Mirostat v2**: State starts at `mu=2*tau` (bits). Limit candidates by
  their current surprise `-log2(p) <= mu`, retaining at least the most likely.
  Normalize, draw from the retained distribution, then update
  `mu = clamp(mu - eta*(-log2(p_selected)-tau), 0, 64)` using the sampled
  post-filter probability. Finite bounds prevent unbounded state; no v1 or
  external implementation parity claim. State is per invocation, not a
  durable session checkpoint.

All nonfinite, incompatible, out-of-bounds and orphan modifier inputs are
refused before file mapping. DRY works in greedy mode; XTC and Mirostat
require positive temperature. Dynamic temperature requires base±range
within [0.000001,1000]. Existing penalty, bias, ban, seed, EOS and exact byte
stop controls remain available. Native tokenizer output, model/header
identity checks, cancellation and stop buffering are unchanged.

Validation: three native mathematical regression tests and an independent
actual TinyStories numeric oracle (`tests/verify_advanced_sampler.py`)
compare respective post-filter distributions, per-token adaptive feedback,
seeded composition and invalid argument refusal. The test needs only a
local exact Tiny GGUF and the native executable, and never downloads data.
