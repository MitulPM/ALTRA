# Ordinary generation configuration

`altra generation-config-schema` renders the typed native contract as JSON. `altra generation-config-man` renders a roff manpage from the same settings table, and `altra generate --help` prints the copyable command controls.

```sh
ALTRA_GENERATE_CONTEXT=128 ALTRA_GENERATE_MAX_TOKENS=2 ALTRA_GENERATE_THREADS=1 ALTRA_GENERATE_MODE=scalar \
  altra generate --env --model MODEL.gguf --ids 1 9038 2501

altra generate --env --config PROFILE --model MODEL.gguf --context 128 --max-tokens 2 --ids 1 9038 2501
```

Only an explicit first-position `--env` opts in. Exact supported environment names: `ALTRA_GENERATE_CONTEXT`, `ALTRA_GENERATE_MAX_TOKENS`, `ALTRA_GENERATE_THREADS`, `ALTRA_GENERATE_MODE`. No ambient model paths, hashes, prompts, shell commands, credentials or network configuration. Explicit CLI overrides environment; environment overrides a supplied private profile; profile overrides ordinary defaults. Invalid selected environment values fail before model work; a malformed shadowed value is intentionally ignored. Every admitted generation retains the existing `ALTRA feature-state` runtime receipt. The separate redacted `ALTRA config-sources` line is an input-selection receipt, not admission or completion; it explicitly lists environment fields selected/shadowed. Exact model family, vocabulary, digest, bounds, precision and memory constraints still apply. Text input uses the exact model tokenizer and has no fallback.

Native raw HTTP already fixes context 128, one worker, model identity and arithmetic at server admission; its request limit is 64 prompt IDs and 16 output tokens. These limits share the native contract; do not send CLI-only context/threads/mode or environment/profile settings per request (strict refusal). OpenAI subset text input has its own stricter bounds and tokenizer admission. HTTP capabilities disclose actual fixed active configuration. Native SDK `LocalEngine.generation_config_schema()` reads the installed contract, and `generate_ids(..., threads=1, profile=..., use_environment=True)` forwards to exactly the ordinary CLI. Existing no-profile/no-env SDK default remains 16 output tokens, scalar mode; with an explicit profile/environment, omitted fields follow native precedence. No arbitrary environment selection in HTTP or SDK server client.

Scope: explicit ordinary generation config only, not all experimental flags, platform services, ABI-v1 row codecs, or universal HTTP/API parity. Test harness uses only an existing exact TinyStories artifact. 
