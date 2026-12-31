# Local HTTP API v1 — offline reference

The checked-in [OpenAPI 3.1 contract](openapi-v1.json) documents **only** six implemented method/path pairs. The contract is downloadable and readable without a running server or Internet. ALTRA does not expose a live Swagger UI or `/openapi.json`; do not treat these as service routes. Schema version 1.0.0 describes native `/altra/v1` and the limited conditional OpenAI-wire routes below. A breaking change requires a new contract major; additive capability metadata is allowed.

## Start and discover

Generate an externally random 32-byte secret, e.g. `export ALTRA_HTTP_TOKEN="$(openssl rand -hex 32)"`. Never put real credentials in shared examples or diagnostic reports. Bind locally using an actual verified model file:

```sh
altra serve-local /absolute/stories15M-q8_0.gguf 8080 12
# In a second shell with the same ALTRA_HTTP_TOKEN:
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" http://127.0.0.1:8080/health
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" http://127.0.0.1:8080/altra/v1/models
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" http://127.0.0.1:8080/altra/v1/capabilities
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" -H 'Content-Type: application/json' -d '{"input_ids":[1],"max_tokens":2}' http://127.0.0.1:8080/altra/v1/generate
```

The third argument after the binary and service verb is the finite connection cap (1..1024); port 0 prints an ephemeral port. HTTP/1.1, loopback only, one request per connection, exact Host header localhost or 127.0.0.1 plus port. Authorization mandatory **on every route**, including health. POST requires explicit Content-Length, exact application/json, at most 8192 body bytes; header budget 8192 bytes and total 16384 bytes. Transfer-Encoding, compression, upgrades, proxying and cross-origin requests refused. Duplicate JSON properties, unknown fields, invalid types, trailing values and out-of-range IDs refused. There is no fallback service, dynamic model loading, or remote engine.

## Operations and profiles

| Method/path | Tiny scalar/Q8a | pinned Qwen2.5 raw | pinned LFM2 MoE raw |
|---|---|---|---|
| GET /health | ready | ready | ready |
| GET /altra/v1/models | fixed model | fixed model | fixed model |
| GET /altra/v1/capabilities | actual limits | actual limits | actual limits |
| POST /altra/v1/generate | raw IDs | raw IDs | raw IDs |
| GET /v1/models | conditional list | 404 | 404 |
| POST /v1/completions | pinned Tiny only | 404 | 404 |

Use `serve-local-q8a`, `serve-local-qwen`, and `serve-local-moe-compat` for explicit modes. Model identity, exact SHA, backend and vocabulary are reported by native models; verify actual service capabilities before issuing requests. The additive, authenticated `diagnostics` object reports startup executable digest, native runtime/CPU class, current CPU-only driver status, serving limits and a readable summary; no unique host IDs, prompts, credentials or paths. See [capability diagnostics](expansion/CAPABILITY-DIAGNOSTICS.md). Native raw input has 1..64 IDs, `max_tokens` 1..16, vocabulary bounds 0..31999, 0..151935, or 0..65535 respectively. The schema's shared request envelope uses the maximum bound; its profile-specific component schemas enforce each active vocabulary. Every response is the actual model identity, SHA, emitted IDs and finish reason `eos` or `length`. No partial native success, persistent KV or native streaming.

## Conditional OpenAI wire subset

Only a pinned TinyStories artifact with admitted tokenizer supports completion. A modified shape-compatible raw Tiny model returns an empty OpenAI model list and completion refusal. Q8a affects raw generation only; OpenAI completion uses scalar. Example:

```sh
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" -H 'Content-Type: application/json' -d '{"model":"tinystories-llama-reference","prompt":[1],"max_tokens":2,"temperature":0}' http://127.0.0.1:8080/v1/completions
curl --no-buffer --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" -H 'Content-Type: application/json' -d '{"model":"tinystories-llama-reference","prompt":[1],"max_tokens":2,"stream":true}' http://127.0.0.1:8080/v1/completions
```

One prompt: raw 1..64 IDs or text up to 1024 **UTF-8 bytes** tokenizing to 1..64 IDs. Optional max_tokens defaults to 16; greedy only temperature=0, top_p=1, penalties=0, n=1 and echo=false. Unknown parameters rejected. Nonstream includes choices and usage. SSE consists of real UTF-8 text chunks (finish_reason null), a final empty chunk with stop or length, then `data: [DONE]` and close; no streaming usage field. Terminal error data instead closes without DONE. A dropped or incomplete stream is not a success. Content-Type starts with text/event-stream; no buffering claim for external clients/proxies.

## Errors and exclusions

JSON native errors contain a string `error`; /v1 wire errors contain an object with message, type, param and code. 400 invalid, 401 unauthorized (WWW-Authenticate: Bearer), 403 forbidden origin, 404 unsupported/unserved, 408 read deadline, 411 missing length, 413 body/request too large, 415 media type, 431 header too large, 500 failed generation, 503 unavailable/stale model, 504 inference deadline. All ordinary JSON replies close the connection. Check status rather than parsing an error as inference.

**Not implemented:** NDJSON, Ollama/Kobold aliases, OpenAI Chat/Responses, Anthropic Messages, tool execution, tokenization endpoints, arbitrary OpenAI parameters, TLS, proxy or vendor-specific administrative APIs. Optional protocols are absent rather than falsely advertised. No automatic external network use. Runtime compatibility and broader acceptance are tracked independently.

## Verification

`python3 tests/verify_openapi_contract.py --altra /absolute/altra --tiny /absolute/stories15M-q8_0.gguf` verifies the real loopback routes, JSON Schema subset and SSE event contract using Python standard library only. Optional `--qwen` and `--moe` exact artifacts independently exercise those services. No models are downloaded by this script. Passes qualify only the exercised profile, not other hosts/artifacts.
