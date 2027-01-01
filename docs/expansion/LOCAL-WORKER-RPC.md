# Exact local worker-pair RPC

This optional Linux native service owns a single bounded pair of disposable children. It is not a remote pool, cloud provider, distributed model scheduler or public server.

    ALTRA_HTTP_TOKEN=<random 64-lowercase-hex secret> altra serve-local-worker-pair /absolute/model.gguf <exact Tiny SHA> <exact ALTRA executable SHA> 1073741824 0 32

The startup path, file metadata, full model SHA, actual executable SHA, RAM cap and maximum connection count are invariant. Startup requires both complete conservative worker fits. It refuses wrong model/build, unsupported host, low reservation, invalid port/connection limit or missing bearer. The listener binds IPv4 loopback only. Every endpoint uses the existing strict local HTTP parser with mandatory bearer and local Host header, no cross-origin or streaming interface.

- GET /health: authenticated readiness and active/available pair slot; zero queued pairs.
- POST /altra/v1/generate: dedicated service accepts this exact bounded object:

    {"model_sha256":"<same pinned digest>","build_sha256":"<same pinned executable digest>","prompts":[[1,9038,2501],[1,263,931,29892]],"steps":8,"deadline_ms":30000,"cancel_after_spawn_ms":0}

Each prompt has 1–8 raw IDs, each within the pinned Tiny vocabulary; output 1–8 tokens each; absolute request deadline 1–30,000 ms and optional cancellation clock starts after the second owned child spawn. Active client disconnect, extra pipelined bytes and half-close signal cancellation to the owned worker-pair supervisor, which polls its captured pipe waits at no more than 20 ms intervals and aborts/reaps its owned children. The separate active intake authenticates every new request, returns 429 to additional generation requests and reports busy health; no work is queued. Active overload reads have an absolute 150 ms bound and writes 30 ms bound, both capped by the active deadline, so a trickling second client cannot extend an active request by the ordinary five-second HTTP read/write budgets. On shutdown, the root signal watcher is checked before publication; current evaluation is bounded by its deadline. No worker token results are published unless both children complete, build/model remain exact, deadline has not expired and active client remains valid.

An error never includes partial token output, arbitrary subprocess errors, private path or bearer. Timed or canceled pair failures remain generic where the exact cause is indeterminate. Successful worker outputs are compared against ordinary exact scalar CLI results. Hosted qualification must independently observe both actual owned children concurrently, active timer and disconnect cancellation, reaping, authenticated overload/refusal, stale equal-byte inode replacement and recovery, loopback bind, and the connection cap. A local hidden kernel process observer remains explicitly held, even when HTTP behavior passes.

Actual S87 integrated local [receipt](../evidence/local-worker-rpc-s87-local.json) confirms loopback bind, authenticated 429 overlap handling, exact two 8-ID native completions, active timer/deadline/refusal, peer disconnect/recovery, slow trickle timeout153.43ms, stale inode refusal, connection cap and unchanged model/build. Procfs child identities remained hidden, so independent process overlap and reaping still require hosted verification.
