# Verified local Hugging Face import inventory

ALTRA can inspect a local, explicitly pinned **indexed safetensors bundle**.
It does not call Hugging Face, download artifacts, import Python/remote code,
execute Jinja/tokenizer components, map model weights, or generate a GGUF.
The inventory provides a safe foundation for a later separately qualified
conversion or graph implementation. It is not full model acceptance.

Prepare a dedicated directory containing only:

- `config.json`, `tokenizer.json`, optional `tokenizer_config.json`;
- `model.safetensors.index.json` with `metadata.total_size` and `weight_map`;
- either the indexed `model.safetensors` or every conventional ordered
  `model-00001-of-000NN.safetensors` shard (up to 256).

Outside that directory, create an owner-reviewed JSON manifest, for example:

```json
{"schema":1,"artifacts":[{"file":"config.json","bytes":123,"sha256":"<actual lowercase SHA-256>"}, {"file":"tokenizer.json","bytes":456,"sha256":"<actual lowercase SHA-256>"}]}
```

The actual manifest includes **every** file in the bundle, with exact SHA-256
and file bytes; the abbreviated example is not itself admissible. Pin its
actual SHA independently. Run:

```sh
altra inspect-hf-import /absolute/bundle /absolute/owner-manifest.json EXPECTED_MANIFEST_SHA MAX_TOTAL_BYTES
```

All files are opened read-only without symbolic-link traversal. The complete
manifest/name/count, total-byte cap, independent file sizes, and actual
publisher-independent SHA-256 matches are required; unlisted files, path
traversal, hardlinked duplicates, missing shards, and mismatched artifacts
refuse. The safetensors parser checks exact contiguous payload coverage and
all tensor wire extents, then hashes that same retained descriptor. Every
index name must occur exactly once in the assigned shard, and every supplied
tensor must be indexed; `metadata.total_size` equals total tensor payload.
The final read-only receipt lists per-file hashes and each exact tensor range.
Artifact SHA binding does **not** itself prove publisher authenticity.

Supported configuration inspection is deliberately narrow: standard decoder
`LlamaForCausalLM`, `Qwen2ForCausalLM`, `Qwen3ForCausalLM` with explicit
architecture type, dimensions/heads/context/vocabulary and special token IDs.
Every supplied tensor must match a known HF role and its config-derived shape.
BPE/Unigram tokenizer JSON inventories check duplicate keys, bounded typed
vocab, unique ID/text pairs, merge shape, added-token identities, and special
IDs within the declared vocabulary. Padded model vocabularies are allowed.
This is **not** a completeness check of all expected model roles or exact
semantic tokenizer parity; a partial checkpoint inventory is explicitly
identified as such. Unfamiliar architecture, tokenizer/config classes,
remote-code flags, quantization markers, and unsupported tensor roles refuse.
Only unquantized F32/F16/BF16 tensor wire payloads are admitted to this
inspection path. GPTQ, AWQ, bitsandbytes, FP8, integer-packed tensors, pickle,
foreign runtimes and arbitrary code are explicitly unsupported here. There
is no counterfeit conversion, synthetic missing metadata, or model execution.

Limits: 128 KiB manifest; 1 MiB config and tokenizer-config; 32 MiB tokenizer
and index JSON; maximum 65,536 reported tensor records; explicit total-byte
budget. JSON nesting, duplicate fields and cumulative node work are bounded;
weights are hashed in 1 MiB chunks. No output artifacts are created.

Primary format references: [safetensors storage format](https://github.com/huggingface/safetensors#format),
[Transformers sharded checkpoints](https://huggingface.co/docs/transformers/main/en/big_models),
[Qwen2.5-0.5B-Instruct official files at pinned revision](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775).

The independent test uses synthetic two-shard F32/BF16 structures and can
add an actual publisher-metadata witness using the pinned original Qwen2.5
GGUF (SHA `ca59ca7f...`) plus publisher `config.json`, `tokenizer.json`,
`tokenizer_config.json` from the pinned HF revision. It extracts two exact
F32 norm tensors into a **derived partial checkpoint**, not a complete
publisher-issued safetensors model. No new official model weights are needed.
