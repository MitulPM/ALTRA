# Scoped conventional low-bit/ternary/float graph qualification

Native scalar GGML row decode supports the exact pinned b13368 layouts: TQ1_0 (34), TQ2_0 (35), MXFP4 (39), NVFP4 (40), Q1_0 (41), Q2_0 (42), F8_E4M3 (43) and PTQ1_0 (143). The ordinary validated generic Llama graph admits these codes **only for exact FFN-down matrix roles**, with exact row/block shape and finite decoded values; embedding/output, attention, norms, projector, Qwen and other architecture roles are not newly admitted. Existing Q8 activation-specialized paths still reject any mixed non-Q8 graph. This is not a claim about every model using these formats, GPU performance, or conversion encoders for those formats.

PTQ1_0 code 143 is a pinned high-numbered extension, not an arbitrary fork alias. Executable container admission requires a typed GGUF string metadata entry:
```text
altra.quant.extension.143 = ggml-org/llama.cpp:b13368:143:PTQ1_0
```
Exact numeric code and versioned identity are both mandatory, including row proof from a container. Unknown extension namespace, missing/orphan marker, wrong version or type and spelling-only declaration reject; structural inspection may still identify the pinned byte layout without authorizing use. No automatic remapping or unqualified future codec execution. Numeric row ABI remains a pinned layout API, not a GGUF model admission contract.

`altra quant-formats` exposes layout and scoped graph role/extension identity. `altra quant-tensor-proof /private/model.gguf <trusted SHA> <exact tensor names...>` reads all selected regular-file packed rows with bounded scratch, rehashes complete input before and after, and returns exact packed SHA and canonical finite decoded F32 little-endian SHA (both signed zeros normalized to positive numerical zero); no weights exported, no implicit conversion or graph inference. Maximum 128 exact names, 32,768 columns and 64 million decoded elements total. Invalid, unknown, duplicate or incompatible selections fail without partial stdout.

The independent test `tests/verify_lowbit_model.py --altra <native binary> --tiny <official TinyStories Q8_0> --reference-library <pinned official Linux b13368 libggml-base> --reference-sha <trusted library SHA>`:
- Uses existing Q8 publisher fixture and official reference encoders solely in test process to derive models with all six FFN-down tensors in each codec, one output at a time; unselected bytes unchanged.
- Checks actual GGML enum name/size and block element count, exact every native decoded row digest against official reference, all 32,000 native scalar logits and actual generation against independent NumPy graph; rejects false activation-specialized mode.
- Refuses namespace/version/type aliases, unrecognized code, attention and norm role misuse and malformed ternary payload. No new model downloads, original publisher digest unchanged.

This is independent derived-model qualification, not a publisher's original low-bit model, new native encoder, broad quality/performance benchmark, GPU support or fork-general compatibility. Official GGML library SHA used for the local test: `7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157`.
