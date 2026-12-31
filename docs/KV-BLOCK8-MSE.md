# Experimental Q8 block-8 mean-squared-error KV

Opt-in `kv-q8-block8-mse` on the existing pinned Tiny
`llama-kv-block-run`, `llama-kv-block-compare`, and range diagnostics.
Independent K/V plane selection remains explicit. Eight offset signed codes plus
one binary32 scale cost 12 bytes per block (1.5 bytes/value vs 4 bytes native F32).
The scale starts at maximum magnitude/127 and considers one deterministic
least-squares refit using initial rounded codes, selecting it only when actual
binary32 reconstruction squared error decreases. No F32 shadow, fallback, or
changes to legacy Q8/Q4 block32 codecs, ordinary precision parser, or native default.
Exact raw prefix copies and dtype changes remain independently validated. Logical
page geometry and actual allocated vectors are distinct from conservative full
F32 workspace admission; no end-to-end RSS reduction is inferred from KV bytes.

Run `tests/verify_kv_block8_mse.py BINARY PINNED_TINY`. Independent Python
reconstructs every test bit, scale, and code, checks legacy codecs, and measures
the refit loss. Real graph calibration on a predeclared raw-ID prompt selects
one of K-only/V-only/both using all prefill/decode argmax and free-generation
exactness (unchanged prior quality gate), additionally max absolute complete-logit
error <=0.1; minimum exact page bytes then lower error break ties. No held-out
optimization. Two distinct frozen held-out workloads evaluate the selected
configuration with unchanged exactness and logit threshold; each has fresh
forward/reverse native F32 and candidate process comparisons, exact bytes,
OS wait4 RSS, and elapsed time including model startup. Require >=25% actual
reserved KV reduction and no more than 5% slowdown in either pair or either
median. If no calibration candidate qualifies, run the predeclared K-only
negative control, and never claim qualification. Failure is useful evidence;
default/native F32 remains selectable regardless. Narrow CPU-only Tiny profile,
not a semantic benchmark or broader Qwen/recurrence/masked-attention claim.

## Actual S75 final binary

Independent 128-value codec exact bits, 12 refit blocks, squared loss .009028 to .008373; old Q8/Q4 exact, four refusals. V-only was the sole calibration candidate meeting <=.1 logit error, and both held-out quality cases passed all exact decisions/free IDs with max logit errors .076202/.058473 and 31.25% KV reduction. Short median process ratio .926; longer median 1.0046, but one pair +9.18% exceeded the frozen 5% threshold. **Overall performance gate failed, no default promotion.** Full 128-position selected V-only cache range separately passed all 12 raw state/logit hashes and per-position payload, five identity/geometry/cap refusals, reserved1,216,512 versus F32 1,769,472 bytes; whole-process RSS not attributed to KV. [Codec/corpus and timing receipt](evidence/kv-block8-mse-s75-local.json), [full-range receipt](evidence/kv-block8-range-s75-native.json), [independent verification](evidence/kv-block8-range-s75-verified.json).
