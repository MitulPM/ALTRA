# Qwen exact template replay

`qwen-tool-template-replay <model> <SHA> <request> <receipt> <receipt-SHA> <results>`
is a read-only audit of the actual finite batch and ordered client result.
It checks pinned model/tokenizer/template and request/receipt/result bindings,
then exposes original prompt, genuinely emitted call tokens, result suffix
and exact continued native token IDs. It does not authenticate a client
receipt or execute tools. Private request content is explicit output only.
The independent witness compares the original pinned GGUF Jinja template
using actual llama.cpp, including a 25/26-message long conversation, tool
definitions and ordered parallel call results. Canonical JSON rerendering
can differ from native emitted token bytes; only JSON values are normalized
for semantic framing comparison, while the actual original bytes/token IDs
are retained and separately checked against the pinned comparator tokenizer.
Other templates and external agent execution are not claimed.
