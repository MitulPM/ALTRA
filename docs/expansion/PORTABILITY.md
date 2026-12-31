# ALTRA C10 portability audit — source work and cross-codegen evidence

Baseline: develop 87660b5. BLOOD 0.0.28 (local compiler #de7e0ab5). Source changes tested in isolated copies; no release or cross-platform support claim.

## Implemented portable boundaries

- `local_artifact.digest_fd` streams exactly the admitted regular file descriptor (1 MiB chunks), tests original and final stat, requires nonempty exact file, refuses cancellation and stale snapshots. `fingerprint` additionally binds the named path via nofollow open and lstat before/after.
- `session.digest`, `identity_cli`, and pinned official MoE admission use that same descriptor. The trusted HF LFS digest remains the independent authority; MoE now performs one full native scan rather than a separate system subprocess digest plus a second FD scan. No hash relaxation, no partial sparse model admission. Bench hashing delegates to the same native implementation outside timed computation.
- Benchmark path validation uses host flavor and fully qualified Windows paths. Prior absolute POSIX-only test replaced by pure POSIX/Windows path checks.
- `host.discover`, `telemetry.memory/inventory`, `power.sample` stop before Linux filesystem probes on other targets and provide absent resource observations. Linux ARM64 Features string fallback is retained. Unknown RAM blocks model admission, not silently treated as available.
- `gpu` explicitly reports UnsupportedTarget or refuses unsupported GPU operations. All libOpenCL.so.1 dlopen, dlsym, dlclose primitives are guarded by the target Linux intrinsic. The kernel and lifecycle paths stay unchanged for Linux; unsupported-target CPU fallback only when ordinary explicit fallback policy permits it. No Windows/Metal/ROCm/OpenCL execution is inferred.
- `main` phase memory reads share target-gated telemetry rather than touching /proc directly.
- Build profile: [pinned BLOOD defaults](https://github.com/anomalyco/blood/blob/v0.0.28/docs/blood-defaults.md#cpu) specifies x86-64 defaults to AVX2/x86-64-v3 and will not start on older x64 CPUs. Expose explicit `BLOOD_CPU=generic` as a separate build profile; preserve existing optimized default unless product owner chooses otherwise. Generic has been built/tested on an AVX2-capable host only, not old physical CPU.
- Package tools may still use system sha256sum independently for published checksums; the ALTRA runtime no longer depends on it for ordinary identity.

## Measured evidence

- Focused source native tests: 6 artifact, 3 bench, 2 session, 10 host; 21/21 pass. Source check passes. Existing retained mapping test now verifies exact digest then rejects replaced pathname. Multi-chunk fixture SHA independently computed; symlink and changed stat refused.
- Native Linux x64 generic build: `BLOOD_CPU=generic BLOOD_JOBS=2 blood build --target linux-x64 -o <new-generic-binary>` succeeded in 71.249 s elapsed on shared cloud. Actual version/status/doctor JSON, no-platform GPU, TinyStories identity, CPU raw generation [263,931,29892] with prompt IDs [9038,2501] and 3 steps; matches existing optimized build.
- TinyStories full 26,671,328-byte actual artifact SHA 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6. Generic retained-FD hash 50.2 ms; earlier optimized native verify-model total wall 0.104 s.
- Official LFM2.5-2.6B Q8 2,874,779,648-byte actual artifact SHA 1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9; template SHA ea663864491de7ade391839479860ca95541f892f72665c73251fbd4643b1bef. Generic retained-FD hash 8.008 s, process wall 8.112 s. Earlier optimized native verify-model 13.638 s under different shared-resource/cache conditions. Neither is a matched speed comparison.
- Cross-codegen: `BLOOD_CPU=generic blood build --target {windows-x64,windows-arm64,macos-arm64,macos-x64} --emit ir -o OUT`; each passed 114 emitted shards. Windows x64 before full loader guard had dlsym/dlclose refs; after guard both Windows targets have zero POSIX loader declarations/calls. macOS targets have no ALTRA loader calls; BLOOD std itself retains rt_dlsym_optional using libSystem. This is IR generation only, not object linking, SDK acceptance, package install, runtime or device execution. See [pinned targets](https://github.com/anomalyco/blood/blob/v0.0.28/docs/targets.md).
- Root reports separate actual Linux ARM64 hosted CI all 300 tests, CPU generation, auth HTTP/cancel on official BLOOD #cfa97bf2; this audit did not rerun that runner itself.

## Remaining hard gates and exact affected areas

| Boundary | Actual current blocker | Required proof |
|---|---|---|
| Host memory and worker admission | host.blood relies on /proc/{cpuinfo,meminfo,self/status,self/cgroup} and /sys/fs/cgroup; session.blood and MoE admission require known resource budget. Non-Linux now deliberately unknown. | Implement macOS physical memory + available-memory/pressure adapter with audited sysctl/Mach APIs; Windows GlobalMemoryStatusEx and processor/group/affinity adapter with checked layouts. Qualify resource semantics under low memory. No guessed or infinite capacity. |
| Physical CPU and flags | Linux flags/Features are observations; std.simd lowering is compiler-target dependent. No actual older generic x64 computer; nonLinux CPU ISA/NUMA/heterogeneous observations missing. | Verify minimum-ISA binary on real old x64 or accurate CPU-restricted VM/emulator, then benchmark generic vs explicitly CPU-optimized builds, independently confirm exact token/quality gates. Linux ARM64 root hosted pass separate from physical laptop power. |
| OS process telemetry | telemetry.blood /proc/self/status and smaps_rollup, PSI /proc/pressure, /sys CPU cache; power.blood /sys/class/powercap. | Actual macOS process RSS/peak and pressure APIs; Windows process working set/commit and memory condition APIs; energy/temperature only where credible. PSS and PSI may remain explicit unavailable. |
| GPU loader and backend | gpu.blood libOpenCL.so.1 Linux POSIX loader only; handle/size ABI assumes 64-bit; Windows/Mac disabled. | Target-specific audited loader (Windows LoadLibrary/GetProcAddress and actual OpenCL vendor ICD, macOS appropriate framework/Metal adapter), exact driver/API/device event tests, no GPU fallback claim. Do not enable unsupported backend by merely linking. |
| Native cancellation | cancel.blood, sampling_cli.blood, llama_dense_cli.blood std.sys.Signals Int/Term watchers and exit 130/143; Linux evidence. | Real terminal Ctrl-C/termination, graceful deadline, verified committed output prefix/cleanup/restart on Mac and Win. Windows console and POSIX signal semantics differ. |
| Filesystem and recovery | session.blood retained mmap + lstat, context.blood private directory permissions/lock/durable rename, gguf merge/split exclusive hardlink and fsync; native std adapters abstract OS but no Win/Mac installed evidence. | Verify regular-file nofollow and Windows junction/reparse defenses, immutable descriptor identity, private permissions/ACL semantics, no-overwrite/atomic hardlink behavior on supported filesystem, interrupted write/restart, exact SHA. Reject insecure destination; no assumption mode bits translate to Windows ACL. |
| Benchmark process | comparator.blood pinned Linux external llama.cpp invocation uses environment LC_ALL=C PATH=/usr/bin:/bin. | Pin native comparator package for each OS and actual equivalent environment/args; Windows needs native DLL/system paths, no inherited arbitrary commands. No speed comparison without qualified outputs. |
| Build/package/ABI | scripts/build-linux.sh, package-linux.sh, build-c-abi-linux.sh Linux host/package rules (root generalizing arm64). Public C ABI .so/.a only qualified Linux. | SDK-linked exact artifact on real macOS arm64 (15+ floor), mac x64, Windows x64/ARM64 (BLOOD experimental, ARM Windows cross-only upstream), actual standalone package install/start, JSON/CLI, real weight generation, cancellation, model SHA and ABI caller; Windows/macOS .dll/.dylib and package policies separately. |

The expansion should not mark C10-R1/R2/R3/R4/R5/R6 complete on IR evidence. Native file digest and explicit target guards improve path portability; actual macOS/Windows model execution remains gated by trustworthy resource observation and OS-specific qualification.

## Integrated hosted Linux reference evidence

GitHub [ARM64 CPU qualification](https://github.com/MitulPM/ALTRA/actions/runs/52912973878) passed 300 native tests and actual pinned model generation, loopback HTTP and cancellation using official 0.0.28 arm64 build #cfa97bf2. The corresponding [x64 qualification](https://github.com/MitulPM/ALTRA/actions/runs/52912973846) also passed. Neither run establishes GPU or macOS/Windows runtime support. Subsequent ARM package and native ABI verification is a separate candidate check.

Fourth-sprint commit `9a541c189bf29433d14f49ab9a859240f1e4dcaf` passed
[x86-64 CI](https://github.com/MitulPM/ALTRA/actions/runs/52914156938) and
[ARM64 CI](https://github.com/MitulPM/ALTRA/actions/runs/52914156948), including
actual fresh local-package extraction and pinned generation plus both shared
and static native C ABI clients on each runner. This qualifies the specific
Linux CPU reference packages/codec ABI; not all ARM instructions, platforms,
full model architectures, hardware devices or runtime workloads.

## Native host-memory observer probe (fifth sprint)

New BLOOD system API adapter validates the exact native layouts for macOS
`sysctlbyname` and Windows `GlobalMemoryStatusEx`. Nonmatching calls are
target-guarded by compiler intrinsics; all three matching/nonmatching IR
targets were emitted. Linux previously used procfs and is unchanged. The
standalone `host-memory-probe` command on Linux returns an explicit
unavailable result and exit 2; it never makes an unverified reservation
or admits a model. Real Mac/Windows runtime behavior must be established
before the ordinary model admission path consumes these observations.
The new macOS ARM64 hosted probe is intentionally not a platform support gate.

The [actual macOS 15 ARM64 hosted run](https://github.com/MitulPM/ALTRA/actions/runs/52915533225)
completed successfully at fifth-sprint commit a58b79df. The source checked,
linked and executed the memory probe; native total equaled system
`hw.memsize`, and available and admission bounds were consistent. This is
actual native OS execution, but not model admission, inference, packaging,
GPU or a general macOS support claim. Windows remains IR-only.

The seventh pass connects only the now-observed macOS memory service to
ordinary resource admission, preserving the existing capacity and headroom
checks. Windows ordinary admission remains disabled, including on a platform
where the standalone probe can observe a value, until actual native proof
and fail-closed installed admission are verified. The Mac native generation
workflow and Windows native probe are separate platform qualifications.

## Laptop package independence

The mandatory local CPU archive must not import or bundle MPI, NCCL, a distributed scheduler or a second inference runtime. The actual installed x86-64 package witness `tests/verify_laptop_runtime_independence.py` checks exact binary/manifest, native ELF dependencies/imports and real Tiny inference with an empty executable PATH and clean private HOME. It observed `libc.so.6` only; no model or distributed module was shipped or invoked. This is an installation boundary, not distributed execution evidence. Any future cluster component must be an explicit optional separate package with independent permission and qualification.
