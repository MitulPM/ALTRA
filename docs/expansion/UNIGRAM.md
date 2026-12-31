# Pinned T5 native Unigram

`unigram-tokenize <tokenizer.json> <SHA> <plain|single> <text>`
loads the exact official [T5-small tokenizer metadata](https://huggingface.co/google-t5/t5-small/tree/3479082dc36f8a4730936ef1c9b88cd8b0835c53).
Native BLOOD parses all 32,100 indexed entries, admits normal pieces 3..31999,
and performs bounded Viterbi over exact scores with deterministic tie
precedence and adjacent unknown fusion. Single appends EOS only. No byte
fallback, added special injection, arbitrary metadata, or encoder inference.
The exact admitted normalizer is deliberately narrow: printable ASCII,
Latin-1 letters, common CJK ideographs, individual emoji scalars, fullwidth
ASCII conversion and specified whitespace separation plus Metaspace.
Other scalars/combining/ZWJ and precompiled normalization-map behavior
outside this scope refuse rather than silently approximating.
The actual independent Google SentencePiece 0.2.1 reference uses the
publisher's exact spiece.model and verifies every 32,000 piece/score pair.
A Python independent DP oracle tests the admitted subset; only native
BLOOD is used at runtime. Reference wheel official PyPI SHA-256
0cdfecef430d985f1c2bcbfff3defd1d95dae876fbd0173376012d2d7d24044b.
