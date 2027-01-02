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

### Native feature flags and actual runtime selection

```sh
altra feature-flags
altra generate --model /local/tiny.gguf --max-tokens 2 --ids 1
python3 tests/verify_feature_flags.py /local/altra /local/stories15M-q8_0.gguf
```

The v1 inventory lists ordinary inference and documented experimental
optimization controls: accepted values, defaults, constraints, effects,
evidence tier and the location of active-state reporting. Merely reading
the inventory does not select a feature. Unified generation and profile
parsers share its mode/limit validation; the runtime still checks exact
family, graph, format and memory admission. Successful unified generation
emits a redacted `ALTRA feature-state` JSON record on stderr, preserving
stdout token lines. It distinguishes requested context from actual fixed
Tiny cache capacity, requested mode from selected arithmetic and requested
threads from effective worker cap (not observed thread utilization).
Rejected invocations do not emit a completed-state record. Sample-ids
reports configured controls and whether stochastic filters are actually
active; greedy mode can retain unused requested filters.

Legacy developer experiments do not yet all emit a common structured
active-state record. Their route-specific receipt locations and limitations
are explicit in the schema; null active state in this inventory is not a
claim that an experiment ran. GPU/automatic placement remains opt-in and
physical acceleration must be qualified separately. Experimental options
never become part of the ordinary default merely because they appear here.

### Regression and acceptance evidence

For a candidate repair, reproduce the fault on the exact prior revision;
record source, binary and trusted model identity, configuration, exit status
and raw failure. Review the changed ownership boundary (admission, lifetime,
arithmetic, device or public interface) before changing it. Test the positive
path, deliberately provoke refusal, verify no partial output or leaked state,
and exercise recovery with the same input. A fixture is only a fixture; a
software ICD does not establish physical GPU execution.

For example, the Linux mapping fault check uses a disposable model copy and
a child-only address-space limit to induce real kernel ENOMEM. It verifies
that descriptors/mappings are released, the original process limit is restored,
an active reader survives retirement, and ordinary inference recovers. The separate existing cancellation gate
checks interruption during loading, prefill and decode. The mapping-only
check explicitly makes no loading cancellation claim and writes a failure
receipt as well as a successful one.
The native reference workflow retains this receipt, cancellation, endian
conversion and opt-in benchmark telemetry alongside the same-run binary
identity, even when a later gate fails. A missing or failed receipt cannot
qualify the relevant capability. Publish only disposable public reference
evidence; keep private models and user data out of CI artifacts.

The Linux loading-cancellation observer and its disposable child temporarily
share one already-allowed CPU, with the child given lower priority. This
prevents a very short loading phase from outrunning the signal observer;
actual native phase, signal, exit code and committed-token count remain
mandatory. Only the observer's affinity is temporarily changed and restored;
no production delays or scheduling-policy changes are introduced. These
controlled fault timings are not performance benchmarks.
