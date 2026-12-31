# Explicit indexed safetensors → GGUF metadata-template conversion

This narrow, native conversion requires a trusted existing **GGUF v3 LE Llama
metadata template**, a completely indexed local safetensors tensor set, and
explicit exact config and tokenizer metadata. It does not infer tokenizer
behavior from a vocabulary, fabricate missing model metadata, or claim generic
HF conversion. Ordinary `inspect-hf-import` remains separate and will not accept
the custom snapshot below as a semantic HF tokenizer.

```sh
altra convert-indexed-template /absolute/bundle /absolute/owner-manifest.json \
  MANIFEST_SHA /absolute/template.gguf TEMPLATE_SHA /private/new.gguf \
  MAX_INPUT_BYTES MAX_OUTPUT_BYTES
```

Use the local owner manifest and conventional index format in [HF import](HF-IMPORT.md).
The config explicitly names `LlamaForCausalLM`, dimensions, context, token IDs,
`rms_norm_eps`, `rope_theta`, `hidden_act: silu` and `tie_word_embeddings`.
Every field is checked against the actual effective template metadata, including
existing documented Llama defaults for omitted optional rope base/KV heads;
unknown graph config fields, attention/MLP bias, scaling, unsupported architectures
and extra tokenizer config are refused. The complete standard Llama role map
is deterministic (GGUF token embedding/output/final norm and exactly nine
layer roles); every source tensor must match its role, shape, index assignment
and template dimensions. No missing or extra weights are inferred.

For this template-constrained workflow only, `tokenizer.json` is a data snapshot:
`schema: 1`, `kind: "altra-gguf-template-v1"`, `template_sha256`,
`model: "llama"`, arrays `tokens` (exact strings), `score_bits` (raw F32 u32),
`token_types` (exact signed values), and `special_ids` with exact template
`bos_token_id`, `eos_token_id`, `unknown_token_id`, `seperator_token_id`,
`padding_token_id` (including any sentinel). All 1:1 arrays are checked
against the pinned template, which supplies the actual tokenizer behavior.
This is not an executable HF Tokenizers Unigram/BPE model, and no original
HF merges or normalization settings are invented.

F32, F16 and BF16 **matrix** bytes are copied exactly to their GGUF wire types
0, 1, 30; the generic Llama runtime requires F32 vector norm roles, so other
norm encodings are refused. No transpose in memory, dequantization, requantization
or rounding occurs in this path: HF row-major shapes reverse descriptor order
for GGUF, while packed payload bytes are preserved. The complete template
metadata is retained bytewise, except stale `general.file_type` and
`general.quantization_version` hints; three explicit local import lineage SHA
records bind the source manifest, template and deterministic role/dtype map.
Output publication requires no-replace, private mode-0600 sibling staging,
full readback, direct source/output tensor-byte comparisons, whole-file SHA
and rehash of every original input before publication. Linux disk-space
observation requires the full copy plus 64 MiB reserve; no source is rewritten.
The template itself is capped at 128 MiB, and header/input/output budgets are
explicit. Ordinary runtime graph and digest admission still apply.

Actual qualification uses the pinned official TinyStories Q8 GGUF only. The
independent test dequantizes its Q8_0 blocks to F32, preserving F32 vectors,
and creates three complete disposable safetensors shards with the exact
metadata snapshot. An independent byte-level F32 GGUF reference is built
from the same decoded values; native conversion must match it exactly and
actual generic native generation must match. A second disposable complete
fixture uses two independently changed F16/BF16 matrix encodings and checks
that their bytes are copied unchanged. Neither fixture is misrepresented as
an official HF checkpoint or proof of HF tokenizer conversion/quantized HF
execution. No new model weights are downloaded.
