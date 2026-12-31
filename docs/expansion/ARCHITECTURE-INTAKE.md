# Exact architecture intake gate

A new graph is not accepted from a filename, model-family label, source
registration or synthetic fixture. The initial review records in
[architecture-intake.json](../architecture-intake.json) cover the exact
official Q8_0 Qwen2.5, Qwen3, LFM2 dense and LFM2 MoE artifacts already
observed. They are scoped to raw CPU output only; smaller/wider models,
other quantizations, new GPU paths and different tokenizer/template
behaviour need separate evidence.

## Repeatable review

1. Review the upstream graph and tensor/metadata definitions at an immutable
   commit, not a mutable branch or a model name. For this intake the official
   llama.cpp b13368 source revision is
   `7b923e60af99239b876f33c192b736623ab573cf`. Record source file paths and
   exact Git blob hashes from the reviewed source inventory. Inspect attention,
   dimensions, normalization, weight tying, biases, rotary variants, expert
   or recurrent state semantics and precision separately; reuse existing
   native primitives where valid.
2. Choose the official publisher at an immutable model repository revision;
   record exact filename, SHA-256, byte length and license. Never redistribute
   weights merely because an intake record exists. Model acquisition remains
   explicit, not part of this verifier.
3. Validate native GGUF metadata, tensor shapes/roles and conservative
   resource admission. The model-info candidate is **not** runtime proof.
   Narrow graph execution is guarded by the actual artifact/graph checks.
   Unknown architectures and variants without a qualified path are refused;
   do not auto-enable a family from the upstream file list.
4. Freeze representative raw prompts, exact expected token outputs,
   arithmetic, context and reference version before changing implementation.
   Retain both actual candidate and comparator receipts and negative results.
   Compare like-for-like output; timing is not inferred from fresh/resident
   results. Add multiple cases, not only a cherry-picked greeting.
5. Exercise the actual native CLI and exact unsupported/changed-artifact
   refusal, then rerun existing model/tokenizer contracts. Only record the
   verified combination in the native support registry and generated docs.
   Any new upstream revision, model/graph, modality or backend needs a new
   review and exact evidence; update the intake verifier's reviewed pins
   deliberately rather than bypassing them.

## Reproduce

From the repository root, run the compiled native engine against the stored
review manifest and receipts:

```sh
python3 tests/verify_architecture_intake.py --altra /path/to/altra
```

Optional actual local model replay (the exact official artifact must already
be present):

```sh
python3 tests/verify_architecture_intake.py --altra /path/to/altra \
  --model qwen25-05b-q8=/path/to/official-qwen2.gguf \
  --model lfm25-dense-q8=/path/to/official-lfm2.gguf
```

Use `--model qwen3-06b-q8=...` and
`--model lfm2-moe-q8=...` when those exact official artifacts are present.
The verifier hashes the entire model, checks native header classification,
replays every frozen case, then checks a disposable, well-formed unknown
architecture and same-header/same-size invalid-weight sparse artifact.
Both must fail with no generated tokens. The originals are never modified.
MoE uses its digest-bound explicit command because the generic CLI does not
admit it. Replays can consume substantial memory and time; no silent model
download, weight rewrite or network use occurs.

Optional `--source-dir /path/to/pinned-source-blobs` verifies actual local
upstream files named `qwen2.cpp`, `qwen3.cpp`, `lfm2.cpp`, `lfm2moe.cpp`
against their exact Git object identities. The checker never executes or
copies upstream source into the engine. The immutable provenance URLs are
`https://github.com/ggml-org/llama.cpp/blob/<commit>/<path>` and
`https://huggingface.co/<repo>/resolve/<revision>/<file>`, with the exact
fields from each record.

The JSON distinguishes historical exact-pair evidence, fresh actual source
checks, newly replayed models and models not replayed in this invocation.
No generic Qwen, LFM or Llama family coverage, actual GPU execution, broader
quality metrics, or performance winner is implied. Existing dedicated hosted
qualifications independently cover pinned Qwen2/3 and MoE real weights.
