# Native interactive terminal

```sh
altra interactive tiny ./stories15M-q8_0.gguf <exact-sha256> 16 exact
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
at a model token boundary, releases mapping and exits 130; no context is committed.

- Tiny is raw text completion, not a chat-template emulation. Exact/fast choose
  existing native CPU scalar/SIMD arithmetic, not a new quality claim.
- Dense LFM chat uses the already-qualified exact typed template, with `system`,
  `user`, `assistant` roles. No arbitrary Jinja, model tool execution, or role
  interpretation of generated special tokens. Actual dense model quality and
  interactive runtime qualification are separate from Tiny acceptance.
- `:user TEXT` supplies a literal user line (including a leading colon via this
  form). `:system TEXT` sets the starting LFM system prompt after `:reset`;
  Tiny refuses this because it has no qualified role template. `:assistant TEXT`
  explicitly edits the prior replayed LFM assistant message when history is on.
- `:preset exact|fast` changes arithmetic for subsequent turns, `:regenerate`
  replays the previous prompt and the same pre-turn context using the selected
  preset, `:reset` clears replay state, `:help` and `:quit` are explicit.
- Default independent turns retain only the last user prompt for regenerate
  until process exit. `--history` explicitly enables ephemeral in-memory replay
  of exact Tiny input/output IDs or typed LFM conversation roles. No disk history,
  shell evaluation, network fallback, or hidden service. Regeneration replaces
  rather than duplicates the last turn. Context is bounded to 128 tokens;
  no silent truncation, automatic continuation, or family fallback. The shell
  accepts a maximum of 4 KiB per user line, 1 KiB system/edited assistant text,
  and 64 generated tokens per turn. SHA-256 must match the exact retained model
  mapping on every generation; changed source is refused.

`tests/verify_interactive.py` exercises actual Tiny redirected streams, native
PTY UTF-8 input and output, opt-in history/reset/regenerate, old generation
pipe parity, exact digest refusal and cancellation after incremental output.
Optional `--lfm` additionally exercises real typed system/user generation on
the exact official dense model and remains independently qualified.
