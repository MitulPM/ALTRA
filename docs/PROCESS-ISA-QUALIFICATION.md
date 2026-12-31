# Process ISA guard and controlled older-CPU qualification

Linux x86-64 `process-isa-check <baseline|sse4|avx|avx2|v3>` reads
the documented glibc `sys/platform/x86.h` process CPUID/active-feature
leaf API (GLIBC_2.33) from the already loaded process, not from
`/proc/cpuinfo` (which can describe the host under user-mode emulation).
It checks named present and active features conservatively, distinguishing
legacy mandatory CPUID features from glibc-managed vector/XSAVE enablement.
Unknown API, missing features or unsupported OS/architecture refuse
admission with exit 2 and no model access. Physical hardware and
acceleration are not inferred. See the [GNU C Library public header](https://sourceware.org/git/?p=glibc.git;a=blob;f=sysdeps/x86/sys/platform/x86.h).

This command is intended for a **generic baseline build** preflight:
it cannot protect an optimized executable before that executable's own
startup instructions execute. Use generic ALTRA to select or refuse an
optimized binary externally; no implicit executable substitution occurs.
A glibc tunable that disables active AVX is correctly different from raw
CPUID presence. No AMX permission, AVX512 dispatch, ARM feature execution,
new optimization or physical CPU ladder qualification is claimed.

The explicit workflow `x86-isa-emulation.yml` extracts the exact official
Ubuntu 24.04 Noble-updates QEMU 8.2.2 package, pinned size 14,709,858 and SHA256
`5bb397f66063efa349f6fd5cb3b68cd96f29edd0994e4ba5115cf0859a716bf0`
([Canonical package download](https://packages.ubuntu.com/noble-updates/amd64/qemu-user-static/download)).
The initial hosted S65 download failed HTTP 404 before any emulation
([preserved receipt](evidence/qemu-s65-hosted-failure.json)). The exact
artifact is now fetched from Canonical’s immutable July 10, 2026 archive
[snapshot](https://snapshot.ubuntu.com/), not a changed version or an
unreviewed mirror. The full HTTPS stream was independently rehashed
([receipt](evidence/qemu-snapshot-package-availability.json)); package
version, length, SHA, extraction and runtime qualification gates are unchanged.
No package installation, binfmt change or privileged emulation. A separate
test-only C program compiled for baseline x86-64 samples real CPUID in
each emulated process, with XGETBV guarded by CPUID.OSXSAVE. QEMU model
names alone are not accepted as evidence.

The actual witness compares independent CPUID/XCR0 with native process
feature admission/refusal and runs generic installed scalar and fast
Tiny generation on qemu64, Nehalem, SandyBridge and Haswell. The
optimized candidate is launched only under independently admitted v3,
otherwise the test caller omits launch; this is not a direct optimized
binary SIGILL-proof startup guard. Emulator limitations, illegal
instructions, wrong outputs, and inconsistent features remain failed
qualification receipts. QEMU user-mode uses the runner kernel and
libraries; these tests do not qualify physical older laptops,
older kernels, different glibc versions or hardware performance.

Local actual current-process witness (no QEMU or other package install):
compile `cc -O2 -march=x86-64 -mno-avx -mno-avx2 -mno-fma tests/reference/process_cpuid.c -o <probe>`,
then `python tests/verify_process_isa.py --binary <generic build> --probe <probe> --model <pinned Tiny> --output <receipt>`.
The witness independently masks active AVX only in the test child using
glibc's environment facility and verifies refusal. This is not physical
CPUID masking or emulation.
