# Explicit native Q8 SoA runtime row cache (scoped)

The exact official TinyStories Q8_0 model only (`2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`), Linux native CPU scalar, rank-two Q8_0 tensor rows 1–512, width 32–768 divisible by 32. This is not automatically selected by `generate`, a whole-model optimization, a speed claim, or a GPU/requantization cache. The runtime row operation consumes the actual cached bytes.

Commands (absolute paths, caller-selected digests):

```
altra q8-repack-init NEW_PRIVATE_DIR
altra q8-repack-create DIR TINY MODEL_SHA TENSOR FIRST_ROW ROWS
altra q8-repack-run DIR TINY MODEL_SHA TENSOR FIRST_ROW ROWS ACTIVATION_F32 SHA
altra q8-repack-evict DIR KEY_SHA EXACT_CACHE_FILE_SHA
```

The immediate parent of a new cache must be owner-private. The marked cache has ≤16 entries, each ≤1 MiB, no implicit eviction or overwrite. A nonblocking private mutation lock serializes cooperating ALTRA create/read/evict calls, including capacity admission; a busy cache refuses without fallback. A key hashes a canonical record binding full retained model SHA, exact source tensor, geometry/offset/range and source packed row SHA, Q8_0 type, backend/scalar accumulation order, native architecture, exact observed ISA-flags digest and hardware/affinity identity, pinned BLOOD series and actual running executable SHA read through `/proc/self/exe`. Any incompatible key or absent entry refuses; no automatic fallback/repack. No model path, activation or prompt is persisted.

The v1 payload is lossless: two little-endian FP16 scale bytes per row-major block in a separate scale plane, followed by 32 original signed Q8 bytes per block in one contiguous payload plane. Size equals the source packed rows; no fully dequantized values or extra weight quantization. Cache record is `ALTRA-Q8-SOA-1\n`, canonical key JSON line, payload SHA-256 line, then raw planes. Native create atomically publishes a stable fsynced, independently read-back file with no replacement. Reader checks private marked directory, exact expected key, payload checksum **and** every original scale/Q8 payload byte from the verified retained model snapshot (even a recomputed tampered payload hash refuses). Creation/reuse therefore includes source integrity work; no cold/warm latency or whole-model throughput gain claimed.

Run takes caller-selected exact little-endian finite FP32 activation vector (exact tensor width), not stored in cache. Native SoA scalar matvec reads scale and payload planes directly and uses the same signed block dot/accumulation order as ordinary packed-row matvec. It returns actual results and bitwise reference comparison; any failure refuses. Independent test computes scalar FP32 blocks from the source file without the native cache. Cache eviction is a separate explicit digest-bound logical unlink of one selected cache filename inside marked owner-private dir, with path/identity recheck and directory fsync. No secure erase, arbitrary path deletion, adversarial external owner-writer safety, or cross-platform cache guarantee. Cache file may contain model-derived packed weights; private local use only, not package or redistribute.
