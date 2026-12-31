# Native prompt inspection and admission

`altra prompt-inspect <model> <context> <max-output-tokens> <mode> ...` exposes
the exact native rendering and token sequence without mapping model weights
or admitting a generation. It uses the existing exact qualified tokenizer
and template implementations, not a generic template evaluator.

```sh
altra prompt-inspect /path/to/model.gguf 128 8 raw 'Hello'
altra prompt-inspect /path/to/model.gguf 128 8 raw-ids 1 9038
altra prompt-inspect /path/to/model.gguf 128 8 chat system 'Be concise.' user 'Hello'
altra prompt-inspect /path/to/model.gguf 128 0 chat-complete user 'Hello'
```

- **raw** takes one text prompt, applies only the model's literal tokenizer
  and inherent special-token policy, no chat template.
- **raw-ids** takes explicit decimal IDs and performs no text rendering,
  no template or implicit token insertion. Ordinary `generate --ids ...`
  is the corresponding native raw completion mode; `generate --prompt ...`
  uses raw text, not chat.
- **chat** uses the exact qualified plain template with an assistant
  generation suffix, and **chat-complete** renders a history without suffix.
  Current templates: LFM2.5, Qwen2.5 and SmolLM. TinyStories has no qualified
  chat template; Qwen3 text/template and MoE ordinary CLI remain unsupported.

The JSON includes rendered text (null for raw IDs), exact token IDs/count,
template/header SHA, vocabulary/model context, requested capacity/output
budget and `fits_token_budget`. It is an *explicit content-bearing inspection*
command: callers should treat its stdout like their original prompt.
Ordinary text (quotes, backslashes, newline, Unicode) is preserved by the
qualified renderer and is JSON-escaped for transport. Reserved control token
literals, template delimiters and unsupported roles or content are refused,
not silently rewritten or inserted. A valid but oversized prompt is returned
untruncated with `fits_token_budget:false`; invalid input returns nonzero
without partial render. No silent truncation, template override or fallback.

The inspection budget follows ordinary strict raw/chat requested context
(`prompt_tokens + max_output_tokens <= context`). Legacy Tiny/LFM fixed
128-position text entry points preserve their original final sampled token
rule: the final output need not be fed back, so prompt plus requested output
may total 129. The multi-turn LFM path reserves its actual bounded
context; Qwen/Smol chat use explicit context. Their generation commands
perform the same qualified prompt preparation before model mapping and
refuse over-budget or injected control text; the exact header digest is
checked again against the retained mapping before using the prepared IDs.
Existing full graph, model-digest and output-control checks still govern
inference. The legacy LFM/Tiny tokenize commands now avoid mapping weights.

Model path, actual model/tokenizer compatibility and context approval do
not imply memory fit, real backend qualification or runtime success.
A valid inspection explicitly reports `payload_mapped:false`,
`runtime_validated:false`, and `generation_admitted:false`.
The bounded header probe may read prefix bytes adjacent to the header,
not a complete weight payload. Rendering and actual generation are separate.

Reproduce using the installed native binary and locally verified official
models (no download):

```sh
python3 tests/verify_prompt_inspection.py --altra /path/to/altra \
  --tiny /path/to/tiny.gguf --qwen /path/to/qwen.gguf \
  --lfm /path/to/lfm.gguf --smol /path/to/smol.gguf
```

Any subset may be supplied. `--generate-real` additionally exercises a
short actual successful chat for each supplied qualified chat model.
Existing comparator tests remain independent of this interface check.
