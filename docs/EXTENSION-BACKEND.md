# Explicit fixed-process BLAS backend extension (v1)

Linux x86-64, exact official TinyStories and the separately qualified existing preinstalled system CBLAS binary only. No default change, no arbitrary executable discovery, no environment override, no third-party plugin loading, no additional bundled dependency. This is process fault isolation, **not** an untrusted-code sandbox or privilege boundary. The fixed same-executable worker runs the existing native transformer/KV runtime and retained/pinned CBLAS output-head extension; its parent never loads this backend library. No duplicated graph implementation.

Owner-provided read-only declaration, exact owner-supplied SHA-256 and exact running executable digest:

```text
ALTRA_BACKEND_ADAPTER_V1:tiny-cblas-output
id=netlib
build_sha256=<exact ALTRA executable SHA-256>
model_sha256=2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6
library_sha256=2b3fdbf8e9daa85ce62e449b9738cad4c8b50ba220342f51501c9ade19670895
input=raw-u64-ids-v1
output=full-vocabulary-audit-v1
```

```sh
altra extension-backend-run backend.manifest <manifest-sha> stories15M-q8_0.gguf 1073741824 8 30000 1
```

The explicit CLI accepts only raw decimal IDs, 1–8 generated tokens, max total context 128 and bounded 1–120000ms deadline with explicit memory cap. Input IDs are supplied as ordinary CLI arguments, hence may be visible to local process observers; do not supply sensitive raw IDs. The worker executes with minimal fixed environment, an exact library/model pin, and the existing native memory/cancellation gate. The complete typed audit is returned only following successful child exit and strict root/row shape, token/EOS, digest, numeric/quality, memory and manifest/build checks. The JSON includes raw normalized activation hex for independent numerical audit and should be treated as user-owned sensitive diagnostic output. Child failures, timeout, malformed ABI and pin changes cause refusal (exit 2), no output on stdout, no fallback. No persistent request files are created by the extension. Caller-chosen stdout retention is outside this guarantee.

`tests/verify_extension_backend_worker.py` compares actual full traces to the direct qualified BLAS route, exercises exact explicit manifest identities and refusal, externally kills the actual child, triggers bounded timeout on an actual populated native request, checks the parent refuses and the child is reaped, then replays exactly. This is a built-in bounded backend worker extension only, not generalized custom architecture/model/backend plugins, dynamic ABI loading, concurrent orchestration, or remote sandboxing.
