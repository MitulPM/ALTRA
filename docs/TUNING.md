# Bounded CPU tuning

ALTRA never auto-applies a faster-looking setting. Tune this explicitly bound
TinyStories CPU profile using actual native model work and a conservative exact
quality gate, not an embedding-only calibration proxy.

1. Create/import an explicit scalar one-worker profile with context ≤128 and
   output length 1–8, then bind it to the exact Tiny model SHA, observed hardware
   and usage with `profiles-bind`. The profile must fit both public three-token
   prompts and the declared output limit. Read its current revision SHA.
2. `tune-plan REGISTRY NAME REVISION MODEL MODEL_SHA fast 3` validates that
   revision and exact model/hardware/binary identity with no inference or write.
3. `tune-run REGISTRY NAME REVISION MODEL MODEL_SHA fast 3 /private/result.altra-tune.json`
   executes actual paired scalar versus selected CPU mode `fast` or `q8a`
   (Q8 activation candidate on x86-64 only). Choose 3 or 5 paired trials;
   the order alternates to reduce warmup bias. Each mode runs two fixed,
   public three-token prompts, using the profile's output cap. Compute timing
   covers the actual prefill, decode and argmax steps; model loading and state
   hashing are excluded. The 120-second wall-clock budget is checked at safe
   synchronous token boundaries, not a claim of preemptive kernel deadlines.
   The certificate is a new, private, no-replace file outside the profile
   registry, containing only measurements, redacted identity hashes and the
   public-suite digest, not raw prompts, outputs, KV or machine settings.
4. Compute the certificate SHA with `sha256sum /private/result.altra-tune.json` (use the first field). `tune-compare CERT SHA MODEL` verifies canonical certificate bytes, exact
   supplied SHA, current model, binary and observed hardware, and reports its
   decision. A benefit requires bitwise equal state **and logits at every
   prefill/decode step**, identical generated ID sequences, repeatability of
   both modes, candidate median compute time >5% faster, and a majority of
   paired trials individually >5% faster. Any mismatch blocks eligibility
   regardless of speed. Scope is this public suite only; it does not certify
   general model quality, other models, laptop hardware, power, OS or GPU.
5. `tune-apply REGISTRY NAME CURRENT_REVISION CERT CERT_SHA MODEL` is the sole
   tune mutation. Exact certificate bytes, identity, current revision, base
   profile settings and proposed mode must match. An eligible certificate is
   not an authenticity signature: **fresh full bounded paired requalification**
   must itself reproduce quality, benefit and prior fingerprints before the
   atomic named-profile CAS changes only `mode`. Existing scope, context,
   workers and output limit stay unchanged. Stale/concurrent updates refuse.
   If fresh measurement is noisy or fails quality, no revision is added.
6. `tune-rollback REGISTRY NAME CURRENT_REVISION CERT CERT_SHA` restores only
   the exact immediate active scalar parent matching that certificate, using
   the same durable registry CAS. The current revision must have that exact
   parent and configuration differing only by the certified candidate mode.
   Rollback remains possible if model bytes or hardware later disappear;
   restoring the old scoped profile does not automatically activate it or
   modify any host setting. Ordinary registry rollback remains available.

It is entirely valid for all actual candidates to fail. In particular, SIMD
or Q8 may produce identical token IDs while changing state/logit bits: that
is a quality mismatch, even if measured compute is faster. The runtime never
invents a winner. The actual regression reports whether an eligible apply
and rollback genuinely occurred. The internal registry CAS unit fixture
checks transaction mechanics only, not a fabricated measured improvement.
