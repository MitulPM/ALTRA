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

**Acceptance limits:** not full C18-R1/R4. No asynchronous cancellation, external callbacks, sampler variants, independently managed sequence handles, cross-sequence batches, embeddings, chat rendering, arbitrary model support, ABI compatibility promise for v2 before qualification, or public binary release.
