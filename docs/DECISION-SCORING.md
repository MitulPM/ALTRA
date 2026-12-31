# Explicit conditional next-token decision scoring

`altra decision-score <absolute exact TinyStories GGUF> <trusted SHA-256>
<prefix IDs...> --choices <candidate IDs...>` uses the actual native scalar
reference graph. Supply 1–64 raw prefix IDs, and 2–32 distinct candidate IDs
in the exact model vocabulary. No template, model substitution, sampling,
network or generated tokens. It admits only the pinned Tiny artifact's exact
SHA; source is checked before/after. The result is a bounded JSON receipt
containing candidate logits, full-vocabulary log probabilities, probabilities
and ranks, plus a separate **conditional probability normalized only among
the supplied candidate IDs** and deterministic little-endian FP32 full-vocabulary
logit fingerprint. Selected candidate is the greatest logit, lowest ID for ties.

This is a next-token decision primitive, not a trained classification head,
semantic label classifier, multi-token class ranking or calibrated confidence.
The caller owns label/ID and prefix interpretation. The independent test
compares each candidate against the existing actual teacher-forced `score`
path and independently normalizes the candidate set. Exact numeric agreement
within the declared tolerance is not real-world decision accuracy.
