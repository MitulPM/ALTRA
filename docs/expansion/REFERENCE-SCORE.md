# Bounded exact TinyStories reference scoring

The explicit developer workflow is:

`altra reference-score /absolute/stories15M-q8_0.gguf 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 8 full 1 9038 2501 263`

It accepts 2–9 explicit teacher-forced token IDs, top-k 1–32, and
summary or full mode. The exact pinned artifact is verified before and
after running the native reference graph; ordinary cooperative mapping
semantics apply. Every supplied next ID is scored against the actual
preceding context, never against a previously sampled token. The scalar
FP32 graph uses stable FP64 logsumexp; ties prefer the lower vocabulary ID.

The single JSON receipt includes exact target rank, raw logit, probability,
log probability, greedy ID, ordered top-k logits/probabilities/log
probabilities, mean negative log likelihood and perplexity. The vocabulary
count and SHA-256 of its exact GGUF tokenizer metadata value bind the
vocabulary ordering to the model artifact. Every position has a SHA-256
fingerprint over its exact 32,000 little-endian FP32 logit bit patterns.
Full mode exports those bits as hex; summary mode omits the full logits
but retains exactly the same fingerprint and statistics. The caller may
redirect the JSON to a private output file; the engine does not write
artifact files or make remote calls.

Both modes expose complete 288-wide FP32 diagnostic values at embedding,
post-FFN residual of each of the six actual layers, and final normalization.
They are collected during the same scalar graph that generates the logits;
ordinary inference does not collect activations. Each vector is exported
as little-endian FP32 hex plus independent SHA-256. These are intentionally
bounded developer diagnostics, not a broad model/trace support claim.

`python3 tests/verify_reference_score.py /absolute/altra /exact/stories15M-q8_0.gguf`
uses an independent NumPy GGUF Q8/F32 decoder and forward pass, exact
ordered vocabulary metadata, actual full native logits and every recorded
stage, deterministic repeated bit hashes, summary/full parity and
negative argument/digest tests. Tolerances are specified before comparing:
0.005 maximum absolute logit error, 0.003 maximum absolute activation
error, 0.005 target log-probability error. Exact ranks/top-k agreement and
observed errors are reported separately. Numeric parity on a bounded
reference fixture is not a model-quality, general sampling, hardware
performance or broad per-family acceptance claim.
