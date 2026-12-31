# ALTRA local HTTP v1 — experimental, bounded native service

This is an explicitly opt-in BLOOD-native, IPv4 loopback-only HTTP/1.1
service for the existing validated TinyStories Llama reference model
(single-file Q8_0, CPU scalar). Its native endpoints are not a general OpenAI / Anthropic API,
general model loader, streaming server or agent integration.

Generate an unpredictable 32-byte bearer as lowercase hexadecimal and pass it
in the process environment (do not put the key in the command line, source
control or logs):

```sh
export ALTRA_HTTP_TOKEN="$(openssl rand -hex 32)"
altra serve-local /absolute/path/stories15M-q8_0.gguf 8181 100
```

Port 0 requests an ephemeral port, reported on stderr. The connection limit
is mandatory, 1–1024. Each connection is processed serially and closed.
The service exits after the limit, a 60-second idle timeout or detected model
replacement. The fixed startup model is mapped read-only; callers must not
mutate mapped model files. The bearer is mandatory for all endpoints.

```sh
printf 'Authorization: Bearer %s\n' "$ALTRA_HTTP_TOKEN" | curl -sS -H @- \
  http://127.0.0.1:8181/health

printf 'Authorization: Bearer %s\n' "$ALTRA_HTTP_TOKEN" | curl -sS -H @- \
  http://127.0.0.1:8181/altra/v1/models

printf 'Authorization: Bearer %s\n' "$ALTRA_HTTP_TOKEN" | curl -sS -H @- \
  http://127.0.0.1:8181/altra/v1/capabilities

printf 'Authorization: Bearer %s\n' "$ALTRA_HTTP_TOKEN" | curl -sS -H @- \
  -H 'Content-Type: application/json' \
  --data '{"input_ids":[9038,2501],"max_tokens":8}' \
  http://127.0.0.1:8181/altra/v1/generate
```

The endpoint returns exact generated raw token IDs, SHA-256 model identity,
and explicit `eos` or `length` finish reason. Prompt must contain 1–64
native IDs (0–31999); output count is 1–16. Unknown or duplicate JSON fields,
invalid IDs, trailing JSON, duplicate framing, browser Origin, wrong Host,
transfer encoding, upgrades, and oversized/slow requests are rejected.
HTTP body and header caps are 8192 bytes each. Read and write deadlines are
5 seconds total, not idle timers. Inference has a 30-second deadline at
synchronous graph boundaries (not a hard asynchronous kernel kill).
No remote listeners, TLS, browser CORS, tool execution, network fallback,
request-supplied paths, persistent conversations or arbitrary model switching.
Production security review, hard asynchronous cancellation, streaming and
genuine OpenAI/Anthropic compatibility remain unqualified.

## Narrow OpenAI completion wire subset

For the exact pinned TinyStories artifact only, authenticated `GET /v1/models` and `POST /v1/completions` expose a single greedy completion, buffered or real incremental SSE for a raw integer-ID prompt. The endpoint verifies the official model digest, reports actual usage and finish reason, and rejects unknown parameters and incompatible modes, chat, Responses and Anthropic routes. True `stream:true` SSE generates each token before writing the corresponding chunk; UTF-8 byte boundaries are buffered only until a valid character. Successful streams finish with the actual finish reason and [DONE]; disconnect or invalid model mutation stops generation, with no fake success. A valid UTF-8 decoded completion is required. No broad SDK or agent compatibility is claimed. Python stdlib HTTP integration tests are independent client witnesses, not SDK qualification.
