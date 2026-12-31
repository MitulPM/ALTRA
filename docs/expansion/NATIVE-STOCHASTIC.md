# Explicit stochastic Tiny reference profile

`altra llama-stochastic <exact-Tiny> <sha> <context 1..128> <steps 1..8> <seed 1..2147483646> <greedy|normal|speculative> <summary|trace> <IDs...>`

No change to the ordinary greedy or general sampler commands. The exact pinned
TinyStories model uses the scalar target graph. `greedy` chooses its lowest-ID
argmax and consumes no randomness. `normal` samples its declared temperature-1
stable FP64 softmax integer-CDF law (total 1e9). `speculative` has a distinct
actual Q8-activation draft graph, with the same transformation on draft
logits. A bounded one-token proposal is sampled from q, accepted with
min(1,p[x]/q[x]), or replaced by a sample from normalized max(p-q,0).
All three draws use the native explicitly defined unbiased-ticket PRNG.
Same mode/seed/model/binary/input repeats; normal and speculative modes
consume different RNG tickets, so their same-seed token equality is not claimed.
This is an integer-CDF law, not bit parity with arbitrary floating samplers.

The draft's tentative KV state is cloned and genuinely advanced; acceptance
promotes it, rejection discards it and advances the original with the
replacement. The scalar target advances only the committed token. The profile
performs a fresh real replay and checks complete K/V and next-logit equality
before returning, including EOS. A hash and retained-map check protect the
exact artifact; no prompts or KV persist. Context, vocabulary, seed, mode,
output, and resource bounds are checked. Three live planes and hash/replay
headroom are explicitly reserved. Trace is opt-in and includes raw logits,
chosen IDs, exact integer masses, RNG states and actual KV digests; treat it
as sensitive. Summary omits that transcript. The independent Python witness
computes exact finite-law identities, independently checks every floating CDF boundary (within two integer bins), then replays exact RNG decisions from
actual full target/draft logits and integer CDF masses, tests both acceptance branches, repeats seeds,
checks actual model graph argmax and EOS/refusal.

No speedup, batching, adaptive depth, other model support, general semantic
quality, distributed execution, or cross-implementation seeded equivalence
is claimed. This bounded correctness/reference feature is not a performance
benchmark.
