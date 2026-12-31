# Codex CLI tool-policy boundary (rust-v0.180.0)

C16-R1 remains partial. The S65 actual hosted official executable ran inside the pinned network-none nonroot container, sent a native-provider Responses request containing three tool declarations (namespace, function, namespace), and exited 1 after the guard rejected declarations. No request reached ALTRA; no tool executed; the disposable canary remained unchanged. This proves an honest named-host compatibility boundary, not Responses incompatibility (native transport was not tried). See `evidence/codex-s65-hosted-held.json`.

## Pinned upstream audit

| Official release source | SHA-256 | Observation |
|---|---|---|
| [config.schema.json](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/config.schema.json) | e5ff90a8c1114935bd1d81ef0a1276d96b50a2238da56b1e3435a6c5484fe9da | Public nested `ToolsToml` exposes experimental_request_user_input, image_generation storage, update_plan and web_search; no universal tool deny/allowlist. Feature flags are individually scoped. |
| [exec CLI](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/exec/src/cli.rs) | 856e7797c17663f2485b7939762138915e334dc4cc9fd71205c6967865bded8e | No global deny-all tool flag identified in public exec CLI. |
| [ToolPolicy](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/ext/extension-api/src/tool_policy.rs) | 658af961beda1895dbc7e85759905e0e3d72441c5b91ab4a608522ce1bbff41e | Actual internal host policy supports `allowed_tools: Some(vec![])` and immutable startup ceiling. The source explicitly supplies it through ExtensionDataInit, not as public TOML/CLI. Policy intersects restrictions and does not replace permission checks. |
| [ToolRegistry](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/tools/registry.rs) | 713ba18cc376a577895730ad4b94f4be55d6de078fbc83bd2eb76e1530ee7360 | Registration and generated wrapper exposure consult the internal policy. |

The public read-only sandbox and never-approval settings are not a model tool-schema allowlist. Existing shell/unified/code-mode/apps/plugin/web-search flags did not suppress the three actual declarations. Turning off more unrelated flags, altering the proxy body, silently dropping namespaces, or treating declarations as the finite local tool schema is not supported evidence.

No new Codex execution is scheduled by this audit. The next admissible route requires an official supported standalone tool-deny configuration or a separately qualified versioned upstream host API exposing the restrictive policy, plus a native Responses request actually received unchanged and a successful read-only result. Any unrelated protocol fields must be qualified only from observed wire behavior; this negative request did not establish their acceptance. Preserve network-none, nonroot, read-only input, synthetic local bearer, and guard restrictions.
