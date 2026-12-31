# Optional upstream Python SDK qualification

This is a consumer compatibility witness, not an inference implementation or a runtime dependency. ALTRA's native profiles remain independent of OpenAI/Anthropic libraries. The checked SDK versions are the official PyPI OpenAI 3.77.0 and Anthropic 2.25.0, using CPython 3.12 Linux x86-64 and httpx2 2.18.4. The lock provides the exact SHA-256 of wheels downloaded from `files.pythonhosted.org`; no third-party model service or provider account is involved. Existing environment dependency versions are recorded separately; they were not redownloaded.

Reproduce by obtaining the exact official wheels in a disposable local wheelhouse, verifying each SHA-256 in `docs/upstream-sdk-wheel-lock.json`, and then installing offline:

```sh
python3 -m pip install --no-index --no-deps --require-hashes \
  --find-links "$WHEELHOUSE" --target "$TARGET" -r tests/upstream-sdk-requirements.lock
PYTHONPATH="$TARGET" python3 tests/verify_official_sdk.py \
  "$ALTRA_BIN" "$QWEN_PINNED_GGUF" "$MINILM_BUNDLE"
```

Both SDKs use explicit loopback base URLs, explicit synthetic credentials, zero retries, no ambient proxy, and a guarded HTTP transport with an additional Python socket audit hook refusing external connections or lookups. Native model digests are checked. The finite tool calls do not execute any code or call any service: only explicitly supplied synthetic result JSON returns to the exact authenticated native request. Typed SDK consumer parity does not qualify Codex or Claude Code, other models, remote services, arbitrary tools, reasoning, or unsupported protocol surfaces; they require separate evidence.
