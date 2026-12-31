# Fifteenth pass — exact Qwen plain-chat, affinity certificates and mutation guards

Exact official Qwen2.5 chat template SHA
d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4
admitted only for its no-tools branch, default/system semantics and
alternating user/assistant roles. Actual pinned llama.cpp reference:
19/19 prompt-rendered bytes and token sequences exact, 13/13 policy
refusals, 5/5 new native tests. Real native greeting exact including
EOS, identical token IDs and text "Hello! How can I assist you today?"
Root integrated binary repeated the same greeting and token IDs.
[Reference receipt](../evidence/sprint-21-qwen-chat.json). Altered template
metadata refuses without output. No generic Jinja, tools, multimodal
content, reasoning or arbitrary Qwen checkpoint claim.

Native deterministic guard tests mutate every single bit in a mixed GGUF
and Safetensors header and check every admitted result's extent invariants;
also change each bearer byte across ten values and assert no unauthorized
request accepted. Focused suite 69/69 passed. This is not coverage-guided
fuzzing or security certification.

CPU calibration certificate now hashes the exact observed Linux affinity
list as part of redacted hardware class identity. Actual same-binary,
same-model single-CPU certificate recheck succeeds on the same available
CPU and refuses with the same count but a different allowed CPU. No raw
CPU affinity list, model path or credentials persisted; still no automatic
application/fallback. [Actual proof](../evidence/sprint-21-calibration-affinity.json).

[Actual full-model matched MoE resident benchmark](https://github.com/MitulPM/ALTRA/actions/runs/52924529832)
10/10 measured exact plus warmups, both frozen prompts, same one-CPU
resident HTTP completed-response boundary. Native medians 1.890s/2.363s,
llama.cpp 0.333s/0.395s; native currently slower. No claim of matched
internal engine phases or v8 full performance gate.
[Raw receipt](../evidence/sprint-21-moe-resident.json).

Integrated native check, 389/389 BLOOD tests, 35/35 independent Python tests,
native build, actual exact Qwen chat and certificate affinity refusal pass.
No public release or main update.
