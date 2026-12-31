# Queue idle maintenance policy

The native authenticated local queue supports an optional explicit process environment setting:

`ALTRA_QUEUE_IDLE_POLL_MS=5|25|100` (default 25).

The setting affects the idle listener's absolute deadline for its kernel-blocking poll. A readable socket still wakes the poll immediately; it is not a delay added to every request. The next maintenance iteration (source identity, signal and expiry checks) may wait for up to the selected idle poll timeout, subject to kernel scheduling and bounded request processing. At 5ms maintenance is more frequent; at 100ms it is less frequent. This does not promise lower latency, watts, thermal load, or overall speed.

Applies to serial, multi-model and durable queue variants sharing the serial service loop, and the explicit Tiny dynamic queue's idle branch. Active serial intake still uses its existing 25ms boundary; active dynamic token-boundary intake still uses its existing 1ms limit. Authentication, request limits, admission/dispatch budgets, stale identity checks, default behaviour and the wire schema remain unchanged. Malformed values are refused before catalog access/model mapping. No OS-wide clock, frequency, fan, affinity or power-plan setting is written.

At normal clean shutdown stderr emits one `ALTRA queue idle-poll` JSON record with actual idle call/return counts and observed accumulated elapsed time; no-request returns may include a timeout or another unsuccessful intake, not necessarily a physical wakeup. Active token time isn't included; a request received during idle may contribute its bounded transport processing. No identifiers, bearer keys or prompts are recorded.

Independent native Linux witness: `python tests/verify_queue_poll_policy.py <exact-build> <pinned-tiny-gguf>`. This checks default and both endpoints with actual queue work, exact serialized generated IDs, owner isolation, malformed values and exact existing wire schemas. Cross-platform, battery energy and physical GPU qualification remain separate.
