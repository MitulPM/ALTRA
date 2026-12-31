# Run ALTRA from your own workflow

The engine has no required GUI or SaaS account. The separate dependency-free
`altra-client` Python SDK and bounded native REST API let you use a CLI,
an existing agent tool, a local service or a UI that speaks the admitted
protocol. No external fallback is configured. The exact model and capability
matrix, not a claim of compatibility with every OpenAI client, determines
which requests work.

## Local document search in a team tool

Install the separate SDK using the reviewed build instructions; keep the
native binary and official MiniLM bundle local. This example reads a disposable
JSON request on standard input, ranks it using the actual native encoder,
and returns only document IDs and cosine scores. It does not persist data
or invent a generated answer. Scores are relative bi-encoder measures,
not calibrated relevance.

```sh
echo '{"query":"cat sleeping","documents":[{"id":"pet","text":"a cat sleeping on a sofa"},{"id":"car","text":"a car driving on a highway"}],"top_n":1}' |
  python examples/local_document_search.py --binary /local/altra --bundle /local/minilm
```

The same consumer can point to a private locally running encoder:
start `altra serve-local-minilm /local/minilm <exact-model-SHA> 8061 16`
with a random 64-hex bearer in `ALTRA_HTTP_TOKEN`. Substitute
`--port 8061` for binary/bundle in the example. Use separate owner-scoped
profiles for team isolation where actually supported; the MiniLM service
itself is a single locally authenticated session, not a multi-tenant server.
Never bind this profile to a network interface or share the bearer.

## Existing self-hosted client or UI

For an application supporting configurable OpenAI-style endpoints, use
the actual native server's loopback base URL (e.g. `http://127.0.0.1:8061/v1`)
and its explicit local bearer. The service must be reachable from that
client's own network namespace; a container's loopback is not the host's.
Do not turn a local endpoint into an unauthenticated public proxy.
Choose the exact ID from authenticated `GET /v1/models` and send only
the fields admitted by the relevant OpenAPI profile:

- Tiny pinned service: raw IDs / bounded `/v1/completions`.
- Exact Qwen2 chat: plain typed messages, sync/SSE Chat Completions
  and scoped Responses endpoints where supported; no generic tool/media claim.
- Official MiniLM: `/v1/embeddings` and ALTRA cosine rerank extension.

The actual official OpenAI, Anthropic-style and LangChain consumer
qualification receipts are separate; a named coding-agent host or specific
third-party GUI is **not** certified solely because it can set a base URL.
The supplied native SDK and documented HTTP contract are independently usable
and replaceable. No product lock-in, provider account or custom frontend required.
