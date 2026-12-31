# Installed Codex local-provider qualification attempt

Status: **BLOCKED by host sandbox before HTTP dispatch**, not qualified. C16-R3 stays partial.

- Installed Codex CLI version 0.172.0-alpha.2.
- Exact ALTRA endpoint independently qualified by the native Sprint32 integration suite; proposed provider is the existing explicit `http://127.0.0.1:PORT/v1` Responses API with model `qwen25-pinned-q8`. Its present 64-input/128-total-token admission constraint is unchanged; actual Codex prompt size was not captured.
- Disposable Git repository, fresh HOME/CODEX_HOME/XDG directories, explicit synthetic provider key, zero provider retry settings, local provider only, no user configuration or session history read, approval policy never, shell tool and shell snapshot disabled, web search disabled. The harness is nonexecuting and intended solely to measure HTTP envelope shape.
- `unshare -Urn` created a distinct network namespace; loopback enabled by interface ioctl, `/proc/net/dev` confirmed only lo. No external route or cloud fallback. A local capture server was ready on an ephemeral port and configured to refuse any actual request with 400, not to fabricate inference.
- Read-only sandbox and independently constrained disposable workspace-write sandbox both failed before request dispatch: `failed to load AGENTS.md instructions ... bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted`.
- Legacy read-only Linux sandbox feature also failed before dispatch: `filesystem-restricted execution requires bubblewrap to isolate app-server sockets`.
- Nonexecuting `codex debug prompt-input` failed at the same AGENTS.md sandbox helper boundary.
- Actual captured HTTP requests: **0**. No agent response, tool calls, code edits or successful agent task. No fallback, no security bypass. Do not guess which unsupported fields a real installation would send or weaken server schema parsing.
- Next external qualification: a host where installed Codex's supported restricted Linux sandbox can start, with the same disposable repository and independently network-restricted provider. First capture exact request shape and actual token requirement; then evaluate a genuinely compatible model/context and transport. Never enable unrestricted agent execution to work around this blocker.
