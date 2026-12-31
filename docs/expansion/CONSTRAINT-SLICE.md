# Finite constrained generation — experimental CPU paths

```sh
altra constrain-ids tiny stories15M-q8_0.gguf '[[3,5],[7],[7,8]]' -- 9038 2501
altra constrain-ids lfm LFM2.5-2.6B-Q8_0.gguf '[[3,5],[7],[7,8]]' -- 124894
altra constrain-json stories15M-q8_0.gguf '{"type":"boolean"}' -- 9038 2501
altra constrain-json stories15M-q8_0.gguf '{"type":"string","enum":["yes","no",""]}' -- 9038 2501
```

The raw grammar is a finite JSON array of 1–32 nonempty token arrays, each
at most 64 IDs. Invalid IDs, EOS inside alternatives, duplicates, malformed
JSON and trailing documents are refused before loading model weights.
The model logits are scored only over legal trie edges; at a terminal prefix
with children, EOS is also legal. Terminal leaves stop without requiring an
EOS prediction. Ties use lowest token ID. All vocabulary logits must be
finite, even masked entries. Generated content is revalidated against the
trie and emitted only when complete; no incomplete structured stream is
published. Prompt has 1–64 raw IDs. Fixed CPU paths and 120-second inference
boundary deadline; no hard kernel cancellation or production quality claim.

JSON mode is TinyStories-only and accepts precisely the two schema forms
shown, rejecting all other keys, types, duplicates and enum values. Each
canonical JSON literal is represented by the verified model's byte-fallback
tokens, with actual tokenizer decode round-trip checked before inference
and exact literal validation afterwards. This prioritizes exact schema-valid
syntax, not ordinary model tokenization, semantic task accuracy, or speed.
It does **not** provide general GBNF, full JSON Schema, or constrained streaming.
