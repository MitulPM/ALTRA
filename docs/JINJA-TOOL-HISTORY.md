# Exact Qwen2 tool-history metadata Jinja

The existing `qwen-tool-template-replay` command retains actual generated
call bytes, validated batch identities, exact ordered client results, and
original native replay token IDs. The separate opt-in `qwen-tool-template-jinja` command returns supplemental
`metadata_jinja_rendered` plus `metadata_jinja_token_ids` now evaluates the
actual pinned Qwen2 metadata template for that same validated history.
This typed evaluator executes the tool declaration loop, nested function
call loop, pinned set alias and adjacent tool-result grouping. Its bounded
ASCII JSON serializer sorts keys and applies the Jinja HTML-safe escapes
for canonical `tojson`. Unsupported JSON forms refuse the explicit canonical command rather than
a false match; the legacy raw command and its exact JSON field inventory remain unchanged; ordinary message text can remain Unicode. The canonical view
does not replace the original emitted IDs and is never used to execute a
tool or silently change a live generation prompt.

An explicit `template-render ... metadata - - prefix ... assistant TEXT`
mode for pinned Qwen2 and SmolLM removes exactly the final ChatML
end-of-message delimiter from the validated completed history. This is
render-only, not a claim that generation from the resulting prefix is
supported by an existing inference or HTTP profile. Empty final assistant
text, non-assistant endings, variant overrides, unsupported roles and
reserved control tokens refuse. Existing generate/complete modes retain
their semantics.

Independent exact qualification:
- `PYTHONPATH=<offline Jinja2 target> python tests/verify_template_replay.py <altra> <llama-server> <qwen.gguf> --jinja-oracle`
  runs actual native two-call inference, actual ordered results and exact
  original replay. The canonical metadata rendering must be byte-exact to
  Python Jinja and token-exact to the separate pinned llama.cpp tokenizer.
- `PYTHONPATH=<offline Jinja2 target> python tests/verify_assistant_prefix.py <altra> <qwen.gguf> <smol.gguf>`
  compares the two exact metadata histories and expected open assistant
  prefix against independent Jinja, including Unicode and multiline text.

These are specific Qwen2 tool history and Qwen2/Smol prefix contracts.
Developer role and heterogeneous media blocks remain unsupported; no general
tool schema, general Jinja, new logical role or cross-model tool behavior is
claimed.
