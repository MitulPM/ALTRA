# Explicit CPU expert controls (C12-R4 partial)

The pinned official LFM2-8B-A1B Q8_0 path uses verified bounded positional
reads, not whole-model mmap. Its existing cache mode accepts explicit flags
before `--ids`. Defaults for legacy mode syntax remain unchanged.

- Cache 0 (requires prefetch 0), or 4–256 MiB; prefetch 0/1. CPU share must
  be 100%; VRAM must be zero; fit true; load-mode read; placement fixed;
  overlap false; fallback cpu or refuse. No implicit GPU/device selection.
- The explicit RAM cap is the minimum of the independently observed host
  availability and owner cap. At least 512 MiB + cache ceiling is required
  before content verification. This is conservative admission, not a
  measured RSS limit. A cache-disabled run performs direct verified reads,
  avoiding optional first-demand copy calibration.
- stderr reports requested/effective cache ceiling, availability, placement,
  and measured resident bytes, cache/direct reads, prefetch admissions and
  bytes. Raw emitted IDs remain stdout-only. Actual output guards reject
  over-ceiling resident bytes, disabled-prediction activity and device
  execution. Positive predictive admissions depend on measured savings and
  routes and can be zero; no fabricated hits or speed claim.

The independent hosted witness reuses the original official checkpoint and
pinned toolchain already used by MoE qualification. It checks bytes/SHA
before and after, three explicit configurations and exact emitted-token
parity; 15 malformed/incompatible controls must fail before model access.
No full-model artifact is downloaded locally. Until observed hosted proof,
this is source implementation only. Physical GPU share/overlap, positive
full-model mlock, and wider model/OS combinations remain held even after the
scoped CPU witness passes.
