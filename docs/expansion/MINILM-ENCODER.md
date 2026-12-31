# Native MiniLM encoder (exact experimental profile)

Author-published [sentence-transformers/paraphrase-MiniLM-L3-v2](https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/tree/4ca70771034acceecb2e72475f72050fcdde4ddc) (Apache-2.0). Exact weights safetensors, 69,569,488 bytes, SHA-256 `cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433`, verified against publisher LFS SHA. The owner provides the local model bundle: model.safetensors, config.json, tokenizer.json, vocab.txt, modules.json, sentence_bert_config.json and 1_Pooling/config.json. All have independently checked pinned digests; no automatic download or remote executable code.

```sh
altra minilm-embed /local/exact-bundle cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433 mean "A short sentence."
# Optional explicit unit-normalized result:
altra minilm-embed /local/exact-bundle cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433 mean-l2 "A short sentence."
```

Single unpadded sequence, 2–128 WordPiece IDs including CLS/SEP. No truncation, no implicit pooling/normalization switch. F32 exact-profile BERT encoder: learned absolute positions, all-zero token types, embedding layer norm, 3 bidirectional 12-head MHA layers, additive biases, exact-form GELU (small deterministic erf approximation), post-residual layer norms and mean pooling (including CLS/SEP as author implementation). The complete 56-tensor inventory includes the unused pooled CLS projection and position ID buffer; both are validated. Optional L2 normalization explicitly requested. Immutable bounded read of verified source weights, no untrusted graph or pickle. Existing pinned WordPiece Unicode scope is retained; unsupported contextual normalization and explicit markers are refused. Publisher's tokenizer vocabulary equals the pinned original BERT vocabulary; exact publisher tokenizer configuration has the same normalization, 100-character limit and single postprocessing. CPU reference only.

Independent witness: `tests/verify_minilm_encoder.py` compares live CLI to independent vectorized NumPy float64 BERT graph + mathematically exact erf and original pinned Google tokenizer, checking every output coordinate, cosine, norm, negative admission, source identity and actual example pairwise similarities. Not a model quality benchmark, generic encoder/decoder or retrieval system, or hardware qualification. C03-R3 remains partial (other graph families/primitives); decoder-derived existing embedding API is distinct. No unbounded batching, arbitrary pooling, attention masks, cross-encoder reranking, encoder-decoder or semantic-quality claims. No model weights are distributed in ALTRA.

## Bounded native batch and token vectors

```sh
altra minilm-embed-batch /local/exact-bundle cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433 mean-l2 "First sentence" "Second sentence"
altra minilm-embed-batch /local/exact-bundle cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433 tokens "First sentence" "Second sentence"
```

1–4 text inputs, 128 token IDs per input and 128 total including CLS/SEP; exact 384-dimensional outputs. Four explicit modes: `mean`, `mean-l2`, `tokens` (one contextual last-hidden-state vector per input token, not static vocabulary embeddings), `tokens-l2` (each token vector is unit-normalized). No cross-input attention or padding; independent sequences share one prepared exact read-only model snapshot, preserving input order and token IDs. Complete batch validated before weight loading; output is emitted only when every input succeeds. No silent truncation or partial results on refusals, bounded 2 MiB JSON payload. This is sequential bounded batching, not a latency/throughput claim. The independent witness compares all token and sentence coordinates, normalization, shapes, exact individual sentence CLI results, 128-token boundary and malformed/overlength/aggregate refusals.

## Supported-model pair ranking

```sh
altra minilm-rerank /local/exact-bundle cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433 "A cat sits on a mat." "Computer program" "A cat on the mat"
```

Exact native bi-encoder reranking using genuine independent MiniLM sentence means, not generated scores or a cross-encoder. Query is embedded once; 1–4 candidates use the same prepared model, with 128 token aggregate budget (query included), 128 per text. Raw cosine uses finite F64 reductions and is bounded to [-1,1]; the reported [0,1] normalized score is explicitly (cosine+1)/2, not a calibrated probability and not query-dependent softmax. Sort descending cosine; exact ties preserve original input index. Every result includes original index and token IDs. All validation and scoring precede stdout. No silent truncation, implicit fallback, mixed model, trained cross-encoder or semantic-quality claim. Internal pure `rerank_prepared` can be called from a future endpoint without model parsing or duplicate math.

Independent `tests/verify_minilm_rerank.py` checks actual pair scores against full independent NumPy/BERT evaluation, exact ranks, repeat JSON, tie order and permutation-invariant scores. The illustrative texts demonstrate numeric/scoring correctness, not retrieval benchmark accuracy.
