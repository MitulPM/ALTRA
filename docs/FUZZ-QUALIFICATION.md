# Deterministic malformed-input and fuzz qualification

The fast gate is deterministic, local and model-free. It never treats an absent
GPU, model, external agent, sanitizer runtime or operating-system runner as a
passing observation. No network or additional third-party dependency is needed.

## Tier 1: fast native CPU PR gates

```sh
blood check --all-errors
blood test --engine native -k 'qualification fuzz' --timeout 60 --show-output
blood test --engine native --guard=underflow -k 'qualification fuzz' --timeout 60
# Existing full native test gate includes the four tests above.
blood test --engine native
# Reuse the candidate executable already built by CI:
python3 tests/verify_fuzz_corpus.py /absolute/path/altra
```

The bounded seeds `1, 17, 65537, 20261231` feed four native BLOOD mutation
properties: 512 LE/BE GGUF cases with accepted range/nonoverlap and reproducible
refusal invariants; 256 HTTP head + 256 JSON mutations with independent exact
numeric accepted/refused pairs and wrong-secret refusal; 128 Unicode/token-ID
cases compared to an independent byte alphabet; 64 checksum/record-length
mutation pairs on a real serialized checkpoint. No random seeds, unlimited
corpus growth, external model, GPU or agent account appear in this gate.

The independent Python process harness generates 353 exact or bounded mutation
cases across LE v2/v3 and BE v3 GGUF plus profile parsing. It verifies exact file
hashes and inspection-only semantics of successful GGUF cases, ranges/shapes,
exact refusal exit 2 and JSON errors for malformed GGUF, profile canonical
output and refusal, original bytes unchanged, no crashes or timeouts. Arbitrary
mutations that remain structurally valid are not mislabeled as malformed.
It emits candidate SHA, deterministic corpus SHA, measured elapsed time and
per-class counts. Python is only a test consumer, not inference implementation.

## Tier 2: instrumented native tests

BLOOD 0.0.28 exposes `--asan`, `--ubsan`, `--tsan`, `--guard=underflow`,
`--seed`, `--seeds`, `--fuzz`, and `--replay`. The deterministic tests above
exercise explicit seeded mutation, not coverage-guided fuzzing or arbitrary
property-generator support. Native underflow guard is separate from ASan.
To qualify ASan on a host with the matching installed Clang compiler-rt:

```sh
blood test --engine native --asan -k 'qualification fuzz' --timeout 60 --show-output
```

A missing link runtime is a **refused / not executed** result, not a pass or a
sanitizer finding. On the current local Linux x64 toolchain the compiler exposes
ASan but linking refused all four tests because `libclang_rt.asan_static.a`
and `libclang_rt.asan.a` are absent. No compiler-rt installation, network fetch,
claimed ASan pass or claimed comprehensive memory-safety result was made.
The ordinary native and underflow-guarded selected tests both actually passed.
UBSan/TSan, coverage-guided fuzzing and comprehensive sanitizer qualification
remain separate, unqualified cells until directly observed.

## Tier 3: platform / ABI and ordinary application certification

`native-ci.yml` (Linux x64) and `portability-ci.yml` (Linux ARM64) run native
source/test/build checks on develop pushes and PRs; both include actual pinned
Tiny model inference and ABI consumers as separate installed witness work.
A build, IR check, or scalar fixture must not imply a passing physical GPU path.
Existing `windows-memory-probe.yml`, `macos-memory-probe.yml` and
`desktop-c-abi.yml` are scoped/path-triggered + dispatch qualification workflows,
not evidence that every commit passes every OS. The same native corpus is
included automatically wherever the full native suite runs; the independent
process corpus can run against the native candidate without downloading weights.

## Tier 4: expensive / external gates

Official dense, routed MoE, Qwen model and context certification, actual device
placement/energy/thermal qualification, long quality/performance comparisons,
and real agent/client sign-in remain separate. Use exact qualified revision,
artifact, environment and operation; retain refused/unavailable/no-run outcomes.
These cells cannot replace Tier 1/3, and absent physical equipment or sign-in
must not create acceptance or silently block unrelated ordinary PR work.

## Security scope

The current reviewed dependency inventory is not a live CVE database and an
unsigned digest manifest is not an artifact signature. The bounded corpus,
negative permissions already exercised in ordinary profile/session/HTTP tests,
and documented [disclosure policy](../SECURITY.md) provide useful evidence,
not a security certification. Independent CVE coverage, comprehensive
sanitizers and signed-artifact verification remain unqualified. On a fault,
stop use of the candidate, retain minimal sanitized input + binary digest + seed
and stderr, reproduce in a disposable workspace, do not expose credentials or
private model/conversation data, and follow the private disclosure policy.
