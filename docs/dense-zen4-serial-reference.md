# Matched-serial raw dense reference (independent C API)

The prior frozen batched llama.cpp API comparator (physical ubatch=32) remains unchanged and its predeclared held-out gate remains failed. It tests different arithmetic from the engine's explicit one-token-at-a-time CPU policy. This additional diagnostic is a separate comparator condition, not a new threshold or reinterpretation of that gate.

Use the exact official b13368 llama.cpp runtime and matching headers from the pinned release, CPU zen4 backend, no GPU, 128 context, single worker, physical ubatch=1, F32 K/V and flash attention disabled. The test-only C consumer obtains raw F32 logits directly from llama_get_logits, rather than approximate JSON log-probabilities; it also observes two actual greedy IDs and canonical per-layer activation digests. The Python comparison requires **all raw F32 bytes identical and the two greedy IDs identical** on each predeclared held-out prompt. There is no numerical tolerance in the matched-serial gate. Preserve the original batch32 result in the same report.

Compile tests/reference/lfm_serial_raw.c with the exact release headers: llama.h from include/, and ggml.h, ggml-cpu.h, ggml-backend.h, ggml-opt.h, ggml-alloc.h, gguf.h from ggml/include/. Link the exact official libllama, libggml and libggml-base shared libraries and OpenSSL libcrypto (test consumer only). No runtime ALTRA dependency is introduced. The C test writes raw comparator logits and hashes into disposable requested paths, never alters the model.

Then run: python tests/verify_dense_zen4_serial_raw.py C_TEST_BINARY LLAMA_SERVER DENSE_MODEL ORIGINAL_HELD_OUT_CACHE NATIVE_HELD_OUT_REPORT NEW_REPORT

The source and executable identities of the independent runtime are checked through the same pinned comparator manifest. The exact model digest and native report cache digest are verified. This evidence supports arithmetic equivalence for the tested matched serial condition, not full batch compatibility, cross-platform performance, broad model quality or a default switch.
