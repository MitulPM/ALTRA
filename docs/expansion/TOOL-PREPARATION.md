# Tool-call preparation and strict refusal (development; no execution)

The exact pinned Qwen2.5 and LFM2.5 GGUFs contain genuine model-native
tool branches. Qwen's verified tokenizer template SHA
`d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4`
uses XML-like tool call delimiters with JSON name/arguments; exact
delimiter tokens 151657/151658 are model-native. LFM2.5 template SHA
`ea663864491de7ade391839479860ca95541f892f72665c73251fbd4643b1bef`
uses a Pythonic list between tool_call_start/end (124905/124906).

Sources: [Qwen exact model template](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct?chat_template=default),
[Qwen function calling docs](https://qwen.readthedocs.io/en/v2.5/framework/function_call.html)
and [Liquid AI model card](https://huggingface.co/LiquidAI/LFM2.5-2.6B).

Actual qualification: four native Qwen probes with real calculator-like
declarations rendered by the pinned independent llama.cpp comparator
generated native delimiters and correct-looking calculator fields BUT
malformed doubled JSON braces in all four, even with explicit strict
instructions and additionalProperties:false. The template exemplar itself
contains these doubled braces. ALTRA must not silently repair the output,
invent a call, or execute it. The LFM branch was independently rendered,
but no strict native tool-call generation has been qualified. See
[actual negative receipt](../evidence/sprint-34-tool-native-negative.json).

## Explicit metadata and preparation CLI

`altra tool-capabilities model.gguf` reports template fingerprint,
recognized native format, metadata-only preparation and qualification.
It does not read or verify the full weight payload. Unknown formats
report unsupported. No model or tool is dispatched.

`altra qwen-tool-prepare exact-qwen.gguf request.json` accepts:
- ordinary alternating system/user/assistant text via the existing strict
  message parser; final user; no tool/media histories or untrusted control literals.
- 1–4 distinct ASCII identifier tool names, bounded descriptions, JSON
  object schemas with scalar integer/string/boolean properties, explicit
  unique required keys, and mandatory additionalProperties:false.
- choice auto, none (ordinary plain template), or exact named function
  (`{"type":"function","function":{"name":"calculator"}}`).
  Named choice narrows visible definitions to the requested tool; validates
  but does not force a model to emit a call.
- request file <=8192 bytes, no symlink; rendered input <=512 IDs.

Outputs exact typed model-native rendered template and IDs, explicitly
`inference_run:false`, `tool_generation_qualified:false`,
`tool_execution_supported:false`. This is preparation, not a claim of
runtime call support.

`altra qwen-tool-validate exact-qwen.gguf request.json <IDs...>`
checks one explicit tagged call ending in exact EOS, strict JSON object
and exact declared name, scalar types, required fields and no unknown or
duplicate argument names. It refuses malformed braces, unknown fields,
wrong types, undeclared tools or choice violations. A valid externally
supplied synthetic call is a validation result only, without model
provenance or executable call ID. It never invokes the tool. Parallel
calls, ordered tool results, generated call IDs, retries, non-scalar
schemas and the LFM tool renderer/parser are unqualified. Existing
HTTP profiles still reject tool requests. Do not count this as full
C16-R2 or C07-R2 acceptance.

```sh
python3 tests/verify_tool_prepare.py --altra /local/altra --qwen /local/qwen.gguf --lfm /local/lfm.gguf
```
