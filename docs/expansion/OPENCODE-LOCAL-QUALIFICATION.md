# OpenCode local qualification: blocked by host network isolation

The official GitHub release API reported v2.7.0, with the Linux x64 archive of 131,118,988 bytes and published SHA-256 `da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60`. `opencode` is not installed. The artifact was neither downloaded nor executed: the required isolated local connection cannot be made in this environment. Published digest is not a downloaded-file verification.

Observed reproducible host gate:

```sh
unshare --user --map-root-user --net true  # exit 0
unshare --net true                        # exit 1, not permitted
unshare --user --map-root-user --net sh -c 'ip link set lo up'
# exit 1: Cannot open netlink socket: Operation not permitted
unshare --user --map-root-user --net python3 - <<'PY'
import socket
with socket.socket() as s:
    s.bind(('127.0.0.1', 0)); s.listen(1)
    socket.create_connection(s.getsockname(), timeout=1)
PY
# bind succeeds; connection fails, errno 101 Network is unreachable
```

Do not weaken the host restrictions or run an opaque agent with ordinary external access. In a separately approved runner where a loopback-only egress policy is already established, verify the official artifact byte hash before extraction, isolate HOME/config/data and the disposable repository, use only the explicit local finite model profile, deny other providers and all unneeded tools/plugins/MCP/updates, and capture actual native request(s). No provider keys except transient local synthetic bearer. No source download or invocation is implied by this plan.

OpenCode's V2 docs describe explicit providers, custom OpenAI-compatible Responses and Anthropic-compatible protocol packages, local endpoint settings, model limits and provider/tool policy controls: [providers](https://opencode.ai/docs/providers), [models](https://opencode.ai/docs/models/), [configuration](https://opencode.ai/docs/config). Configure a Responses-compatible local provider with the exact `qwen25-pinned-q8` alias and advertised 512-token context/32-token finite-tool-output bounds, not generic cloud capability values. Native API accepts only qualified finite tool schema, stateless explicit replay, and bounded prompts; a general agent's longer system prompt or arbitrary tool set may still be refused. Actual request shape and tool/permission behavior remain unobserved. Do not advertise OpenCode compatibility based on a documentation mapping or success with the official Python SDK.

C16-R1 remains partial; actual named hosts and broader tool/context qualification remain outstanding. The existing actual official SDK and bounded disposable fixture workflow is separate evidence.
