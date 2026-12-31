# Explicit local two-profile router

```sh
altra serve-local-router /absolute/catalog story TINY_SHA assistant QWEN_SHA 0 250 10000
```

The launch verifies two distinct local pinned aliases and expected SHA-256 identities. Exactly the qualified TinyStories Q8_0 scalar and Qwen2.5-0.5B Q8_0 q8zen4 CPU profiles are supported. No network, arbitrary path, implicit alias, default model or fallback. This is a separate profile; existing fixed and 14-route catalog servers are unchanged.

Use the random 64-character lowercase-hex bearer, loopback and the announced port. POST `/altra/v1/router/select` with `{"alias":"story","sha256":"TINY_SHA"}`. The response acknowledges loading/switching; a later status confirms readiness. Selecting the already resident exact alias is idempotent. Stale or wrong target is rejected before retiring a valid current resident. If admission fails after the old model has been released, the new target is faulted and no previous model is implicitly substituted. Loading is synchronous at the boundary; callers can receive the switch acknowledgment immediately but subsequent requests wait until native admission finishes. This is not live concurrent load progress.

POST `/altra/v1/router/generate` with the exact selected `alias`, `sha256`, `input_ids` and `max_tokens`. The selected model's vocabulary cap, 64 input/16 output limits and 128 context apply. A different alias never triggers a switch. Each admitted request completes before a select/unload/stop is handled. The old model mapping and reservation are released before the new one is acquired. Status publishes the selected identity, actual mapping bytes, limits and load/release/dispatch counts. TTL releases the mapping; an explicit select is needed to wake it. `unload` and `stop` require exact empty JSON body bytes `{}`. Stop exits after release, not a forced eviction.

There is one resident slot and one serial inference request. Application queue depth is zero, transport accept backlog eight; per-accepted-request read deadline is five seconds, inference boundary deadline 30 seconds. No application-managed queue fairness/timeout, concurrent resident models, scheduling, cancellation or generalized multi-user ownership is claimed. See the exact [separate OpenAPI](../openapi-router-v1.json). C17-R2 remains PARTIAL until those requirements are actually implemented and qualified.
