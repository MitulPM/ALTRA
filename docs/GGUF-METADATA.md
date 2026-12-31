# GGUF metadata query
`altra inspect-gguf <model.gguf>` lists metadata names, wire types and exact byte ranges; optional `--hash` reads the payload to fingerprint it, not to authenticate authorship. `altra metadata-get <model.gguf> <key> [offset count]` decodes a selected field without reading the full model. For example:

```sh
altra metadata-get ./model.gguf general.architecture
altra metadata-get ./model.gguf general.license
altra metadata-get ./model.gguf general.source.url
altra metadata-get ./model.gguf tokenizer.chat_template
altra metadata-get ./model.gguf tokenizer.ggml.tokens 1024 32
```

Header and declared tensor-range validation precede value decoding. Key names follow existing GGUF lower-case dot-separated segment policy, including unknown well-formed extension names. A shard query describes that shard only; it neither asserts complete shard identity nor admits split execution. V2/v3 LE and v3 BE inspection obey the portable parser; BE runtime remains refused.

The JSON document reports version, byte order, exact key offset/size as decimal strings, and a typed value. Types 0/1/2/3/4/5/10/11 preserve integer values as decimal strings, including extrema outside JavaScript integer precision. Type 6/12 uses IEEE raw bits (decimal string, authoritative) and a numeric display value, or null for nonfinite floats. Type 7 is boolean, 8 UTF-8 string, 9 array with explicit element type, exact count and offset strings and recursively typed items. Top-level arrays are paged at offset 0 by default, page size 64 (1..256). Offset equals count returns an empty page. Nested arrays obey the structural parser's four-level cap and must fit the output budget; large nested selections refuse rather than truncate. Strings over 128 KiB, over 4096 materialized nodes, typed output larger than 1 MiB or a header over 64 MiB refuse safely. To inspect larger data, use structural index metadata; never infer truncated content.

The returned source/license/architecture/template strings are model-declared metadata, **not trusted provenance, license authorization, safe template execution, or verified runtime support**. Unknown keys and type codes are not guessed into model semantics. Declared source URLs are never fetched. The operation is local and read-only; descriptor/path changes detected during inspection cause refusal. Never disclose untrusted private metadata without review.

Independent verification:
`python3 tests/verify_metadata_query.py --binary /absolute/altra --tiny /absolute/stories15M-q8_0.gguf --qwen /absolute/pinned-Qwen2.5.gguf`
