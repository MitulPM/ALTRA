# Development conventions

This repository starts at the planning stage. No engine implementation is authorized by this document.

- The canonical plan is [PLAN.md](PLAN.md). Each of the 18 specification files owns its acceptance criteria; corresponding sketches are drafts, not verified BLOOD implementations.
- Keep one integration baseline. Work in focused branches with evidence-backed pull requests once implementation begins.
- Pin the BLOOD toolchain and compiler; qualify each supported runtime architecture and GPU backend on actual hardware. The first development gate is benchmark provenance and reference correctness.
- Preserve immutable models, native routing, memory admission and transaction boundaries. Do not silently trade model quality for speed.
- Record exact model and benchmark settings, baseline commit, raw measured results, failures and ablations. No synthetic result is production proof.
- Store local models, private traces and binary build outputs outside tracked source. Keep a license and attribution inventory for adopted code.
- Public release and licensing require a separate decision. The repository does not promise contribution or distribution support yet.

### Reporting unsupported combinations

Use the repository compatibility issue template, native support-matrix
(scoped evidence) and doctor --json (current local observations). Include
exact commit, toolchain, public artifact digest, model family/quantization,
target/backend/flags and minimal disposable reproduction. Distinguish
unsupported, hardware blocked, compile-only, synthetic fixture, partial
and verified native behavior. Preserve failure evidence; redact model/host
paths, prompts, outputs and credentials. Security issues use private
reporting under SECURITY.md. External contributions are still closed;
the existing development and contribution guidance applies when the
owner opens them.

### Extension intake: reproduce a template before implementation

There are four offline maintainer scaffolds, including a native BLOOD
fixture package for model family, quant codec and backend, and an
independent standard-library Python consumer for a client (not engine
code). They generate deterministic synthetic reference fixtures and
strict manifests with every acceptance item initially unqualified.

```sh
python3 scripts/extension-scaffold.py create family example-family /tmp/example-family
python3 scripts/extension-scaffold.py create codec example-codec /tmp/example-codec
python3 scripts/extension-scaffold.py create backend example-backend /tmp/example-backend
python3 scripts/extension-scaffold.py create client example-client /tmp/example-client
python3 scripts/extension-scaffold.py validate /tmp/example-family
bash tests/verify_extension_scaffolds.sh
```

Run with BLOOD 0.0.28 already installed; no downloads, host mutations,
model weights, registry modifications or third-party packages. Destination
must be new. The validator checks the pristine generated file identities,
fixed acceptance contract and explicit no-support state; it intentionally
refuses modified scaffolds, symlinked files and forged support markers.
This checks reference/template integrity, not the extension under development.

The family example implements a synthetic dimension/head/identity gate,
codec a synthetic byte-row shape and offset decoder (not a GGUF type),
backend an abstract memory admission and result commit/rollback seam,
and client an independent protocol-major/no-fallback check. Each carries
positive and negative fixtures with runnable native/unit tests. Passing
them does **not** qualify another architecture, quantization, backend or SDK.

Fork the generated code into the relevant existing ALTRA namespace only
after replacing the synthetic arithmetic with pinned source semantics.
Carry each manifest acceptance-contract item into your review/evidence
record, replace the fixture with independent reference evidence, identify
the exact artifact/target and report observed limitations. For a real
architecture or codec, run the existing numerical and actual model tests;
for a backend, qualify physical hardware and matched measured behavior;
for a client, exercise actual native service/ABI and version refusal.
Do not mark any matrix record supported until every corresponding
acceptance criterion is satisfied. Preserve the original synthetic
fixture as regression coverage where it remains useful.
