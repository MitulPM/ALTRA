# Structured constrained generation

```sh
altra constrain-json-stream ./stories15M-q8_0.gguf <sha256> \
  '{"type":"object","properties":{"n":{"type":"integer","minimum":0,"maximum":3},"ok":{"type":"boolean"}},"required":["n","ok"],"additionalProperties":false}' -- 1
```

A bounded native finite grammar (token trie) enforces JSON structure without
arbitrary GBNF or unrestricted JSON Schema interpretation. All supported value
assignments are enumerated into canonical JSON byte sequences, in lexical
property-name order and without insignificant whitespace. No alternative is
silently dropped. This grammar is explicitly finite, not an arbitrary CFG.

Supported exact keywords and semantic types:
- `{"type":"boolean"}` or `{"type":"null"}`.
- `{"type":"string","enum":[...]}`: 1–16 distinct strings, up to 32 UTF-8
  bytes each, JSON-escaped by the native encoder (including Unicode/control
  characters, double quotes, backslashes).
- `{"type":"integer","minimum":lo,"maximum":hi}`: inclusive signed range,
  at most 16 values, −1,000,000 to +1,000,000; alternatively 1–16 distinct
  integer values in `enum`. Unbounded integers or general number schemas
  are refused.
- `{"type":"array","items":<supported schema>,"minItems":m,"maxItems":n}`:
  explicit homogeneous bounds 0 ≤ m ≤ n ≤ 3, including empty arrays.
- `{"type":"object","properties":{...},"required":[...],"additionalProperties":false}`:
  up to four distinct, escaped property names of up to 24 UTF-8 bytes;
  explicit, distinct required names must exist in `properties`; optional
  fields may be omitted. Properties recursively use supported schemas.

No unknown fields, duplicate keys/values, open objects, dangling required
names, references, arbitrary strings, regex or composition keywords. A
schema must be a single JSON document, ≤32 KiB, nesting depth ≤4, complete
language ≤128 alternatives, each ≤96 bytes, with worst-case prompt+grammar
fitting Tiny's physical 128-token reference context. Refused schemas and
worst-case context failures are rejected **before model I/O**. The existing
raw `constrain-ids` 32-alternative/64-token guard is unchanged.

The actual Tiny tokenizer byte fallback mapping is first verified by exact
round-trip for every grammar alternative. `constrain-json-stream` additionally
requires and verifies the exact model SHA-256 before starting. The original
`constrain-json` buffered output remains plain canonical JSON plus newline;
its previous boolean/string-enum inputs remain supported, including the v1 top-level string enum limit of 32 alternatives and 64 canonical bytes. Raw Tiny/LFM ID
trie routes remain unchanged in format. Structured JSON streaming is scoped
to the admitted Tiny reference model; no Dense JSON tokenizer/grammar,
unrestricted grammar, server parity, or model quality claim follows.

Streaming JSON-lines emit a config event, then **each committed native model
choice** with token ID, one decoded byte in `visible_hex`, and actual finite
logits for the precisely legal next-token set. Those logits determine greedy
masked selection (lowest ID on ties). UTF-8 sequences may span several byte
tokens, so accumulate hex fragments before decoding. A terminal with outgoing
branches can choose EOS; that separate `terminal_eos` event carries no bytes.
Trie advancement and exact retained model identity are checked before every
emission. `finish` is emitted only after the independently traversed trie
and exact literal decode agree and the output parses as a single JSON value;
its SHA-256 covers the actual emitted bytes. Consumers MUST discard partial
streams without a validated terminal receipt, or on nonzero exit. Ctrl-C and
120-second deadline stop at safe token boundaries; no synthetic completion
or hidden fallback.

`tests/verify_structured_grammar.py` independently enumerates the finite value
language, validates parsed JSON schema semantics, checks each actual emitted
prefix/eligible token set and selected model-logit argmax, legacy buffered/raw
parity, escaped Unicode, unsupported schema/context refusal before model I/O,
exact digest refusal and actual incremental cancellation after a real token.
An installed third-party `jsonschema` validator is additionally used when
available; the test's independent strict validator requires no new runtime
or CI dependency.
