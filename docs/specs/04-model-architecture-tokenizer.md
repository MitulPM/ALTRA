# S04 — Model architecture and tokenizer

**Source:** [Canonical plan v8](../PLAN.md), G1. **Status:** planned; no model inference verified yet.

## Goal and non-goals

Produce the first mathematically correct end-to-end generation from the selected model artifact, using its exact tokenizer, architecture, routing and state semantics. Provide a small architecture adapter and reference operator path that every optimized backend must preserve. Select one family after artifact/license and baseline fit qualification; tentative LFM2.5-8B-A1B Q4_K_M. The model family is a decision gate, not a promise. A tiny dense or hand-built fixture may exercise low-level graph correctness before the actual MoE model. No generic arbitrary-architecture interpreter, alternate prompt templates, model retraining, approximate expert substitution, silent precision changes or UI.

## Dependencies and outputs

- Consume S03 validated tensors/metadata, S01 baseline cases, S02 initial hardware profile, S05 CPU baseline allocation, S06 reference and optimized CPU numerical kernels.
- Define the logical graph and state interface used by S08 executor. A simple scalar/sequential runner and test fixture are sufficient for S04 bootstrap; optimized S08 executor, S09 hybrid and S10 planner are later gates, not required to establish reference math.
- S07 and S09 preserve architecture, tensor shapes, routing/expert weights, merge and numerical contracts. S13/14 consume native prefill/attention/state semantics; S15 consumes transaction-aware generation.
- Output pinned architecture descriptor, tokenizer identity and tested reference inference steps, exact routing trace where enabled, and a model-specific operator inventory.

## Technical design

The architecture adapter interprets required tensor names, dimensions and scalar hyperparameters from S03; verify these against the chosen model revision, upstream implementation and metadata. Explicitly describe embedding, layer order, normalization/epsilon, projection dimensions, attention mask and positions, rotary or other position encoding where required, short-convolution/recurrent components when model-defined, feedforward activation, dense and MoE blocks, shared expert paths if present, routing scoring/top-k/normalization, expert weights/merge order, output head and tied weight rules. Never infer architecture from file name. For LFM2/LFM2.5 specifically, the native short-convolution and grouped-query attention pattern requires both convolution-state and attention-state semantics; confirm actual layer types, ordering and dimensions for the pinned artifact before coding them. The adapter drives explicit logical operators rather than mixing placement and model math.

| Conceptual contract | Required contents |
|---|---|
| ModelIdentity | Base artifact hash(es) from S03 plus architecture adapter/version, tokenizer/vocabulary/merges/config hash, template identity and numerical mode |
| ArchitectureDesc | Layer and op definitions, shape/stride contracts, exact required WeightRefs, position/context limits, state slots, supported precision and routing policy |
| TokenizerSpec | Vocabulary, special token IDs, pre-tokenization, normalization, merge/segmentation rules, byte fallback behavior, EOS/BOS/add-special policy, chat format |
| SequenceState / StepTransaction | Exact committed tokens and positions, native attention/convolution/recurrent state identity, RNG/sampler state as applicable; isolated candidate state and atomic commit/abort protocol |
| RouterOutput | Actual token position, layer, selected expert IDs and original combine weights; deterministic tie policy matching reference, not cache/planner-selected IDs |

A simple reference CPU path executes operators sequentially, materializing only bounded intermediates; F32/scalar reference and exact packed math oracle are distinct from optimized CPU execution. Use reference implementations for deterministic math verification, validated mixed-format tensor access, and compare logits before sampling. Do not require bit-for-bit across different reduction order if legitimate numeric contracts differ; establish per-op absolute/relative tolerances, top-k and logit divergence tests, and quality guardrails before optimizing. Avoid selecting tolerances after observing a regression. Record any intentional numerical mode difference in identity and benchmark manifest.

### Tokenization and generation

