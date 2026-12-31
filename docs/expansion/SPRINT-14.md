# Fourteenth pass — exact Qwen2 text tokenizer and explicit MoE resident service

Pinned Qwen2 tokenizer data hashes (token/types/merges) and distinct
Unicode splitting/ranked BPE in native BLOOD. Actual official artifact,
53/53 ordinary text token IDs exact versus pinned llama.cpp b13368,
12/12 byte roundtrips, 7/7 literal special-marker refusals, 2/2 BOS
policies, 3 new native tests. Empty prompt comparison uses zero-byte stdin
because upstream CLI rejects empty -p argument; that initial failure
retained. Sparse mutated metadata refused without output.
[Raw parity](../evidence/sprint-20-qwen-tokenizer-parity.json).
Qwen2 exact metadata tokenizer now connected to native unified
tokenize/detokenize/count/info/stream and explicit CLI controls. Upstream
heuristic control treatment of token 128247 is not a claimed decode
parity; explicit native policy retains pinned GGUF types. No generic
Qwen tokenizer or Jinja/chat assumption.

New opt-in raw-token MoE resident service retains exact verified
official FD/model graph, bounded selected weight reads, fresh per-request
state, serial authenticated loopback transport, no hidden cache or
fallback, strict vocabulary/input/output limits and per-token boundary
deadline. Official full 8.87 GB model actual resident benchmark is
hosted-only; local native synthetic retained-FD tests and actual wrong-
model/auth/refusal cases passed, default Tiny behavior unchanged.
[Design, reproducible gate and evidence boundaries](MOE-RESIDENT-WITNESS.md).
No resident MoE quality or speed claim until actual hosted results.

Thirteenth commit actual [Qwen raw hosted qualification](https://github.com/MitulPM/ALTRA/actions/runs/52924011202)
passed exact official-model six raw output witnesses, unified generation
and wrong-identity refusal. [Windows x64](https://github.com/MitulPM/ALTRA/actions/runs/52924011105)
native desktop OpenCL loader observation returns no-platform, zero devices,
execution_tested=false; actual native generation and portable package still
pass. Mac runtime probe pending; no GPU qualification.

Integrated Qwen native tokenize/count/info/stream real artifact verified
against independent metadata and bytes; 4/4 token-count cases and 4/4
malformed/incomplete refusals, exact split Unicode raw bytes, 151,936
vocabulary; [receipt](../evidence/sprint-20-qwen-stream.json).
Combined native tests 381/381 and 35/35 independent tests plus build pass.

Integrated native tokenizer comparator rerun: **53/53 ID parity, 12/12
byte roundtrips, 7/7 special-marker refusals, 2/2 BOS policies**. Actual
integrated MoE wrong-model/auth/port/connection refusal 4/4, native Tiny
HTTP 14/14, OpenAI text/raw 20/20, SSE completion/cancellation/mutation
witness all pass. Aggregate 381 native tests, 35 independent harness.
