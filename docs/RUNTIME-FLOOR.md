# Linux runtime-floor diagnostics

A development binary can fail before its `doctor` starts if the dynamic
loader or instruction set is incompatible. There are two separate checks:

1. The optional pre-execution Debian-package helper checks exact artifact and
   build-receipt SHA-256 identities supplied by the operator, the ELF metadata,
   published compiler profile contract and actual current Linux host. It never
   runs the candidate.
2. The native BLOOD `altra doctor --json` reports the intersection of a
   bounded, reviewed set of instruction flags on all logical CPUs currently
   allowed to the calling thread. It reads the kernel's CPU inventory and
   affinity before and after; missing/changed observations become unknown.

The native doctor does **not** determine whether the executable was compiled
with the generic or optimized profile; the exact compiler receipt binds that.
Do not infer the profile from today's `BLOOD_CPU` environment. It also does
not claim a CPUID instruction execution test, ABI floor execution, physical
CPU identity, GPU availability or driver qualification.

## Before executing a local Debian package

Follow [the package verification and private extraction procedure](DEBIAN-DEVELOPMENT-PACKAGE.md)
first; do not extract an untrusted archive. Run from a trusted checkout with
the independent trusted SHA-256 values for the expected binary and observed
compiler receipt:

```sh
python3 scripts/check-deb-runtime.py \
  --extracted /new/private/altra-deb \
  --binary-sha256 <trusted-native-binary-sha256> \
  --provenance-sha256 <trusted-observed-receipt-sha256> \
  --require-profile optimized
```

Use `generic` if that is the actual required profile. This helper is optional
preflight tooling; it requires Python 3 and the host's readelf/getconf, not
an interpreter dependency for inference. It verifies the embedded source,
binary, compiler log, inventory and license hashes, re-inspects the exact
binary bytes without executing them, and checks that package metadata agrees
with the independently trusted observed build. A changed binary/receipt,
wrong profile or understated ELF loader floor fails closed.

The pinned [BLOOD v0.0.28 CPU defaults](https://raw.githubusercontent.com/anomalyco/blood/v0.0.28/docs/blood-defaults.md)
document x86-64-v3 on x64 and armv8.2-a plus dot product and LSE on Linux
ARM64. The [AMD64 psABI feature level definitions](https://gitlab.com/x86-psABIs/x86-64-ABI/-/blob/master/x86-64-ABI/low-level-sys-info.tex)
are the reference for x86. Linux uses pni for SSE3 and abm or lzcnt for
LZCNT; AVX availability and XSAVE are kernel-visible observations, not
an independent XGETBV trial. Generic means BLOOD omitted the extra target CPU
flag, not that every older physical CPU was tested.

The helper compares the declared profile's visible feature requirements
against the intersection of *all allowed CPUs*. An incomplete observation
or missing required flag refuses rather than silently selecting a different
binary. Additional explicit requirements can be tested, e.g.
`--require-feature avx2` or `--require-libc 2.36`. Unknown or duplicate
feature requests are refused. The glibc check takes the stricter of the
actual ELF requirement and any explicit extra floor; it compares the actual
system loader and getconf observations without executing ALTRA.

For Linux ARM64, visible feature flags cannot prove the complete armv8.2-a
architecture level (e.g. RAS). Even if the observed subset matches, this
specific optimized preflight refuses complete-level admission and recommends
a generic candidate or independent exact-target qualification. A real
ARM64 package/host witness is still needed; synthetic ARM flags establish
parser behavior only.

A successful x64 preflight reports
`observed-floor-consistent-not-execution-qualified`. It is not an
inference-quality, older ISA, kernel, physical GPU, or cross-OS acceptance
result. A refusal includes concrete remediation (matching generic CPU build,
host with required flags, or appropriately linked native artifact). Never
force a missing feature or override dynamic loader version checks. This tool
does not download drivers, install packages, change affinity or modify the
candidate, model, cache or host configuration.

## Actual witness

```sh
python3 tests/verify_runtime_floor.py \
  --checker scripts/check-deb-runtime.py \
  --extracted /new/private/altra-deb \
  --binary-sha256 <trusted-native-binary-sha256> \
  --provenance-sha256 <trusted-observed-receipt-sha256> \
  --verify-native-doctor --output /new/runtime-floor.json
```

Use `--verify-native-doctor` only for the new doctor implementation and a
host already able to run the binary. The witness independently compares
actual kernel flags for normal and one-CPU affinity, verifies the preflight
never claims candidate execution, exercises wrong profile and digest,
unsupported/duplicate/missing feature, too-high glibc, tampered declarations
and symlink refusal. Native comparison explicitly executes only the requested
doctor command after preflight. It does not run inference or claim physical
older hardware, GPU backend, full deployment floor or public release.
