# Native interactive terminal

```sh
altra interactive tiny ./stories15M-q8_0.gguf <exact-sha256> 16 exact
altra interactive qwen-chat ./Qwen2.5-0.5B-Instruct-Q8_0.gguf <exact-sha256> 8 q8zen4 --system 'Answer briefly' --history
altra interactive lfm-chat ./LFM2.5-2.6B-Q8_0.gguf <exact-sha256> 8 fast --system 'Answer briefly' --history
```

This dedicated command streams committed model tokens directly to stdout as
complete UTF-8 scalars; it never buffers a whole response to imitate streaming.
The shell writes prompts and status to stderr, supports terminal input or
redirected UTF-8 lines, and preserves ordinary `generate --interactive` and
SDK wire semantics. ASCII terminal controls (except tab and newline) and C1
controls are rendered as visible escapes; incomplete/invalid output fails
instead of producing invalid UTF-8 or terminal commands. A final `turn-complete`
receipt indicates a successfully completed turn. A nonzero exit means discard
incomplete output. Ctrl-C during generation performs synchronous cancellation
at a model token boundary and releases the per-turn mapping. Tiny and LFM exit 130; Qwen returns to its prompt, marks partial stdout incomplete and offers `:regenerate` in the same process. No partial history is committed.

- Tiny is raw text completion, not a chat-template emulation. Exact/fast choose
  existing native CPU scalar/SIMD arithmetic, not a new quality claim.
- Qwen2.5 uses the exact pinned Q8_0 model and the real incremental native CPU `q8zen4` graph, shared with the SSE route. Only its native plain-chat template is supported. It reports exact prompt tokens, total context use, first-token and full-turn elapsed nanoseconds (including admission/loading), and completion reason.
- Dense LFM chat uses the already-qualified exact typed template, with `system`,
  `user`, `assistant` roles. No arbitrary Jinja, model tool execution, or role
  interpretation of generated special tokens. Actual dense model quality and
  interactive runtime qualification are separate from Tiny acceptance.
- `:user TEXT` supplies a literal user line (including a leading colon via this
  form). `:system TEXT` sets the starting chat system prompt (empty resets to the native default) after `:reset`;
  Tiny refuses this because it has no qualified role template. `:assistant TEXT`
  explicitly edits the prior replayed chat assistant message when history is on.
- `:preset exact|fast` changes arithmetic for subsequent turns, `:regenerate`
  replays the previous prompt and the same pre-turn context using the selected
  preset, `:tokens N` edits the bounded output cap, `:status` reports requested model SHA/active settings, `:reset` clears replay state, `:help` and `:quit` are explicit. Qwen rejects exact/fast swaps rather than silently changing its pinned arithmetic.
- Default independent turns retain only the last user prompt for regenerate
  until process exit. `--history` explicitly enables ephemeral in-memory replay
  of exact Tiny input/output IDs or typed chat conversation roles. No disk history,
  shell evaluation, network fallback, or hidden service. Regeneration replaces
  rather than duplicates the last turn. Context is bounded to 128 tokens;
  no silent truncation, automatic continuation, or family fallback. The shell
  accepts a maximum of 4 KiB per user line, 1 KiB system/edited assistant text,
  and up to 64 generated tokens per Tiny/LFM turn. Qwen is explicitly limited to 64 rendered input tokens and 16 generated tokens within its 128-token state. SHA-256 must match the exact retained model
  mapping on every generation; changed source is refused.

`tests/verify_interactive.py` exercises actual Tiny redirected streams, native
PTY UTF-8 input and output, opt-in history/reset/regenerate, old generation
pipe parity, exact digest refusal and cancellation after incremental output.
Optional `--lfm` additionally exercises real typed system/user generation on
the exact official dense model and remains independently qualified.

`tests/verify_qwen_playground.py` exercises the exact Qwen artifact through a real controlling PTY, actual streaming, Ctrl-C and in-process regeneration with changed token cap, exact discrete CLI text parity, model digest/context/role refusal, and absence of disk history. No quality, model-family or device claims beyond this witness.
