# Exact support matrix query (registry version 2)

`altra support-matrix` is a machine-readable registry of scoped historical
evidence, not device detection, a manifest of everything the compiler can
build, a promise about future model variants, or permission to execute.
Existing schema-1 records remain compatible; `registry_version: 2` adds atomic
operation/API/target/backend selectors and source-derived `domains`.

The domains embed the actual native architecture candidate registry, official
artifact catalog (repository, revision, digest, size, license and declared
context), scalar row-codec layout registry, format admission policy and
inference feature flag registry. They are the same objects emitted by their
individual commands. A row codec is not whole-model inference, an architecture
candidate is not runtime admission, and advertised Q8_0 filenames are not a
promise that every constituent tensor uses Q8_0.

Search the explicit records without expanding a misleading Cartesian product:

```sh
altra support-matrix --probe stories15m-q8 \
  2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 \
  llama Q8_0 linux-x64 cpu raw-generation cli scalar-reference 128
```

All ten dimensions are exact: model ID, full artifact SHA-256, model
architecture, marketed artifact quant, target, backend, atomic operation,
API/protocol, arithmetic/config mode, and **configured** context. Use `-` for
artifact-independent model/SHA/quant and `not-applicable` architecture.
Use the exact spelling in an evidence record's selector arrays. A different
context is not silently inferred to be qualified, even when below a declared
model maximum. Unknown combinations return `unqualified`; known absent GPU
backends return `unsupported`; neither authorizes execution. Valid queries
return exit zero to permit JSON automation even when the evidence status is
negative. Malformed query syntax exits 2. The separate runtime model/fit/shape/
resource/identity gates remain mandatory.

The operator/backend declaration lists existing source-level OpenCL F32,
Q8_0 and Q4_K matvec paths, precision, staging/residency classes and explicit
physical qualification status. No physical GPU, device limit, driver version,
detected model, external backend plugin ABI, GPU full-graph support, or
arbitrary unknown operator is inferred from these declarations. The static
matrix always has null device observations. `altra doctor --json` separately
reports actual local loader/driver/device descriptors and limits where
available; it does not execute or qualify a GPU. `gpu-qualify` remains a
separate physical fixture operation.

Reproduce the model-free contract and retained hosted OS receipt checks:

```sh
python3 tests/verify_support_probe.py /absolute/path/altra
python3 tests/verify_support_probe.py /absolute/path/altra \
  --tiny /absolute/path/stories15M-q8_0.gguf \
  --qwen /absolute/path/qwen2.5-0.5b-instruct-q8_0.gguf
```

The optional model checks use real offline pinned artifact bytes, native
inspection and actual raw generation; no downloads, simulated device or
unseen platform claims. Windows/macOS checks distinguish retained historical
actual installed evidence from runtime of the current executable. The
human-readable [matrix](SUPPORT-MATRIX.md) remains generated from records.
