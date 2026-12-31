# Explicit catalog-bound native CPU resident lifecycle (C17-R1)

This is an independent local native HTTP control plane for one pinned
catalog alias: exact TinyStories Q8 or official Qwen2.5 Q8. It retains
the actual compiled/mapped model across independent requests and never
accepts an arbitrary remote filesystem path through HTTP. Existing
fixed Tiny/Qwen/MoE HTTP APIs remain unchanged. Multi-model scheduling,
shared user sessions, remote serving, physical GPU and arbitrary
model/backend support are separate requirements.

```sh
altra catalog-init /private/catalog
altra catalog-add-reference /private/catalog tiny /private/stories15M-q8_0.gguf 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6
# Set ALTRA_HTTP_TOKEN to a newly generated random 64 lowercase hex chars.
altra serve-local-catalog /private/catalog tiny 0 250 1500 lazy
```

The owner supplies explicit local catalog, alias, loopback port (zero =
ephemeral), finite accepted-connection budget (1..1024), idle TTL (100..
600000 ms), and startup behavior (`lazy` or `startup`). No hidden
download, cloud fallback, or model substitution. Both startup modes
allow explicit load and idle eviction. Startup eagerly loads once; lazy
initial generation accepts the load and returns retryable 503 loading
before any tokens. Once ready, repeat the exact ordinary raw request.

All endpoints use the existing strict loopback Host, bearer, request bound,
media type, no CORS/pipelining and socket deadlines. The new control paths
reuse parser authority and framing rather than expanding other service
routes. Request bodies for load/unload must be exactly `{}`; the owner
chosen alias is fixed for the process. The existing bearer is a local
single-owner scope, not distinct admin/inference keys.

- GET /health: 200 only if ready, otherwise 503 with state.
- GET /props/status: authenticated liveness (a responding process), readiness,
  exact alias and expected digest plus nested actual lifecycle status;
  false readiness during transitions, pause, unload, drain and faults.
- GET /v1/models: one ready pinned alias or an empty list; the created
  value is service start time. Both new reads are side-effect-free and
  never renew TTL or wake a model.
- GET /altra/v1/lifecycle/status: actual lifecycle state, observed loaded
  model, exact digest, count of successful loads/releases, mapped bytes,
  reserved workspace and last released model mapping/reservation.
- GET /altra/v1/models and /altra/v1/capabilities: same state and currently
  loaded model list, single serial raw-only native inference contract.
- POST /altra/v1/lifecycle/load with `{}`: accepts load, idempotent while
  already ready. Mapping, identity, graph and actual startup smoke must
  succeed before ready. A scoped native worker accepts bounded status
  requests while foreground load executes; during loading, readiness is
  false and mapped/reservation bytes are unknown, never zero by inference.
- POST /altra/v1/generate with ordinary raw token IDs and max_tokens:
  optional exact launch alias in `model`; a different alias is refused
  404 before load/dispatch in any state. Omission preserves existing
  request and response semantics. One fresh KV/recurrent state per request. Loads remain resident until
  explicit unload or idle TTL. Cross-request token state is not shared.
- POST /altra/v1/lifecycle/unload with `{}`: accepts transition, then
  native linear mapping/compiled Program is closed and policy reservation
  retired. Status reports release only after successful close, and later
  explicit load or valid lazy generation can load the same pinned model.
  Actual OS RSS reclaimed is always unknown.
- Idle TTL: elapsed since successful load/generation; status polling,
  invalid/unauthorized requests do not keep model alive. TTL checked on
  accept and complete request framing. An active serial inference is not
  interrupted; TTL resumes at its successful completion. Polling
  continues unloaded until bounded idle/connection process exit.

Source mapping is checked against current scoped catalog reference and
retained descriptor identity. Source replacement closes/invalidate
mapping, and later load must reverify exact full approved digest and
startup smoke. No stale/substituted artifact executes.

Installation/release and other model families are not implied. Actual
native witness uses pinned Tiny and Qwen source builds, a disposable
stale-source replacement, exact A/B/A raw comparison, real HTTP loading
readiness, and Linux /proc/PID/maps inspection before and after release.
No claim about physical OS page residency, actual RSS reclaimed, parallel
inference, dynamic multi-model routing or broad model coverage.

For the additive drain/stop routes and optional exact restart SHA, see [catalog graceful drain](CATALOG-GRACEFUL-DRAIN.md) and the version 1.3.0 [OpenAPI contract](../openapi-catalog-v1.json).
For owner pause/resume and explicit zero-cache semantics, see [catalog admin controls](CATALOG-ADMIN-CONTROLS.md).


## Ordinary operator commands and safe configuration restart

The native loopback client accepts `ps`, `load`, `unload`, `pause`, `resume`,
`drain`, `stop`, and `cache-clear`, using the same explicit bearer as the
catalog service. Read-only `altra restart-plan PORT NEW_IDLE_TTL_MS` emits the
current state, pinned model alias/digest, current and proposed TTL and whether
restart is required. A plan never changes the process or saved profile.

For an actual TTL change, an operator explicitly drains, waits for `drained`,
stops the old process, then launches the same catalog and alias with the
previous trusted SHA and the new TTL. Check readiness and exact identity before
dispatching again. Drain lets current generation complete; stop cannot force
an active service to exit. No hidden restart, credential persistence, automatic
process supervision or remote administration. The prior CLI aliases remain
compatible. The new listener may choose an ephemeral port; callers must use the
newly observed endpoint. Other profile/settings changes are not silently
translated to running-server configuration.
