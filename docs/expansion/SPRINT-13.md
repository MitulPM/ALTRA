# Thirteenth pass — official Qwen raw execution, native desktop OpenCL and local profiles

Actual official Qwen2.5-0.5B-Instruct Q8_0 (675,710,816 bytes, exact
pinned official SHA) executes a real BLOOD decoder graph, with exact
native Q/K/V biases and split-half rotary, 6/6 raw generation sequences
matching llama.cpp b13368. Wrong expected digest and same-header tampered
artifact refused before tokens. [Actual raw graph witness](QWEN2-PINNED-WITNESS.md).
Only exact pinned raw execution is qualified in this pass; broader
variants, tokenizer/chat, device and speed follow separate tests.

Native Windows x64 OpenCL loader uses System32-only LoadLibraryExA and
native GetProcAddress/FreeLibrary; macOS ARM64 uses fixed Apple system
framework path. The old Linux loader and GPU-only enumeration remain.
26/26 focused Linux native tests pass, exact target IR imports verified,
ordinary probe reports no platform. [Desktop source evidence](DESKTOP-OPENCL.md).
Hosted desktop observation is explicitly not physical GPU execution.

Named profile registry implements private immutable hash-chained records,
atomic compare-and-swap revision publication, explicit create/list/show/
edit/clone/import/export/tombstone/rollback, sealed backup/restore, stale
revision refusal and explicit CLI override. Actual installed evidence
on pinned TinyStories preserves existing config commands, one-of-two
concurrent writer success, history and backup, and refuses tampered/
symlink/unsealed input. [Usage and limits](NAMED-PROFILES.md) and
[receipt](../evidence/sprint-19-named-profiles.json). Cross-platform ACL/
automatic model/hardware binding and fallback remain narrow partial scope.

CPU-only native calibration certificate binds exact model and binary
digests, pinned toolchain, redacted observed hardware class, workload,
measured medians and numeric match. Actual 256×288 Q8 embedding witness
gave scalar 135260 ns and SIMD 31307 ns, output parity; observed identity
match succeeded, different model digest and overwrite refused. No auto
apply, no whole-model performance claim. [Actual receipt](../evidence/sprint-19-calibration-certificate.json).
C29-R2 accepted for supported CPU calibration; GPU separately unqualified.

Mac and Windows native portable installed packages passed, C25-R6 closes.
Windows DLL actual function-level checks passed despite strict known
compiler export failure; exact gate remains open. Half-scale sign-bit
shortcut was evaluated and rejected because all five paired tasks were
slower despite complete scalar bit parity. [Negative result](NEGATIVE-RESULTS.md).
No default precision changes, no release/main or model weight changes.

Integrated source check, 375/375 native tests, 33/33 Python tests, native
build and final static evidence-matrix focused test pass. Integrated
Qwen 3/3 frozen raw outputs exact; actual profile registry lifecycle
repeated with three profiles, seven immutable records, one concurrent
writer, real TinyStars reference generation. Integrated CPU certificate
generation/check passed; certificate from previous compiled binary refused
with observed_identity_matches=false. GPU probe still reports no platform.
Qwen official raw hosted lane and desktop native OpenCL observation
are separate pending qualification.
