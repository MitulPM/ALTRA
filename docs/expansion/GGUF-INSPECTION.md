# One GGUF inspection command

`altra inspect-gguf path/to/model.gguf [--hash]` performs native bounded structural validation and detailed JSON inspection. For conventional split metadata and filename, the same command delegates to the existing independently validated split-set inspector and reports all members; it does not merge or execute them. `--hash` reads every byte of the admitted descriptor(s) and reports observed SHA-256. The expected trusted hash is a separate `verify-model` check or official manifest comparison.

Each report exposes the tensor histogram, file-relative offsets, lengths, dimensions and storage type codes, declared ranges, row-codec availability and explicit warning list. Big-endian payloads remain inspection only, and split weights not executable. A supported little-endian scalar row codec is not a qualified architecture/backend. The family candidate is a structural classification, never a runtime approval. Invalid or missing members, malformed metadata and truncated tensor ranges give typed JSON errors and nonzero exit.

The original native parser retains its defensive checks and generation admission boundaries. The inspector does not access external sources or auto-convert anything. Paths and arbitrary tensor/metadata names can appear in private inspection output; use the separate redacted diagnostic commands for sharing.