1. Validate special-token IDs and vocabulary consistency; instantiate the model-native tokenizer and exact supported template version. A bounded renderer supports only the needed template features; reject unsupported forms rather than execute arbitrary template code.
2. Compare encode/decode/token-ID sequences against reference for Unicode, whitespace, punctuation, multi-turn messages, code and special-token handling. Avoid double-inserting BOS/EOS; distinguish literal user content from special tokens according to the pinned tokenizer.
3. Convert text to token IDs once, check context bounds, run exact architecture-native prefill, then one decode step at a time. For initial baseline, deterministic greedy generation with correct tie policy, max-token limit and EOS; establish disabled-speculation baseline.
4. Update committed state only after a successful step. Context/model identity changes invalidate compatible state. Abort or recover from failure using StepTransaction/S14/S17 contracts. Sampling extensions must use correct distribution and explicit seed/parameters; no fake stochastic parity.

For MoE, produce routing from actual activations and original router weights. GPU placement or caching must not change selected experts. If a required tensor/op/state mechanism is unsupported, stop before labeling the model as runnable.

## Implementation sequence

1. Select one artifact and reference engine commit; enumerate required metadata, tensor shapes, tokenizer and all operator/state types.
2. Build tiny deterministic fixtures and a scalar/reference operator suite with exact shape and edge-case tests.
3. Validate tokenizer/template and model adapter against upstream/reference outputs; capture real trace for prompt and one decode step.
4. Run complete reference CPU inference and compare intermediate checkpoints/logits, greedy token trajectory and context update to reference.
5. Integrate S06 optimized CPU paths behind the same operator contracts and qualify end-to-end before extending backends.
6. Preserve native state/routing contracts for S08/S09/S13–15 and retain debug reference mode.

## Failure and recovery

Reject unknown architecture, absent tensor, impossible shape/context, invalid token, unsupported template, missing special ids, unsupported numerical mode or state mismatch. Report exact layer/operator contract failure where safe. A cancelled or failed decode must not advance committed position or publish a token. Distinguish reset/new sequence from continuation; stale state or model replacement fails closed, not silent prefix reuse. Assert context admission before allocation.

## Metrics and ablations

Measure mathematical error per operator/layer, logit divergence/rank agreement, greedy agreement, task score/perplexity and long-context behavior relative to pinned reference. Measure tokenizer, prefill, decode and full valid output timing independently; cache/speculation disabled for baseline. Compare scalar/reference and optimized CPU, not just scalar benchmark. Evaluate expert ID/weight trace equality with reference where trace support permits; otherwise use documented layer/controlled fixtures and final-output evidence.

## Acceptance checklist and evidence

- [ ] **S04-AC01:** Exact selected artifact architecture/text-only scope, required tensor names/types/shapes and native layer/state contracts verified against reference; unsupported architectures reject.
- [ ] **S04-AC02:** Reference tokenizer/template ID parity, special-token handling, Unicode and multi-turn fixture passes.
- [ ] **S04-AC03:** Deterministic tiny-operator and real-model intermediate/logit tests meet predeclared numerical contract; all native routed experts and weights retained.
- [ ] **S04-AC04:** One genuine full CPU generation with selected checkpoint, correct greedy behavior, EOS/limit handling and no speculative output.
- [ ] **S04-AC05:** Context refusal, state identity mismatch, step failure/cancellation do not corrupt committed state.
- [ ] **S04-AC06:** Optimized CPU generation matches quality contract; trace/raw benchmark provenance retained separately from synthetic fixtures.

Evidence: model and tokenizer manifests, operator fixtures, reference logit/token artifacts, routing checks, actual CPU inference receipt, controlled failure tests, quality report.

## Sources and empirical decisions

[Liquid AI hardware evaluation and LFM architecture guidance](https://github.com/Liquid4All/docs/blob/main/guides/hardware-evaluation.mdx), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Pithos](https://github.com/benmaster82/Pithos). Exact family/revision and operator details depend on selected checkpoint and verified upstream implementation; freeze those in G0/G1 before adding broader architecture branches.
