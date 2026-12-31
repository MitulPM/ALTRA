# Optional LangChain local qualification

This independent consumer witness uses official PyPI packages `langchain-openai==1.8.11`, `langchain-core==1.9.8`, `langsmith==0.18.5`, `openai==3.77.0` and `httpx2==2.18.4` on the observed Linux x86-64 CPython 3.12 host. No ALTRA runtime dependency, remote provider, real credential, named agent or external tool execution is implied. Exact official wheel SHA-256/URLs are pinned in `docs/langchain-sdk-wheel-lock.json`; existing host dependency versions are recorded separately. Do not install unrelated extras or fetch tokenizer vocabulary: embeddings explicitly use raw text and float output.

Obtain the exact official wheels in a disposable wheelhouse; independently verify all hashes. Then install offline alongside the recorded host dependencies:

```sh
python3 -m pip install --no-index --no-deps --require-hashes \
  --find-links "$WHEELHOUSE" --target "$TARGET" \
  -r tests/langchain-sdk-requirements.lock
PYTHONPATH="$TARGET" python3 tests/verify_langchain_local.py \
  "$ALTRA_BIN" "$QWEN_PINNED_GGUF" "$MINILM_BUNDLE"
```

Actual wrapper Chat Completions sync/live streaming requires modern `max_completion_tokens`; older `max_tokens` remains accepted, both together refused. Both use the identical bounded output budget, no extra sampling/tool/media capability. The witness also exercises actual wrapper Responses sync/live streaming and raw-text MiniLM batch/query normalized embeddings. Explicit base URL, synthetic local bearer, zero retries, guarded sync transport, blocked async transport and Python socket audit prevent non-loopback model dispatch; LangSmith tracing disabled.

A finite tool wrapper negative result is separate: the pinned LangChain wrapper emitted `strict:false` on the actual wire despite `bind_tools(strict=True)`, and native ALTRA correctly refused the request. Do not claim full LangChain agent/tool compatibility or weaken the native finite-schema gate. Official OpenAI/Anthropic SDK native finite tool witnesses remain separately qualified. Codex actual host remains blocked, Claude Code sign-in and other named agents remain unqualified.
