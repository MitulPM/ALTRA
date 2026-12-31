# Exact native BERT WordPiece metadata profile

Use `wordpiece-tokenize <vocab> <vocab-SHA> <tokenizer.json> <config-SHA> <plain|single> <text>`.
The native runtime reads only two bounded exact publisher artifacts:
[google-bert/bert-base-uncased](https://huggingface.co/google-bert/bert-base-uncased/tree/5546055f03398095e385d7dc625e636cc8910bf2).
The pinned vocab and tokenizer JSON SHA-256 are embedded and never inferred
from file names. Unicode 15.0 static data provides clean/lower/decompose/
strip nonspacing marks, punctuation/CJK boundaries, longest-first continuation
pieces and explicit unknown token for failed or over-100-character words.
Single adds exactly CLS/SEP; explicit raw added-special injection refuses.
Context-sensitive Greek capital sigma and unsupported canonical reordering
marks explicitly refuse; no universal Unicode equivalence claimed.
The original Google BERT tokenizer reference at
[d66a1467](https://github.com/google-research/bert/blob/d66a146741588fb208450bde15aa7db143baaa69/tokenization.py)
is independently read/executed in tests with a local-file shim only. Actual
BERT weight/encoder inference, arbitrary WordPiece metadata, Unigram and
other tokenizer families remain unsupported. Static Unicode data is generated
by a reproducible stdlib Unicode 15.0.0 script, with no Python runtime engine.
