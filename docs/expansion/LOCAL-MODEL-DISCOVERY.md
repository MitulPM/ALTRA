# Local model discovery and official catalog fit (C04-R1)

All operations are explicit, local and read-only. No remote code execution,
network requests, model acquisition, conversion, deletion or cloud fallback.
Model files must be ordinary regular GGUF files and paths must be absolute
with non-symlink ancestors. Unsupported files can still be inspected only
where their container parser admits them; model execution is separate.

```sh
altra catalog-official
altra catalog-official-fit 128
altra catalog-discover /absolute/model.gguf 128 EXPECTED_SHA
altra catalog-discover /absolute/folder 128
altra catalog-cache /absolute/huggingface/hub ggml-org/tiny-llamas 99dd1a73db5a37100bd4ae633f4cfce6560e1567 stories15M-q8_0.gguf 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 128
```

The six exact catalog artifacts have official repository/revision/file,
full content SHA-256, size, source-license declaration, declared model
context, modality and quantization. The declared context is not the
qualified runtime context. TinyStories' actual HF revision and LFS digest
were independently checked against the publisher metadata; its conversion
card leaves license unlabelled, while the original karpathy/tinyllamas
project is MIT. The MoE card declares `other`, not automatic redistribution
permission. Existing pinned model source/witnesses provide the other
catalog fields. Catalog fit reports physical weights size, conservative CPU
allocation estimate where an existing fit capability exists, observed
available RAM upper bound and whether estimate fits, and explicitly unknown
GPU fit. For MoE and unavailable allocation evidence, only the weights
lower bound is reported; a fully supported fit is not inferred.

File discovery inspects GGUF headers and performs a full native streamed
digest of actual file content. An expected hash can be supplied for strict
verification. Without an externally trusted hash, the computed identity
is an observation, not independent provenance. Known model matches require
exact byte size and hash. Unknown model header architecture/context/file-type
and untrusted license claims are labelled as such. Local fit uses native
header/graph preflight and existing inference fit estimates; actual runtime
support, numerical validation and hardware acceleration remain separate.
Folder discovery recursively scans up to three directory levels and 128
entries; excess traversal refuses the entire scan rather than silently
truncating it. Malformed and symbolic-link GGUF candidates are separately
reported. No source contents are modified or copied by discovery itself.

Explicit cache lookup is for the conventional Hugging Face hub cache
`models--ORG--REPO/snapshots/COMMIT/FILE` layout. Require full 40-character
lowercase commit identity and a trusted 64-character lowercase full file
SHA-256; no mutable branch or implicit environment/home lookup. Repository
and relative filename components are bounded and reject traversal. Regular
snapshot files are supported. A snapshot symlink is accepted only if its
exact lexical target is the expected relative `blobs/SHA256` path within
the same repository cache, including nested filenames; actual blob must
have plain directory ancestors and be regular, and its complete native
digest is checked. Absolute, unrelated or untrusted symlink targets are
refused without following them. Official repo/revision/file/SHA matches
are identified separately from user-supplied coordinates and local content
identity; unknown coordinates are not advertised as official. No network,
automatic downloads, executable model code or cache mutation.

Actual native test with exact TinyStories and Qwen2.5 references:
```sh
python3 tests/verify_catalog_discovery.py /absolute/altra /absolute/stories15M-q8_0.gguf /absolute/qwen2.5-0.5b-instruct-q8_0.gguf
```
