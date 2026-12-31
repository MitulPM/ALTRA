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
