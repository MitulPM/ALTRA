# Local HTTP API v1 — offline reference

The checked-in [OpenAPI 3.1 contract](openapi-v1.json) documents **only** ten implemented method/path pairs. The contract is downloadable and readable without a running server or Internet. ALTRA does not expose a live Swagger UI or `/openapi.json`; do not treat these as service routes. Schema version 1.0.0 describes native `/altra/v1` and the limited conditional OpenAI-wire routes below. A breaking change requires a new contract major; additive capability metadata is allowed.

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
| POST /altra/v1/tokenize | pinned tokenizer only | pinned tokenizer only | 404 |
| POST /altra/v1/token-count | pinned tokenizer only | pinned tokenizer only | 404 |
| POST /altra/v1/detokenize | pinned skip-special only | pinned skip/include | 404 |
| POST /altra/v1/apply-template | 404 | pinned plain branch | 404 |
| GET /v1/models | conditional list | 404 | 404 |
| POST /v1/completions | pinned Tiny only | 404 | 404 |

Use `serve-local-q8a`, `serve-local-qwen`, and `serve-local-moe-compat` for explicit modes. Model identity, exact SHA, backend and vocabulary are reported by native models; verify actual service capabilities before issuing requests. The additive, authenticated `diagnostics` object reports startup executable digest, native runtime/CPU class, current CPU-only driver status, serving limits and a readable summary; no unique host IDs, prompts, credentials or paths. See [capability diagnostics](expansion/CAPABILITY-DIAGNOSTICS.md). Native raw input has 1..64 IDs, `max_tokens` 1..16, vocabulary bounds 0..31999, 0..151935, or 0..65535 respectively. The schema's shared request envelope uses the maximum bound; its profile-specific component schemas enforce each active vocabulary. Every response is the actual model identity, SHA, emitted IDs and finish reason `eos` or `length`. No partial native success, persistent KV or native streaming.

## Conditional native token and template services

Use the authenticated `tokenizer_routes` and `apply_template` capability
booleans before calling these routes (missing or false means unserved).
Requests and replies are native JSON and contain no inference output.
Tokenize and count accept `{"text":"Hello","bos":"model"}`, with
`bos` model (default), bos or no-bos. Text is bounded to 1024 UTF-8 bytes;
NUL is refused. Results have `count`, and tokenize also `token_ids`,
limited to 128. Detokenize accepts `{"input_ids":[1],"include_special":false}`;
exact bytes are `bytes_hex`, with `text` null for invalid UTF-8, not lossy
replacement. Tiny excludes special pieces and rejects true; Qwen2.5
supports explicit include/skip. Maximum 128 input IDs; active exact
vocabulary bounds apply. Qwen2.5 template accepts
`{"messages":[{"role":"user","content":"Hello"}],"add_generation_prompt":true}`
with 1..16 typed plain messages; returns exact rendered text, token IDs,
count and pinned template SHA. Unsupported roles/content/metadata,
nonalternating history, control injection and oversized output refuse.
No tool/media support, arbitrary template interpreter, or MoE tokenizer
route. The Qwen resident service reserves additional bounded metadata
workspace only when conservative host headroom permits; otherwise it
retains raw-only service and reports tokenizer capability false. Tokenization is distinct from context admission.

## Conditional OpenAI wire subset

Only a pinned TinyStories artifact with admitted tokenizer supports completion. A modified shape-compatible raw Tiny model returns an empty OpenAI model list and completion refusal. Q8a affects raw generation only; OpenAI completion uses scalar. Example:

```sh
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" -H 'Content-Type: application/json' -d '{"model":"tinystories-llama-reference","prompt":[1],"max_tokens":2,"temperature":0}' http://127.0.0.1:8080/v1/completions
curl --no-buffer --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" -H 'Content-Type: application/json' -d '{"model":"tinystories-llama-reference","prompt":[1],"max_tokens":2,"stream":true}' http://127.0.0.1:8080/v1/completions
```

One prompt: raw 1..64 IDs or text up to 1024 **UTF-8 bytes** tokenizing to 1..64 IDs. Optional max_tokens defaults to 16; greedy only temperature=0, top_p=1, penalties=0, n=1 and echo=false. Unknown parameters rejected. Nonstream includes choices and usage. SSE consists of real UTF-8 text chunks (finish_reason null), a final empty chunk with stop or length, then `data: [DONE]` and close; no streaming usage field. Terminal error data instead closes without DONE. A dropped or incomplete stream is not a success. Content-Type starts with text/event-stream; no buffering claim for external clients/proxies.

## Errors and exclusions

