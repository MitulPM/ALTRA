# ALTRA Python client 0.0.2

An offline standard-library integration client for the native BLOOD ALTRA
executable and its bounded loopback HTTP interface. This wheel contains
no weights, engine math, native binary, network download logic or external
model/provider fallback. No PyPI publishing has been performed.

Build from source with Python 3.10+, a locally installed setuptools 77+
and wheel. From a clean source checkout (no network):
    
```sh
python -m pip wheel --no-index --no-deps --no-build-isolation sdk/python -w ./dist
python -m pip install --no-index --no-deps ./dist/altra_client-0.0.2-py3-none-any.whl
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

Only 127.0.0.2, no redirects/proxies/DNS or hidden cloud fallback. This is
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

## API negotiation and compatibility

Python client releases and native engine releases are independent. The
0.0.2 client adds opt-in, explicit version negotiation to the 0.0.1
surface; all previous methods and connection counts remain unchanged.
Before using a newly started engine/service, an integrator can call:

```python
cli_capabilities = engine.negotiate(major=1)
http_capabilities = client.negotiate(major=1)
assert http_capabilities["openai_completions_subset"]
```

The native CLI capability JSON schema and the authenticated
`altra-native-http-v1` capability document negotiate independently, with
strict integer schema 1 and no-fallback checks. HTTP additionally requires
loopback-only. An incompatible or malformed document raises
`AltraError` before submitting any inference. New major requests are
refused without a process or network operation, and unknown additive fields
are preserved. This is an explicit handshake; existing 0.0.1 calls are
not silently changed to make extra native processes or HTTP requests.
Each HTTP handshake consumes one connection from the finite server cap.
Repeat after restarting the service or changing binaries. A valid major
does not imply all operations, models or backends are supported; use
the actual capabilities and support matrix. No HTTP discovery on
arbitrary endpoints.

### Version/deprecation policy

- API v1 names, argument meaning, response types and error semantics remain
  supported across additive client and native releases. Unknown additive
  JSON members must not break v1 clients. Existing members are not retyped,
  removed, or repurposed.
- Deprecated v1 functionality is announced in CHANGELOG and SDK docs,
  with a replacement and removal major. It remains functional throughout
  v1 and for at least two subsequent minor client releases before removal
  in a new major. Where security requires emergency refusal, document the
  exact behavior and regression rather than silently falling back.
- Incompatible changes require an independently negotiable new API major;
  ABI changes require new exported v2 names rather than changing `_v1`.
  Pin to a qualified client/native combination until the newer major is
  separately verified. This is a compatibility commitment, not a claim
  about unbuilt future versions or unqualified SDK languages.
- Run the previous 0.0.1 installed wheel consumer and current 0.0.2
  installed consumer against the exact native build before claiming
  backwards compatibility. Current evidence covers the Linux TinyStories
  native CLI and authenticated HTTP subset only.

Reproduce the backwards-compatibility check using an independently verified
local checkout of develop commit
`17c21e922246a944b84228d315b35d4dd43a36d4` as the previous SDK source:

```sh
bash tests/verify_sdk_compatibility.sh /local/previous-checkout /local/altra /local/stories15M-q8_0.gguf
```

The script uses an isolated temporary directory and checks both wheel
dependency manifests. It does not install packages into the host Python,
retrieve model weights, or access the network.

### Native HTTP tokenizer and pinned plain template

The explicitly opted-in authenticated loopback service advertises
`tokenizer_routes`, `tokenizer_special_decode` and `apply_template` in
`negotiate()`. Call only capabilities that are true for that service.
For pinned Tiny/Qwen2.5 tokenizer routes:

```python
tokens = client.tokenize("Hello", bos="no-bos")
count = client.token_count("Hello", bos="no-bos")
decoded = client.detokenize(tokens["token_ids"])
raw = bytes.fromhex(decoded["bytes_hex"])
```

The exact native decoder returns reversible bytes as hex, with UTF-8
`text` only when valid. Tiny rejects `include_special=True`; Qwen2.5
accepts either explicit special decode policy. Ordinary text is bounded
to 1,024 UTF-8 bytes, output/decode IDs to 128. No inference occurs.
Only the pinned Qwen2.5 service exposes the admitted no-tools chat
template branch:

```python
messages = [{"role": "user", "content": "Hello!"}]
rendered = client.apply_template(messages, add_generation_prompt=True)
# Independent local CLI adapter (no server):
ids = engine.tokenize_qwen(model, "Hello", bos="no-bos")
rendered_ids = engine.apply_template_qwen(model, messages,
                                        add_generation_prompt=True, token_ids=True)
```

The template returns exact text, token IDs, count and template digest;
it does not accept generic Jinja, tool/media content, model paths or
arbitrary template code. MoE service and unqualified models refuse
these routes. Other existing SDK methods remain unchanged.

The separate native metadata-only server supports exact dense LFM2.5
and SmolLM Q8 artifacts without mapping inference weights. The same
`LoopbackClient.negotiate()` and tokenizer/token-count/detokenize/
apply_template methods work on its explicit profile; capability
`inference_supported` is false. For pinned LFM/Smol/Qwen local CLI
inspection, the SDK can also return the machine-readable native
rendered prompt contract (weights are never mapped):

```python
prepared = engine.apply_template_local(
    model, [{"role": "user", "content": "Hello!"}],
    add_generation_prompt=True, context=128,
)
print(prepared["token_ids"], prepared["rendered_text"])
```

The service performs a full pinned model SHA verification by streaming
bytes before listening; this is distinct from the local CLI's bounded
header-only prompt inspection. Neither path executes a model or external
template code.

Explicit SmolLM local SDK BOS/special controls are also available as
`tokenize_smol`, `token_count_smol`, and `detokenize_smol`, matching
the existing pinned native Smol CLI.

Dense LFM2.5 explicit local BOS/special controls: `tokenize_lfm`,
`token_count_lfm`, and `detokenize_lfm`. These call the new native
header-only `lfm-tokenize-policy`, `lfm-token-count-policy`, and
`lfm-detokenize-policy` commands. No inference or model payload mapping.
