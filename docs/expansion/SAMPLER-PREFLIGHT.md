# Native sampler preflight and effective profile

The explicit native `sample-ids tiny|lfm <model> <steps> ... -- <IDs>`
adapter supports the admitted TinyStories and dense LFM2.5 CPU shapes.
It does not claim native stochastic support for every raw-generation
architecture or unqualified sampler algorithm.

Use `--preflight` to validate the exact model header and requested profile
without mapping the weights or starting inference. For example:

```sh
altra sample-ids tiny /path/to/model.gguf 2 --temperature 0.7 \
  --top-k 10 --seed 42 --preflight -- 1
```

Lexical, numerical, combination and request-limit validation occurs before
model file access. Invalid values, unknown/duplicate singleton controls,
repeated bias IDs, repeated ban IDs, bias+ban overlap, duplicate/invalid
stop sequences, non-default penalties with a disabled history window and
out-of-range IDs or requested context are rejected. The sampler has a
fixed 128-token state: consumed input plus subsequent generated inputs
must fit (the last sampled output need not be consumed). The repetition
window is bounded to 128 for this adapter. Deadlines remain checked at
native inference boundaries.

The bounded, progressively enlarged header probe checks real GGUF
metadata and tensor table against the actual file length, exact admitted
family, vocabulary, EOS, context, all consumed graph tensor roles and qualified
tokenizer. Probe chunks can extend beyond header alignment into the first
payload bytes, but no mapping or complete weight read occurs in preflight.
The receipt records both sizes, plus exact header digest, and marks
`payload_mapped:false`, `runtime_validated:false`. It is not full-weight
authentication. Normal runtime runs the same preflight and then checks the
same exact header digest/length on the admitted mapping before exposing its
configuration; full graph/runtime validation remains mandatory.

Existing JSONL config fields remain compatible. The additive `profile`
contains requested values and effective settings. Greedy mode keeps
requested stochastic values for audit but marks inactive seed/filters null.
Candidate/history/top-logprobs values are explicit upper bounds, not
claims about every token distribution. Penalty activity, effective history
window, EOS eligibility, stop/bias/ban counts, native arithmetic, actual
model vocabulary and model/sampler context are reported. Raw prompt,
bias/ban IDs and stop bytes are not copied into diagnostic profile output.

A normal run emits config, token events, finish; dry-run emits only the
preflight record and zero tokens. Invalid requests return nonzero without
config or token output. Existing legacy fields are not silently redefined.
No unsupported backend, model or sampling policy is activated automatically.

Verify actual workflows with:

```sh
python3 tests/verify_sampler_preflight.py --altra /path/to/altra \
  --tiny /path/to/stories15M-q8_0.gguf \
  --lfm /path/to/official/LFM2.5-2.6B-Q8_0.gguf
```

Either model is optional, at least one must be supplied. The verifier
compares dry-run and actual runtime effective profiles, checks generated
tokens, checks invalid arguments against a missing path, and rejects
wrong-family, missing-role or mutated model-header copies without mapping them.
