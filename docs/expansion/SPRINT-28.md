# Sprint 28 — Live constrained generation, real prefix reuse and operability

Base: `9b0180696c0680759887bfd510b51b9c752064ff`.
Local integrated BLOOD executable SHA-256:
`50be3ff307068151cbe3ec831d2ee1919fad5768d831128814e452f90408c45b`.
No public release, model-weight change, physical GPU claim or change to frozen
v8/benchmark profiles.

**Acceptance: 63/180 (35.0%); 83 partial; 34 open.** Four newly accepted
bundles: C08-R4, C09-R3, C15-R2, C29-R5. Template-constrained conversion,
context budget and additional session/transport contracts advance partials
without asserting broad compatibility.

## Actual local integrated qualification

- `blood check --all-errors`: passed.
- `blood test --engine native`: 446/446 passed, zero skipped/refused.
- `blood build`: successful exact executable above.
- Independent Python unit tests: 47/47; reviewed dependency inventory matches.
- CLI contract: 242 native verbs, 252 forms, 43 stable commands; exact
  dispatch/help parity; ordinary user CLI and prior raw-format refusal gate pass.
- `verify_structured_grammar.py`: four finite JSON schema languages, 79 real
  committed tokens, independent schema/prefix/legal-logit argmax oracle,
  including unequal logits and a nonlowest legal choice. 16 schema/context
  refusals before model I/O, wrong digest refusal, retained legacy buffered
  and raw behavior. SIGINT after one native emitted token exits 130 without
  a successful finish. Arbitrary GBNF/open schema is not qualified.
- `verify_native_prefix.py`: actual Tiny identical prefix prefill reused 2
  tokens/computed 0, extended prefix reused 2/computed 1 vs other owner 0/3.
  Exact actual full numeric KV/logits digest
  `5f1e1efa4ec24ff0b65b03cdef4d22b8b4ae062dc661a46817e8b7c649a28800`
  and output IDs [471,278,8760]. 32 schema-validated responses, isolation
  by authenticated owner/session and fixed pinned policy, wrong model/digest
  and unimplemented policy refusals, real owner eviction and stale-source
  refusal. No persistent cache, cross-model/adapter implementation or batching.
- `verify_qwen_chat_sse.py`: actual Qwen2.5 native live SSE, four streams
  match synchronous/CLI, including genuine EOS/length and optional usage.
  Native first text write preceded the final graph sample by 336–592ms in
  the measured ordinary profile; client first content preceded DONE by
  333–612ms. RST after first content stopped 1 of 16 requested tokens;
  subsequent health worked. Disposable stale source error ended without DONE.
  Prior 32 synchronous Chat cases and 40 Responses/Messages checks pass;
  Tiny existing completion SSE and 24 raw OpenAPI checks pass.
- `verify_operational_restart.py`: authenticated ordinary pause/resume/clear/
  unload/drain/stop, undrained stop refusal, read-only restart plan, intended
  TTL change 60000→1500ms only by explicit same pinned artifact process
  restart, [9038,2501,263] unchanged, actual idle mapping release and catalog
  unchanged. No automatic interruption or process supervisor.
- `verify_indexed_template_conversion.py`: complete 57-role 3-shard
  derived Tiny F32 with 32,000-token exact supplied template snapshot,
  98,358,272-byte independent byte-exact GGUF
  `e9ed0c6702222e48ff46b26bd25c2a42074902951b269392c7ee4e4aa7907044`;
  mixed F32/F16/BF16 independent 98,026,496-byte GGUF
  `549076f9f7c93099e28d522106dabd765231f53148d65e208f12945675c07ec2`.
  Both genuine native generation [471,263]; 12 strict refusals, original
  unchanged. Prior indexed HF import with official Qwen metadata/derived
  two real norms plus 35 refusals passed. Template-specific reserialization,
  not general HF tokenizer/quantized model conversion.
- `verify_context_budget.py`: actual Tiny, Qwen2.5, SmolLM, dense LFM
  four model lanes; independent reserve/cap accounting. Qwen 144 actual
  prompt IDs default context145 vs explicit256 exact output ID362; Smol
  512 actual prompt IDs default513 vs explicit1024 exact ID49. Dense
  bounded compat128 exact ID124894; >128 refused. Unsupported requested
  scaling before path read, structurally valid linear scaling metadata
  refusal, changed exact-size artifact refused. No truncated inputs, state
  reset or additional RoPE scaling/long-context quality claim.

Native CI now explicitly reruns the new tiny gates, the Qwen workflow reruns
real live Chat plus longer context, and the dense workflow reruns Smol and
dense context evidence. Hosted result is separate from the local candidate.
