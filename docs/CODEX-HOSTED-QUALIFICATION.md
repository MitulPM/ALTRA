# Official Codex named local host qualification

The official latest stable release API at review returned
[rust-v0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0)
Linux x86_64 musl standalone archive, 127,284,127 bytes, published SHA-256
`5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008`.
The exact pinned [source license](https://github.com/openai/codex/blob/rust-v0.180.0/LICENSE)
is Apache-2.0; bundled third-party notices and exact package advisory
coordinates are not independently qualified. No npm, installer, sign-in,
OpenAI API key, ChatGPT usage allowance, or cloud endpoint is used.

The separate hosted test uses the same reviewed official Python3.12.16
slim-trixie Linux/amd64 platform-manifest/config pin and strict nonroot,
network-none, read-only, capability-dropped, no-new-privileges disposable
Docker policy as the OpenCode variant. Before any Codex invocation, real
loopback TCP and external route refusal, caps, read-only mounts, nonroot
and absence of credentials are independently checked. The exact model,
native binary and official Codex executable are read-only. Runtime ABI
failure, sandbox refusal, or incompatible wire are retained; no bypass,
alternate sandbox or provider fallback is attempted.

The exact [rust-v0.180.0 configuration schema](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/config.schema.json)
admits a custom provider with local `base_url`, `wire_api="responses"`,
synthetic local-only `env_key`, `requires_openai_auth=false`, disabled
websockets/retries, and explicit read-only/never sandbox policy. The
disposable configuration disables shell, unified execution, code mode,
apps, plugins, multi-agent, remote model discovery, web search, memory
and hooks. The one-shot task supplies the text of a disposable canary
and requires the actual native response to answer it without tools or file
changes. No user data or real repository is mounted.

The guarded proxy permits only exact local model Responses payloads and
never rewrites their contents; nonempty tool declarations or alternate
model/endpoint/auth refuse before inference. Native unsupported fields,
context or state errors are preserved with actual wire field types,
request/response digests and native status/error. The receipt must show
genuine native output, matching canary, normal Codex exit, unchanged
fixture, no tool/command/file events and no alternate dispatch to count
as scoped actual named-host acceptance. General Codex agent compatibility
is not implied, and a green observation job alone is not acceptance.
