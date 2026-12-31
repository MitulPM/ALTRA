# Sampling order, exact model identity and output limits

`sample-ids` retains the existing greedy and default stochastic path. The
optional `--sampler-order top-k,min-p,top-p,typical` accepts any exact permutation
of those four probability filters, with positive temperature. Bias, bans,
penalties and DRY precede sigma; XTC and bounded Mirostat v2 remain last.
When top-k is first, the prior pre-temperature truncation is preserved;
otherwise temperature is applied before the chosen filter order. Dynamic
temperature requires top-k first because its entropy is explicitly calculated
on that support. The configured order includes all potential stages;
`effective_sampler_order` reports only enabled stages, including greedy
argmax or seeded draw, and is present in both preflight and actual profiles.
The default path is byte/numerically unchanged. Explicit permutations use
stable probability/ID ordering before each filter and normalize after each
active truncation, even when typical has reordered candidates by surprise.

`--context N` is the logical prompt+generated-at-step budget (prompt count +
max output - 1 <= context). Tiny accepts 1..128 with its physical 128-slot
reference state. The admitted dense LFM CPU path allows 1..8192 and reserves
actual state payload plus existing workspace through model memory admission;
its requested and allocated context are both reported. The old default is
128. No silent truncation or context reset. Large context is an admission
cap, not a claim of maximally-qualified long-context quality/performance.
Output IDs are streamed as JSON-lines with exact finish reasons `length`,
`eos`, `stop_sequence`, `deadline` or `cancelled`; deadlines begin before
header admission and stop on synchronous safe boundaries. A cancellation
or deadline returns a nonzero exit and does not claim completed output.
Byte stops retain the longest potential suffix across token boundaries;
matching bytes and later bytes in that token stay hidden. Token IDs remain
observable even when some or all decoded bytes are withheld.

`--sha256` optionally pins a 64-character lowercase SHA-256; actual mapping
is verified before config/token output, and only a verified digest is reported
at runtime. Preflight explicitly never claims full digest verification.
`--no-logprobs` makes scalar probability/logprob fields null and alternative
arrays empty; it cannot coexist with positive `--top-logprobs`. Output IDs,
seed and stop behavior are unchanged. Numeric logprobs always describe the
post-filter normalized distribution, not an opaque or full-vocabulary score.

`tests/verify_sampler_contract.py` checks actual Tiny probabilities against
independent formulas, seeded repeatability, explicit order changing the
chosen token, greedy ID parity, optional output, early configuration refusal,
exact model hash and cross-token stop boundaries selected from actual emitted
bytes. The optional official dense LFM witness checks actual context allocation,
stop/EOS/max/deadline and reproducible stochastic generation; no quality
parity, GPU or cross-model-family claim follows from these scoped tests.
