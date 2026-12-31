# Desktop OpenCL loader: implementation and bounded evidence

Source patch: `/tmp/altra-desktop-opencl.patch` (three files; no models or remote changes). ALTRA directly requests GPU-class devices (`CL_DEVICE_TYPE_GPU` = 4), never CPU-class substitutes. Device discovery and execution remain separate.

- Windows x86-64: fixed `OpenCL.dll`, `LoadLibraryExA(..., NULL, LOAD_LIBRARY_SEARCH_SYSTEM32)` (0x800). The loader uses native GetProcAddress and FreeLibrary; BOOL is normalized into the existing zero-success / -1-failure convention. Windows ARM64 is intentionally unsupported by this adapter.
- macOS ARM64: fixed `/System/Library/Frameworks/OpenCL.framework/OpenCL`, dlopen mode RTLD_NOW | RTLD_LOCAL (=6). macOS x86-64 is intentionally unsupported by this adapter.
- Linux: original `libOpenCL.so.1` and RTLD_NOW (=2) retained.
- Other OS/architecture combinations fail closed. No CUDA/Metal implementation or claim.
- Trust boundary: Windows system directory and installed vendor ICDs remain trusted; already loaded/injected libraries and OS loader policy are outside this mechanism. Darwin uses an audited absolute path, but this is not a claim of hardened-runtime policy or protection against malicious process environment.
- Source: https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryexa ; https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress ; https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary

## Executed evidence

BLOOD 0.0.28: `blood check --all-errors` passed; `blood test 'altra.gpu' --engine native` all 26 passed; native build completed; installed `gpu-probe` returned `OpenCL status=no-platform; platforms=0; devices=0`; installed `doctor --json` reported `opencl.status=no-platform`, `execution_tested=false` and `qualification.gpu_execution_tested=false`.
Cross-target LLVM IR generated for linux-x64, windows-x64 and macos-arm64 with BLOOD_CPU=generic. Windows ALTRA loader emits exact `declare ptr @LoadLibraryExA(ptr, ptr, i32)` (nonnull read-only path attribute omitted here), null argument lowering, flags 2048, `declare ptr @GetProcAddress(ptr, ptr)`, and `declare i32 @FreeLibrary(ptr)`. Mac ALTRA loader emits exact pointer-bearing dlopen/dlsym/dlclose declarations and mode 6; its C-string literal is the fixed absolute framework path. Windows uses only Windows loader imports in ALTRA functions, Darwin only POSIX; independent stdlib imports are not ALTRA adapter imports.

## Hosted qualification still required

Run actual native Windows x64 and macOS ARM64 installed binaries. In `doctor --json`, assert correct target OS and explicit OpenCL status, with `execution_tested=false` and no unsupported-target for supported targets. No-platform/loader-missing/no-gpu/API error/symbol-missing/too-many-platforms are honest absence/failure outcomes. A driver-reports-GPU result means enumeration only; require nonzero platforms/devices. Never treat a hosted no-device probe or cross-target compiler output as actual hardware execution. Add a real device oracle/qualification on a trusted laptop separately.
