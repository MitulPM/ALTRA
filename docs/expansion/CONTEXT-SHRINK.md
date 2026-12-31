# Explicit context rebuild under pressure

`private-session-shrink <prior> <revision-SHA> <new> <model> <model-SHA> <context> <steps> <keep-prefix> <host-ceiling-bytes>`
supports exact Tiny private token history. From the observed host upper
bound and caller-imposed conservative total memory ceiling, it chooses the
largest requested capacity fitting the actual native workspace geometry.
The caller explicitly allows dropping the middle, retaining the chosen
prefix and newest tail; over-budget, stale, no-op, and impossible keep
requests refuse. It re-prefills the retained tokens in a genuinely smaller
fresh runtime (zero KV reuse), publishes a new exact owner/build/hardware/
model-bound immutable history and preserves the original revision. Result
discloses every retained token and removed count. The old revision is
still independently resumable. No default background mutation or persistence.
This is not an architecture-native sliding-window or in-place KV shift;
other architectures and full paged-state checkpoint compatibility remain
separate qualifications.
