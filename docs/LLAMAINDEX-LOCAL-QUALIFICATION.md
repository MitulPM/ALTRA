# Optional LlamaIndex local interoperability

The optional independent consumer test uses official PyPI
`llama-index-core==0.14.26`, `llama-index-llms-openai-like==0.9.0`,
`llama-index-llms-openai==0.9.1`, `llama-index-embeddings-openai==0.8.0`
and `openai==3.77.0`. Its 42-wheel resolver set is separately pinned by
official PyPI filename, URL and SHA-256 (28,041,589 compressed bytes).
The exact additional host dependencies used by the resolver are also
recorded. This is a development-only optional consumer: ALTRA does not
install LlamaIndex, Python dependencies, a tokenizer download or a remote
provider in its BLOOD engine.

Obtain only the official pinned wheel files in a disposable wheelhouse;
verify each hash against `docs/llamaindex-sdk-wheel-lock.json`. Reuse
existing exact OpenAI and LangChain witness wheels if present. Install
offline on the recorded compatible Python host:

```sh
python3 -m pip install --no-index --no-deps --no-compile --require-hashes \
  --find-links "$WHEELHOUSE" --target "$TARGET" \
  -r tests/llamaindex-sdk-requirements.lock
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TARGET" \
  python3 tests/verify_llamaindex_local.py "$ALTRA_BIN" "$QWEN_GGUF" "$MINILM_BUNDLE"
```

The actual `OpenAILike` Chat Completions and `OpenAILikeResponses` sync
and SSE wrappers use the admitted pinned model ID, explicit local URL,
greedy bounded output and synthetic local bearer. Responses explicitly
omits unsupported optional defaults using the upstream SDK's `omit`
sentinel in `additional_kwargs`; `track_previous_responses=False`,
`store=False`. The default wrapper without that configuration must
continue to receive native HTTP 400, rather than silently accept
unsupported state, tools or other fields. Requests are not rewritten by
the guard transport. `OpenAIEmbedding(model_name=...)` uses the explicit
upstream engine override so the actual native MiniLM model ID, dimensions
384, and raw text/float output are transported exactly.

The script guards both route/port/bearer/model and Python socket/DNS
access, denies async dispatch, uses no real provider key, and confirms
native sync and streaming text parity plus normalized exact batch/query
embedding results. The fixture does not qualify external named agents,
plugins, generalized function calls, arbitrary model families or a
production RAG application.
