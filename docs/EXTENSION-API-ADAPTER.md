# Declarative local API adapter module

An explicitly selected private regular manifest and exact SHA bind four
custom JSON field aliases to the existing TinyStories raw OpenAI completion
contract. The separate request file is also digest-pinned. For example:

```text
ALTRA_API_ADAPTER_V1:tiny-raw-completion
id=inventory
model=engine
prompt=tokens
max_tokens=budget
stream=live
```

The adapter accepts exactly these four declared fields, strict JSON and
the existing native Tiny raw model/ID/output/stream policy. It emits a
canonical normalized request receipt, not a generated response. A fixed
Linux ALTRA worker with empty PATH executes the same pure parser; the
parent checks exact deterministic response, deadline, exit and current
artifact identity again before publication. No URL, command, arbitrary
code, model mapping or network dispatch is permitted. No ordinary SDK,
metadata plugin or ABI surface changes.

`extension-api-run <manifest> <SHA> <request> <SHA> <timeout-ms>`

The independent qualification forwards the normalized request to the
actual authenticated native Tiny HTTP completion endpoint and verifies
sync/live SSE output against the ordinary native CLI, with alias variants,
invalid/duplicate fields, wrong identities, permission/symlink controls
and recovery after existing controlled worker failures:

```sh
python3 tests/verify_extension_api_adapter.py "$ALTRA_BIN" "$TINY_GGUF"
```

This is a bounded API-field adapter format, not a claim of arbitrary
executable extensions, generalized model/backend plugins, an automatic
discovery system or named-agent compatibility.
