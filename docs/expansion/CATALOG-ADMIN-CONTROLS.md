# Catalog admin controls (v1.2.0)

The authenticated loopback catalog profile now exposes its original nine routes plus three controls: `POST /altra/v1/lifecycle/pause`, `/resume`, and `/cache-clear`. Each requires the existing bearer, strict loopback Host/framing and exact two-byte JSON body `{}`. There is no arbitrary model path, runtime download or force switch.

- Pause is serialized after any already-admitted bounded generation; it does not cancel that request. Admission closes once pause is acknowledged. Status `paused` reports actual retained mapping/workspace bytes and empty available-model list; health is 503, generation and ordinary load refuse without incrementing dispatch count.
- Resume within the pause TTL changes admission back to ready without releasing/reacquiring the mapping. Pause starts one TTL period; repeat pause, status and cache-clear do not extend it. When TTL expires, or owner unloads while paused, the engine releases the real mapping and enters `paused-unloaded`. Only explicit resume wakes it. Ordinary non-paused TTL unload continues to wake via an explicit load or eligible generation attempt (the first such generation returns 503 loading, never queued).
- Loading cannot be paused/resumed mid-transition; these controls refuse while loading and can be retried at a stable boundary. Drain retains priority and is irreversible; no pause or resume can undo it.
- `cache-clear` is an explicit no-persistent-cache result with zero entries and bytes cleared, because this raw-input catalog profile never retains cross-request KV/cache state. It does not pretend to evict tokens or unmap weights. Loading/drained calls refuse. Separate private session files are not silently deleted.
- Idle sleep/wake here means model mapping/reservation lifetime, **not physical GPU sleep or an OS process suspend**. The process remains bounded by its existing connection and inactivity limits. No force eviction exists.

See the exact version 1.2.0 [OpenAPI contract](../openapi-catalog-v1.json). Existing fixed-model and metadata-only services keep their separate unchanged contracts.
