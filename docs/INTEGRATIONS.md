# Local integrations: verified clients and explicit limitations

ALTRA is a local BLOOD-native engine. Existing clients cannot infer general
OpenAI compatibility from the presence of `/v1/models` or
`/v1/completions`. The compatibility contract below is scoped to the
actual verified native executable and official model artifacts.

## Verified route: native process and Python SDK 0.0.2

Prerequisites: BLOOD 0.0.28, a locally built ALTRA 0.0.1 binary,
Python 3.10+ with already-installed setuptools 77+ and wheel, and the
independently obtained pinned TinyStories Q8_0 file (SHA-256
`2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`).
No provider credentials, network requests, ML stack or downloaded
weights are needed for the following offline workflow. Model acquisition
is explicitly separate.

From the repository, set absolute paths for a native binary and verified
model obtained separately. Build the SDK and install into an isolated
environment (the checksum-pinned build prerequisites in `sdk/python/build-requirements.lock` must already be available to
the build process):

```sh
export ALTRA_BIN=/absolute/path/to/altra
export ALTRA_MODEL=/absolute/path/to/stories15M-q8_0.gguf
"$ALTRA_BIN" verify-model "$ALTRA_MODEL" 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6
python3 -m pip wheel --no-index --no-deps --no-build-isolation sdk/python -w ./dist
python3 -m venv ./dist/test-venv
./dist/test-venv/bin/python -m pip install --no-index --no-deps ./dist/altra_client-0.0.2-py3-none-any.whl
./dist/test-venv/bin/python tests/verify_python_sdk.py "$ALTRA_BIN" "$ALTRA_MODEL"
python3 tests/verify_cli_contract.py "$ALTRA_BIN" "$ALTRA_MODEL"
```

The wheel test exercises exact native token APIs and inference, incorrect
model digest refusal, loopback startup, health/model enumeration, raw
and text completion, actual SSE, invalid bearer refusal and clean shutdown.
For interactive client snippets see [SDK README](../sdk/python/README.md).
No automatic fallback or retries occur. The client version is explicitly
0.0.2 (0.0.1 remains compatible with native v1), not an upstream OpenAI SDK.

## Qualification boundaries

| Client or integration | Status |
| --- | --- |
| Native CLI, ALTRA 0.0.1 / CLI contract 1.0 | Verified headless model inspection, generation and token APIs within pinned-model evidence. |
| ALTRA Python clients 0.0.1 and 0.0.2, standard-library process and HTTP | Verified via fresh offline wheel installation and actual TinyStories CLI/service calls. |
| Third-party OpenAI SDK / clients | Not qualified; only a bounded native completion subset exists; generic chat, Responses and tools unsupported. |
| Codex, Claude Code | Unsupported as full agents; required Responses and Anthropic Messages routes are absent. No versions tested; no setup recipe is claimed. |
| OpenCode, Cline, Continue, Aider | Not qualified against actual client versions or agent tasks; do not substitute an ALTRA endpoint into a production workflow as if fully compatible. |
| LangChain, LlamaIndex | Not qualified; no claims about their wrappers, streaming tool loops or embeddings. |

Other Qwen2.5 and MoE raw-only resident routes are separately evidenced
and are not compatible with the pinned TinyStories SDK route. No tool
execution authority, generic chat, cloud fallback, context inference,
arbitrary remote code, embeddings or agent-task success is asserted.

For status, exact model/backend/mode evidence is exposed by
`altra support-matrix`, and `altra capabilities` describes only admitted
native capabilities. An agent/client qualification requires recording
the exact client version, endpoint and model SHA, running a disposable
task without cloud fallback, and verifying its actual results, error
and cancellation handling. A guide or API shape alone is not a pass.
