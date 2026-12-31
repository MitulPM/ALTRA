# Qwen3 explicit AVX2 bounded answer-completion follow-up

The original 112-token explicit AVX2 Qwen3 witness exactly matched the
independent controlled Haswell reference but both were capped with
incomplete answer text. That historical negative remains untouched.

This separate predeclared cap160 test uses the same prompt and one
distinct short math prompt. The official identical model/context512,
F32 KV, greedy CPU single-worker and explicit Haswell CPU DSO remain.
The comparator's exercise-specific simple user prompt is independently
serialized/tokenized with its genuine C API. The native explicit AVX2
path executes the ordinary typed reasoning command, not a token shim.
Both tokenized prompts and complete raw emitted IDs must match.

A correct answer requires a genuine generated reasoning close and EOS,
strict numeric/equation answer text after that close, independently decoded
from the comparator's own emitted tokens, with no explanation, fuzzy
grading or retry. The first same-prompt run must preserve the entire
frozen 112-token incomplete prefix before extending it. Any wrong,
capped or divergent result is retained. This small arithmetic corpus
does not certify representative model quality beyond those exact tasks.

Compile tests/reference/qwen3_haswell_completion.c against the pinned
official b13368 headers and DSOs (test only). Run
tests/verify_qwen3_avx2_completion.py with --binary, --binary-sha,
--consumer, --model, --haswell-plugin, --controlled-full (immutable
112-cap controlled receipt) and --output. --task-id allows a separate
single-task witness without marking the whole two-task gate passed.
