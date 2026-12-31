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
This is a separate native server with twelve explicit method/path pairs (schema 1.2.0),
one pinned catalog alias per process, and raw generation only:

```sh
altra serve-local-catalog /private/catalog tiny 8080 32 30000 lazy
# Or explicit startup loading instead of lazy:
altra serve-local-catalog /private/catalog tiny 8080 32 30000 startup
```

The same explicit bearer and loopback framing rules apply. The final
arguments specify finite connection cap, idle TTL in milliseconds
(100..600000) and mode (`lazy` or `startup`), and optional exact trusted restart SHA. Only exact admitted
TinyStories/Qwen2.5 reference artifacts are eligible, including a
valid managed catalog reference. No path/model override is accepted in
a request.

| Method/path | Lifecycle profile contract |
|---|---|
| GET /health | Ready 200; loading, unloaded, unloading, paused, paused-unloaded, draining, drained or faulted 503 |
| GET /altra/v1/models | Lifecycle status envelope; actual models list only when ready |
| GET /altra/v1/capabilities | Lifecycle status envelope, raw-only capability and state |
| GET /altra/v1/lifecycle/status | Inspect lifecycle state without renewing TTL |
| POST /altra/v1/lifecycle/load | Exact wire body `{}`; starts load or returns current ready state |
| POST /altra/v1/lifecycle/unload | Exact wire body `{}`; requests release, then status confirms completion |
| POST /altra/v1/lifecycle/drain | Exact wire body `{}`; latches owner drain, finishes already-dispatched serial work, releases model, rejects new admission |
| POST /altra/v1/lifecycle/stop | Exact wire body `{}`; only after drained, exits cleanly |
| POST /altra/v1/lifecycle/pause | Exact body `{}`; pause new admission without cancelling dispatched work |
| POST /altra/v1/lifecycle/resume | Exact body `{}`; resumes retained model or wakes same pinned alias |
| POST /altra/v1/lifecycle/cache-clear | Exact body `{}`; reports zero because no persistent cross-request KV exists |
| POST /altra/v1/generate | Exact pinned vocabulary, independent raw token requests; lazy request may initiate load and return 503 |

All administrative control bodies are the literal two bytes `{}`, not arbitrary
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

The independent verifier audits the exact twelve source routes and
validates every observed JSON response against this contract while
exercising real Tiny/Qwen2.5 startup, lazy loading, isolated requests,
TTL, unload, reload, authentication, stale source and unsupported
operations. It uses disposable catalogs and model copies and observes
mapping removal through local process maps. See [graceful drain](expansion/CATALOG-GRACEFUL-DRAIN.md) and `tests/verify_catalog_drain.py` for actual owner drain, exact restart and fault recovery. [Admin controls](expansion/CATALOG-ADMIN-CONTROLS.md) document pause, resume, TTL sleep/wake and explicit zero cache-clear; no model download, external
network or public API qualification is implied.

## Separate metadata-only tokenizer profile

The [metadata tokenizer OpenAPI 3.1 contract](openapi-tokenizer-v1.json)
documents a third explicit server profile, `serve-local-tokenizer`.
It exposes the exact admitted dense LFM2.5 and SmolLM-Q8 tokenizer and
plain template branches **without loading inference weights or a model
graph**. It is separate from the fixed 10-route inference server and
twelve-route catalog lifecycle server.

```sh
altra serve-local-tokenizer /absolute/LFM2.5-2.6B-Q8_0.gguf <official-model-sha256> 8080 32
```

A known exact official digest and size are mandatory:
- Dense LFM2.5-2.6B official Q8_0: SHA-256 `1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9`, 2,874,779,648 bytes.
- SmolLM 135M Instruct v0.2 official Q8_0: SHA-256 `a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220`, 144,811,552 bytes.
 The server opens a
retained read-only regular descriptor, streams the entire file through
bounded SHA-256 verification, reads at most 16 MiB of header prefix,
and admits exact tokenizer/template metadata from the same checked file.
The complete digest calculation reads payload bytes but never maps model
weights; inference state, graph and generation are not created. It listens
only after successful artifact/header/tokenizer validation. Descriptor
and named path identities are checked before and after each response;
detected replacement returns 503 and the service exits. As with other
ALTRA file admission, this is conservative trusted-owner snapshot
validation, not protection against a privileged writer maliciously
modifying and restoring an active file's content/stat.

The seven supported method/path pairs are GET /health,
GET /altra/v1/models, GET /altra/v1/capabilities,
and POST /altra/v1/tokenize, /altra/v1/token-count,
 /altra/v1/detokenize and /altra/v1/apply-template.
