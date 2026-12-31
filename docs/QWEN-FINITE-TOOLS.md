# Explicit finite native Qwen tool calls

Scoped to the already qualified official Qwen2.5-0.5B-Instruct Q8 GGUF and
its exact tokenizer/template identity. Existing unbounded `qwen-tool-prepare`
and strict nonexecuting `qwen-tool-validate` behavior is unchanged; malformed
unconstrained model output is never repaired. New APIs are deliberately
named separately and do not claim general tool or generic OpenAI/Anthropic
service support.

`qwen-tool-constrained MODEL MODEL_SHA REQUEST.json CONTEXT q8zen4` accepts a
strict typed request containing ordinary alternating system/user/assistant
messages, at most four named tools, and explicit `tool_choice: "required"`
(or an exact named choice). `auto` and `none` are refused because this route
requires a single call, not an automatic tool decision. Each function declares
`name`, `description`, `parameters` with the finite closed-object JSON Schema
subset in [STRUCTURED-GRAMMAR.md](STRUCTURED-GRAMMAR.md). All finite argument
assignments are enumerated, with at most 128 complete tool alternatives;
unknown/duplicate/unbounded fields, oversized grammar, unsupported control
literals, and invalid context are refused, never clipped. The exact supplied
validated schema text is embedded in the pinned tool declaration branch;
no arbitrary Jinja or generic template compatibility is claimed.

The actual mapped model is bound to its exact official SHA, and each permitted
canonical `{"name":...,"arguments":...}` body is independently round-tripped
through the exact Qwen BPE tokenizer. Its legal token sequence is
`<tool_call>` + ordinary BPE `\n` + JSON + `\n` + `</tool_call>` + `<|im_end|>`.
Each actual native step masks all tokens outside the remaining finite token
trie; real model logits select the legal argmax, lowest token ID on a tie.
There is no fake output, JSON repair or automatic selection of a branch. The initial config reports the actual prompt ID count and its canonical token-array SHA-256. Each
JSONL token event contains the actual generated ID, decoded bytes in hex, and
actual logits of all legal token choices. Only a terminal exact replay with
an independently decoded canonical body produces a `tool_call_complete`
receipt. A nonzero exit or absent terminal receipt means discard partial
output. Max context ≤1024, finite call sequence ≤96 tokens, safe-boundary
180-second deadline. Mode is explicit scalar/fast/q8a/q8zen4 CPU.

A unique call ID uses a fresh 128-bit native random nonce plus domain-separated
SHA-256 of the exact request, model and actual JSON body. Save only the final
receipt JSONL line and compute its SHA-256. Never assume its execution: the
engine never invokes a tool or contacts an external service.

`qwen-tool-result MODEL MODEL_SHA REQUEST.json CALL_RECEIPT.json RECEIPT_SHA CLIENT_RESULT.json CONTEXT q8zen4 STEPS`
validates the exact canonical receipt, request, body, generated token sequence
and call-ID derivation. The explicit client result is one bounded JSON value
and may not inject Qwen/XML control delimiters. The pinned template's single
`user`/`<tool_response>` role is appended after the exact generated assistant
call and EOS, with a new assistant prefix. The real model then generates
1–8 ordinary continuation tokens; unsupported generated control tokens
refuse instead of repairing or invoking additional tools. The receipt binds
call ID, request/body/model hashes and exact supplied result SHA-256 to that
actual native continuation and exact replayed tool-result prompt ID count/hash. Receipt hashes provide integrity, not an external
signature or proof of client tool execution. No persistent replay registry,
parallel calls, multiple ordered tool results, autonomous execution, retry
state, broader role/media support or service protocol parity is claimed.

`tests/verify_finite_qwen_tools.py` independently enumerates actual declared
schema alternatives, obtains exact native BPE tokenization, checks every
committed legal-token set and actual argmax, validates the emitted JSON body,
checks random unique IDs for repeated calls and actual client-result role
continuation, and rejects unbounded/unauthorized request and tampered identity
cases. It needs an already available exact official Qwen GGUF and downloads
nothing. If the real model/time budget cannot complete, no success is claimed.
