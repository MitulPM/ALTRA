# Optional native MCP diagnostic server

ALTRA provides explicit local stdio only, pinned to MCP 2025-06-18 [transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports), [lifecycle](https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle) and [tools](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) conventions. A host must negotiate that version (the server offers it when the client proposes another). No claim of newer stateless protocol or any agent host compatibility without separate qualification.

The owner launches the executable with the precise local regular GGUF, trusted SHA-256, explicit maximum bytes and allowed scope. There is no default server launch, directory discovery, credential read, arbitrary resource path, external tool execution, inference, network listener/request or setup mutation.

```sh
altra mcp-diagnostics /owner/model.gguf <trusted-sha256> <max-bytes> model
# Owner explicitly expands scope for executable identity:
altra mcp-diagnostics /owner/model.gguf <trusted-sha256> <max-bytes> model-and-runtime
```

| Scope | Tools |
| --- | --- |
| model | `altra_model_identity` (actual authenticated structural GGUF identity), `altra_setup_check` (actual effective read-only launch scope) |
| model-and-runtime | Above plus `altra_runtime_identity` (actual executable SHA, version, OS/CPU target) |

All input schemas accept only empty arguments. The fixed path is authenticated via a retained descriptor with no-follow open and the explicitly bounded byte cap (maximum 4 GiB), and each identity call checks for a changed descriptor/path snapshot. Model shape identification is not runtime validation. No path, environment or private host details are returned; no model content is transmitted beyond bounded header facts and digest. No changes to the source artifact.

JSON-RPC 2.0 UTF-8 newline-delimited messages, `initialize` + `notifications/initialized`, `ping`, `tools/list`, `tools/call`; bounded 64 KiB frames, 256 distinct request IDs and one synchronous request at a time. Notifications, including late cancellation, never receive replies; this small read-only diagnostic profile has no long-running asynchronous tool jobs or in-flight cancellation guarantee. Unknown methods/tools, extra arguments, malformed/oversized frames and repeated IDs fail closed; no arbitrary resources/prompts, filesystem write, setup execution, network or fallback. EOF exits. Replies use MCP text content with duplicate structuredContent for exact machine use.

Independent live stdio qualification `tests/verify_mcp_diagnostics.py` exercises lifecycle, exact scope discovery, real model/build identities, request framing, stale-file refusal, malformed input, late cancellation notification, disallowed execution/path selection and clean shutdown. It does not claim real Codex/Claude host qualification or general MCP compatibility.