The three GET routes return the same exact verified metadata status
including model digest, header digest/byte count, vocabulary, bounds,
`payload_mapped:false`, and `inference_supported:false`. All routes
require the same explicit bearer and bounded loopback framing.
The four POST routes reuse the strict typed request schema and
explicit model/BOS/no-BOS and special include/skip controls already
described above. Dense and Smol plain template output includes exact
rendered text, token IDs/count and pinned digest. No arbitrary
Jinja/tool/media support or generic model compatibility claim.
Generation, OpenAI and lifecycle controls are not implemented in this
profile; known unsupported operations return 404.

The exact official full MoE tokenizer is source-accessible via existing
header-only CLI encode/count/decode paths and verified-program text CLI,
but is not admitted here pending an actual full-artifact HTTP witness.
Qwen3 text/template support remains unqualified.

```sh
# With the offline installed Python SDK wheel available:
python3 tests/verify_metadata_tokenizer.py --altra /local/altra \
  --dense /models/LFM2.5-2.6B-Q8_0.gguf \
  --smol /models/smollm-135m-instruct-add-basics-q8_0.gguf
```

This checks seven exact source routes, real native SDK/CLI token counts,
IDs, decode and both plain template variants, explicit BOS and special
decode, exact SHA/size and stale-source refusal, generation refusal,
and process mappings observed on Linux. No model downloads or publication.

## Explicit Qwen2.5 plain synchronous OpenAI chat profile

For the exact official Qwen2.5-0.5B-Instruct Q8_0 GGUF (SHA256
`ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e`)
choose the *separate*, opt-in resident service:

```sh
# ALTRA_HTTP_TOKEN must already contain a fresh random 64-hex secret.
altra serve qwen-chat /models/Qwen2.5-0.5B-Instruct-Q8_0.gguf 0 20
# Same explicit command:
# altra serve-local-qwen-chat /models/Qwen2.5-0.5B-Instruct-Q8_0.gguf 0 20
```

No weights or keys downloaded; it refuses startup unless the exact native
graph, Qwen plain-chat tokenizer/template, known startup projection, and
workspace admission all pass. It retains the same eight authenticated
native /health and /altra/v1 routes, and additionally GET /v1/models
and POST /v1/chat/completions. The former reports only the exact resident
`qwen25-pinned-q8` ID. The ten-route original fixed contract
(`serve-local`, `serve-local-qwen`, etc.) stays unchanged; Tiny chat remains
unsupported, raw Qwen still refuses all OpenAI endpoints. Separate, offline
[profile OpenAPI 3.1](openapi-qwen-chat-v1.json) references the unchanged
fixed native schemas for the common routes.

```sh
curl --header "Authorization: Bearer $ALTRA_HTTP_TOKEN" \
  --header 'Content-Type: application/json' \
  --data '{"model":"qwen25-pinned-q8","messages":[{"role":"system","content":"Answer only yes."},{"role":"user","content":"Is 1+1=2?"}],"max_tokens":8,"temperature":0,"stream":false}' \
  http://127.0.0.1:<actual-port>/v1/chat/completions
```

One plain-text system/user/assistant conversation, optional leading
system, strict alternation and final user; no tool/media/control literals.
16 messages maximum, 1024 UTF-8 bytes per message, 64 rendered input
tokens, 16 generated tokens (default 16), no truncation. The exact model
template inserts its default system message when absent. One greedy
choice, default temperature 0; only top_p=1 and zero penalties, n=1.
Unknown/duplicate parameters or alternate model IDs are refused.

Response is `chat.completion` with an independent random request ID,
wall-clock creation seconds, choice index 0, assistant role/content,
stop on actual admitted EOG or length on actual token limit, and usage
computed from the rendered input and actual emitted IDs (including EOG).
Generated unsupported control tokens or incomplete UTF-8 cause complete
structured refusal rather than silently dropping characters or guessing.
No SSE: **stream=true is refused**, not buffered or replayed. There is
no cross-request state, tool execution, Anthropic, Responses, audio/image,
parallel inference, remote fallback, or generic OpenAI compatibility.
Synchronous graph execution has boundary deadline checks, not an
independently qualified per-token socket-disconnect cancellation path.
See `/altra/v1/capabilities` for explicit profile flags.

```sh
python3 tests/verify_qwen_chat_http.py --altra /local/altra \
  --qwen /models/Qwen2.5-0.5B-Instruct-Q8_0.gguf
```
