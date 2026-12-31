# Official hosted OpenCode read-only qualification

This opt-in isolated Ubuntu workflow pins the official v2.7.0 standalone
Linux x64 archive (131,118,988 bytes, published SHA-256
`da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60`).
It verifies bytes before copying only the named regular executable from
the archive (no tar path extraction). The standalone release is the
complete dependency pin; no dynamic npm dependencies or plugin installs
are allowed. BLOOD and exact official Qwen2.5 weights use the existing
project pins. Native source compilation precedes the independent test.

The official binary is invoked only inside a fresh bubblewrap user,
network, PID, IPC and UTS isolation scope, with no effective capabilities,
nested user namespaces disabled, no credential environment, no checkout,
no real home, and isolated writable fixture/cache. Before *any* OpenCode
invocation, the harness independently tests exact loopback-only interfaces,
real local TCP, failed reserved nonloopback route, and absent secret
environment. A failed precondition is a blocker with no fallback. The
system bubblewrap and compiler package versions are recorded.

The [official V2 CLI](https://opencode.ai/docs/cli/commands),
[model configuration](https://opencode.ai/docs/models),
[provider and tool policies](https://opencode.ai/docs/policies), and
[custom agent configuration](https://opencode.ai/docs/agents) define
the narrow read-only ask task. Explicit local-only provider and
deny-all tool/integration policies, actual authenticated native wire
responses and an immutable disposable canary are independently observed.
The proxy forwards only the exact native model's plain chat payload,
rejects nonlocal model/tool declarations, and does not rewrite requests.
If the wrapper's system prompt, extra fields, auth or context are
incompatible, the native status/error or guarded refusal is preserved.

A workflow success only means the bounded observation completed. The
JSON receipt field `named_host_accepted` is the separate actual acceptance
gate: genuine native completion, correct canary answer, normal agent exit,
unchanged fixture, no tool event and no refused alternate routes.
Neither prior local isolation failure nor a hosted startup counts as
compatibility. No coding edits, general agent capability or other named
host is implied.