JSON native errors contain a string `error`; /v1 wire errors contain an object with message, type, param and code. 400 invalid, 401 unauthorized (WWW-Authenticate: Bearer), 403 forbidden origin, 404 unsupported/unserved, 408 read deadline, 411 missing length, 413 body/request too large, 415 media type, 431 header too large, 500 failed generation, 503 unavailable/stale model, 504 inference deadline. All ordinary JSON replies close the connection. Check status rather than parsing an error as inference.

**Not implemented:** NDJSON, Ollama/Kobold aliases, OpenAI Chat/Responses, Anthropic Messages, tool execution, generic tokenization or arbitrary templates, arbitrary OpenAI parameters, TLS, proxy or vendor-specific administrative APIs. Optional protocols are absent rather than falsely advertised. No automatic external network use. Runtime compatibility and broader acceptance are tracked independently.

## Verification

`python3 tests/verify_openapi_contract.py --altra /absolute/altra --tiny /absolute/stories15M-q8_0.gguf` verifies the real loopback routes, JSON Schema subset and SSE event contract using Python standard library only. Optional `--qwen` and `--moe` exact artifacts independently exercise those services. No models are downloaded by this script. Passes qualify only the exercised profile, not other hosts/artifacts.

## Separate catalog lifecycle profile

Use the independently versioned [catalog lifecycle OpenAPI 3.1 contract](openapi-catalog-v1.json)
for `serve-local-catalog`, **not** the preceding fixed-model contract.
This is a separate native server with seven explicit method/path pairs,
one pinned catalog alias per process, and raw generation only:

```sh
altra serve-local-catalog /private/catalog tiny 8080 32 30000 lazy
# Or explicit startup loading instead of lazy:
altra serve-local-catalog /private/catalog tiny 8080 32 30000 startup
```

The same explicit bearer and loopback framing rules apply. The final
arguments specify finite connection cap, idle TTL in milliseconds
(100..600000) and mode (`lazy` or `startup`). Only exact admitted
TinyStories/Qwen2.5 reference artifacts are eligible, including a
valid managed catalog reference. No path/model override is accepted in
a request.

| Method/path | Lifecycle profile contract |
|---|---|
| GET /health | Ready 200; loading, unloaded, unloading or faulted 503 |
| GET /altra/v1/models | Lifecycle status envelope; actual models list only when ready |
| GET /altra/v1/capabilities | Lifecycle status envelope, raw-only capability and state |
| GET /altra/v1/lifecycle/status | Inspect lifecycle state without renewing TTL |
| POST /altra/v1/lifecycle/load | Exact wire body `{}`; starts load or returns current ready state |
| POST /altra/v1/lifecycle/unload | Exact wire body `{}`; requests release, then status confirms completion |
| POST /altra/v1/generate | Exact pinned vocabulary, independent raw token requests; lazy request may initiate load and return 503 |

Load/unload bodies are the literal two bytes `{}`, not arbitrary
JSON objects with model/path fields or whitespace. For example:

```sh
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" \
  -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8080/altra/v1/lifecycle/load
curl --fail --noproxy '*' -H "Authorization: Bearer $ALTRA_HTTP_TOKEN" \
  http://127.0.0.1:8080/altra/v1/lifecycle/status
```

Readiness is distinct from a listening socket. The status envelope
reports active mapped bytes and reservation only when ready; transitions
return null, and unloaded/faulted state returns zero. Release counts and
last released bytes refer to model mapping and reserved workspace, never
a measured operating-system RSS decrease. Only successfully completed
generation renews the idle timer, not status polling. A 503 can contain
a lifecycle status envelope or a native error, depending on the operation;
do not treat it as successful inference or automatically retry an
ambiguous completed request. Ready native generation returns the
family-specific model ID and digest, while status uses the exact
pinned catalog alias. The OpenAI completion/Chat/Responses and native
tokenizer/template routes are **not** exposed by this profile. Unsupported
routes normally return 404; a request during a load or unload transition
can instead receive 503. See the distinct fixed-model server if token
or template APIs are needed.

Actual native schema and lifecycle regression:

```sh
python3 tests/verify_catalog_lifecycle.py /local/altra /models/stories15M-q8_0.gguf /models/Qwen2.5-0.5B-Instruct-Q8_0.gguf
```

The independent verifier audits the exact seven source routes and
validates every observed JSON response against this contract while
exercising real Tiny/Qwen2.5 startup, lazy loading, isolated requests,
TTL, unload, reload, authentication, stale source and unsupported
operations. It uses disposable catalogs and model copies and observes
mapping removal through local process maps; no model download, external
network or public API qualification is implied.
