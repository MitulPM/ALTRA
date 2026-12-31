# ALTRA Python client 0.0.1

An offline standard-library integration client for the native BLOOD ALTRA
executable and its bounded loopback HTTP interface. This wheel contains
no weights, engine math, native binary, network download logic or external
model/provider fallback. No PyPI publishing has been performed.

Build from source with Python 3.10+, a locally installed setuptools 77+
and wheel. From a clean source checkout (no network):
    
```sh
python -m pip wheel --no-index --no-deps --no-build-isolation sdk/python -w ./dist
python -m pip install --no-index --no-deps ./dist/altra_client-0.0.1-py3-none-any.whl
```

## Native local process

```python
from altra_client import LocalEngine

engine = LocalEngine("/absolute/path/to/altra")
model = "/absolute/path/to/stories15M-q8_0.gguf"
ids = engine.tokenize(model, "Once upon")
print(engine.token_count(model, "Once upon"))
result = engine.generate_ids(model, ids, max_tokens=8)
print(engine.detokenize(model, result).decode("utf-8"))
print(engine.tokenizer_info(model))
```

Pass the independently known file SHA-256 to `generate_ids(..., sha256=...)`
when exact artifact admission is required. The client passes native constraints,
not approximate emulation. Raw decode returns bytes because malformed or
incomplete UTF-8 is possible. Errors raise `AltraError`, never invoke an
alternative engine. Do not use this API to execute arbitrary commands.

## Local HTTP

Start ALTRA manually with an explicit random 32-byte hex bearer:

```sh
export ALTRA_HTTP_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
altra serve-local /absolute/path/to/stories15M-q8_0.gguf 8765 32
```

In a process where the same secret is available:

```python
import os
from altra_client import LoopbackClient

client = LoopbackClient(8765, os.environ["ALTRA_HTTP_TOKEN"])
model_id = client.models()["data"][0]["id"]
print(client.completion(model_id, "Once upon", max_tokens=8))
for event in client.stream_completion(model_id, "Once upon", max_tokens=8):
    print(event["choices"][0]["text"], end="")
```

Only 127.0.0.1, no redirects/proxies/DNS or hidden cloud fallback. This is
the verified native TinyStories greedy completion subset, not general
OpenAI/Anthropic/Codex compatibility. Other model families, tools, chat,
concurrency and API variations remain separately qualified capabilities.
Client and native APIs are development contracts; breaking behavior needs
new version and regression coverage before release. Never expose the
bearer publicly. No automatic retries of incomplete inference requests.

Independent installed wheel verification:
```sh
python tests/verify_python_sdk.py /absolute/altra /exact/stories15M-q8_0.gguf
```
