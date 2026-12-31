# Explicit owner drain, clean stop and exact restart (C17-R6 partial)

Only the separate native `serve-local-catalog` listener exposes these
controls. Existing fixed and OpenAI HTTP servers remain unchanged. The
bearer remains the explicitly configured local single-owner scope; all
requests use strict loopback authentication and framing. The owner
chooses a pinned active catalog alias; HTTP cannot supply a model path,
new credentials, or new model identity.

- POST /altra/v1/lifecycle/drain with exactly `{}` latches drain for the
  process. It cannot be resumed or cleared by a later request. The
  ordinary serial resident path finishes an already accepted inference;
  drain acceptance occurs after that bounded request completes. No
  generation dispatch can occur after the server accepts drain. Other
  requests queued ahead of the drain are not promised cancellation.
- If the owner drains during actual startup mapping or compilation, the
  native loading status worker accepts and latches drain; new inference
  and load controls refuse immediately. Foreground startup validation
  and smoke may finish; mapping/program is closed and reservation retired
  before reporting drained, with no user inference dispatch.
- GET /altra/v1/lifecycle/status distinguishes ready, draining, drained,
  and stopping. During the transition mapping/reservation are unknown,
  and only confirmed close reports zero and the released accounting.
  `generation_dispatches` counts resident raw request handler entries,
  not kernel operations; it never increments once drain is accepted.
  Health and generate/load return 503 while draining/drained. An owner
  can inspect exact released mapping/reservation and dispatch count; no
  OS RSS reclaim claim. Repeated drain is idempotent.
- POST /altra/v1/lifecycle/stop with exactly `{}` is refused unless
  drained. It returns stopping only after confirmed release, then closes
  the listener and exits normally. The finite connection budget and
  bounded idle boundary also stop a drained process without reloading.
  Normal OS signals are not this graceful owner protocol; use drain/stop
  for this verified path.

Status publishes existing bounded CPU request settings (64 prompt IDs,
16 new tokens, context 128, one serial dispatch and 30-second inference
boundary deadline), actual admitted mapping and workspace reservation,
and a non-accepting overload/readiness status. These are not scheduler
queue-depth measurements, full multi-device quotas or kernel preemption.

## Exact restart

Use the expected SHA observed in the prior authenticated status or trusted
catalog. This optional explicit launch identity is checked before opening
the listener:

```sh
altra serve-local-catalog /private/catalog tiny 0 250 1500 startup EXPECTED_MODEL_SHA
```

A mismatched expected digest refuses immediately, and runtime loading
must still verify exact full model digest and startup smoke. Restart
starts a fresh raw request service with no saved credentials, prompts,
token history, session KV or user state. This route has always used fresh
raw-request state; a caller can explicitly replay an intended input and
verify exact output, not recover hidden history. A faulted startup can
recover when the same pinned compatible artifact is restored by its
owner; retrying load repeats validation and no alternate artifact is
selected. No catalog file is changed by drain, stop or restart.

Independent actual native test:
```sh
python3 tests/verify_catalog_drain.py /absolute/altra /absolute/stories15M-q8_0.gguf /absolute/qwen2.5-0.5b-instruct-q8_0.gguf
```

The strict frozen bundle remains partial: full per-device/multi-model
budgets and scheduling, general persistent session recovery, and
graceful signal handling are not established. The verified narrower
owner-initiated shutdown/restart path does not imply those features.
