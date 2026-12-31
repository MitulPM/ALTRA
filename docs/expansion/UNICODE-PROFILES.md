# Exact multilingual tokenizer reference

The independent witness covers all five pinned artifacts, compares native
ordinary no-BOS token IDs with actual pinned llama.cpp, and independently
reconstructs bytes from metadata. It covers CJK, Arabic/Hebrew RTL, Indic,
Southeast Asian and Cyrillic scripts, combining sequences and distinct
precomposed forms, emoji/ZWJ, supplementary/unassigned/private scalars,
control and whitespace behavior. Tiny's explicit SentencePiece leading
space is retained. Sparse Smol byte cases must refuse if the comparator
loses bytes, not silently drop them. Malformed UTF-8 raw IDs preserve
bytes while the incremental text decoder emits an explicit terminal error;
NUL is tested as an actual raw ID rather than impossible process argv.
No generic unsupported tokenizer or universal normalization assertion.
