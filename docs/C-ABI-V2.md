# ALTRA development C ABI v2 (Linux x86-64 only)

This is a separate source-built development library, **not** an expansion or replacement of the stable v1 row-codec ABI. Use `scripts/build-c-abi-v2-linux.sh <new-output-directory>` with the pinned BLOOD compiler (no network). The generated `include/altra_abi_v2.h` is its exact header. No model weights are packaged. Neither macOS nor Windows v2 is qualified; the existing v1 export and platform gates remain unchanged. Never mix v1 and v2 handles/runtime functions.

Only the exact 26,671,328-byte Stories15M Q8_0 GGUF reference artifact (SHA256 `2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`) is admitted. Model open checks the full digest and retains a private owned byte snapshot, parsed native header, and tokenizer. Nothing is downloaded, memory-mapped, or fetched automatically. This is an intentional bounded CPU embedding reference, not general model admission.

## Lifecycle and errors

1. Enter the calling thread with `altra_v2_thread_enter`. Same-thread only until all handles are closed; `altra_v2_thread_leave` is then required. Parallel threads may operate independently with their own handles. The compiler's typed thread-pinned `std.hot` boxes give opaque generation-sensitive IDs, not C pointers. Wrong-type, stale, or foreign-thread handles are refused. No caller may convert IDs into addresses or share a context between threads. 
2. `altra_model_open_v2(bytes, size, &model)` creates the private snapshot; input can be released after success. Caller must uphold the generated header's immutability/exclusivity contract. Output handle changes only on success.
3. `altra_context_open_v2(model, &config, &context)` creates independent state and a single greedy sequence. Config's size is 16 bytes, version 0x20000, max_context 1–128, arithmetic 0 (scalar) or 1 (F32 SIMD). Invalid or unsupported configuration is refused. Config is immutable during call.
4. `altra_generate_v2(context, prompt_ids, prompt_count, n, output, output_capacity, &generated_count)` consumes a bounded prompt batch, then generates up to n greedy tokens. Must start with at least one prompt ID; later calls may use zero input IDs and continue from stored logits. n is 1–128; output capacity must be at least n. Every generated token, including EOS, is committed to context state. EOS stops that call; a caller may explicitly reset and begin a new sequence. Position reports consumed prompt plus generated tokens. Capacity checks are conservative (including requested output length), and context mutation/output/count commit only on success. Independent contexts have separate state, shared model handle. No batching across sequences.
5. `altra_context_reset_v2` clears KV/logit sequence state. Close contexts with `altra_context_close_v2`; close model with `altra_model_close_v2`. Closing model while contexts exist invalidates their generation/reset, but contexts can still be explicitly closed. Closing twice returns stale. Handles are thread-pinned; callers must close before thread leave. Retaining a context never extends model lifetime.
6. `altra_token_count_v2` / `altra_tokenize_v2` use exact Tiny tokenizer; bos=0 or 1. Text UTF-8, maximum 1024 bytes; max output 128 IDs. `altra_detokenize_v2` returns raw bytes, max output capacity 16 KiB, strips Tiny control tokens, retains native SentencePiece leading spaces and may return non-UTF-8 byte fragments. No NUL terminator is added. All outputs caller-owned, caller-freed. No exported library-owned allocation.

| Code | Meaning |
|--:|--|
| 0 | Compiler/runtime trap; consult same-thread trap code and message immediately. |
| 1 | Success |
| 2 | Shape/version mismatch |
| 3 | Unsupported artifact or arithmetic |
| 4 | Invalid input/token/UTF-8 |
| 5 | Declared bound or context limit exceeded |
| 6 | Invalid/stale/wrong-type/wrong-thread or inaccessible handle |
| 7 | Native compute failure |
| 8 | Output capacity too small |
| 9 | Box allocation refused |

No promise of arbitrary OOM recovery or process survival on invalid foreign pointers. Valid callers must provide disjoint, valid memory per generated header. Context generation stages KV/outputs before committing; the v2 proof checks refusal, old handle identity, input snapshot ownership, independent contexts, same-thread recovery and token parity.

## Independent sequence and sampler lifecycle (additive v2)

All eleven original application exports and five prefixed runtime hooks remain; twelve new application exports are additive (23 application exports total). Version remains 0x20000; `altra_capabilities_v2` reports bit mask 31: bit 0 model/context, bit 1 token encode/decode, bit 2 sequence/sampler, bit 3 synchronous caller-pulled streaming and between-call cancel, bit 4 config introspection. No unsupported capability bit is set.

- `altra_sequence_open_v2(model, &config, &sequence)` uses the exact same 16-byte ContextConfig and owns independent KV, logits and token history. It does not borrow a context handle or share context state. `altra_sequence_position_v2` and `altra_sequence_config_v2` inspect state/config; `altra_sequence_close_v2` frees it. Closing the model invalidates generation and reset, but does not prevent explicit sequence close. Two sequences may share the same model on one thread, but can be interleaved without mixing KV.
- `altra_sampler_open_v2(&config, &sampler)` creates an independent native seed/RNG and config (64 bytes, version 0x20000, reserved=0). Supported fields: seed, temperature, top_k, top_p, min_p, repetition_penalty, repeat_last_n (0–128). The native sampler rejects invalid or nonfinite values. Greedy defaults are temperature=0, top_k=0, top_p=1, min_p=0, repetition_penalty=1, repeat_last_n=64. `altra_sampler_config_v2` reads the original config, not mutable RNG state; `altra_sampler_reset_v2` restores the original seed; close frees sampler state. Independent samplers are recommended for independent sequences; deliberately reusing one sampler shares its random stream, not token history.
- `altra_sequence_generate_v2(sequence, sampler, prompt, prompt_len, n, output, capacity, &count)` runs actual Tiny reference graph and native sampling. Same prompt/capacity/128-context bounds as old greedy context API. Sequence KV/history and sampler random stream commit only after a successful graph transaction. Invalid IDs, stale/foreign handles and insufficient output buffer leave both unchanged. Every sampled token including EOS is consumed. The C and ctypes witnesses compare seeded output to the native CLI directly.
- To pull-stream, use `n=1`: each call returns a committed token before any next-token computation. A caller deciding to stop can call `altra_sequence_cancel_v2` between calls. Subsequent valid generation requests return **10 (cancelled)** without changing output, count, position or RNG. Cancel is idempotent; `altra_sequence_reset_v2` clears KV/history/cancelled but does not reset a sampler (call sampler reset explicitly). This is synchronous, caller-controlled cancellation at token boundaries, NOT an asynchronous interrupt or native foreign-language callback.
- Config introspection requires the caller initialize size and version before calling; invalid size/version leaves config unchanged. As with v1 and the earlier v2 functions, foreign pointers must be valid, immutable/exclusive and disjoint. Handle operations are thread-pinned, and all handles must be closed before thread leave.

**Acceptance limits:** not full C18-R1/R4. No asynchronous cancellation, external callbacks (the pinned compiler exposes untyped indirect addresses rather than a typed callback argument), cross-sequence batches, embeddings, chat rendering, arbitrary model support, ABI portability promise for v2 before qualification, or public binary release.
