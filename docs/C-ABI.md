# ALTRA native C ABI v1 (codec and container inspection)

This is a **BLOOD-native**, experimental development library built with the
pinned BLOOD 0.0.28 compiler (#de7e0ab5, store vintage #b6a0044a), using the
compiler's official `@export`, `--emit cdylib` and `--emit staticlib`
interfaces. It is linked from an independent C11 consumer for verification.
No C engine or model-loading implementation exists in this path.

The frozen function contract is in `include/altra_abi.h` (compiler-generated).
All names end in `_v1`. ABI version `0x00010000` is major 1, minor 0;
engine version packs major, minor, patch into three bytes (0.0.1 = 1).
Breaking changes require new names/major; do not repurpose error codes.
The embedding runtime's exported helper names use `altra_v1_` instead of
generic BLOOD helper names, avoiding those collisions in a host process.

## Build and independently verify (Linux x86_64)

Place the pinned official compiler on PATH. No downloads, credentials,
network service, external GGML runtime, privileged install or release tag
is required. Both builds produce a local `include/` and `lib/`, exact
generated-header comparison, notices, build metadata and SHA-256 manifest.

```sh
bash scripts/build-c-abi-linux.sh /absolute/altra-shared shared
bash scripts/verify-c-abi-linux.sh /absolute/altra-shared /official/stories15M-q8_0.gguf
bash scripts/build-c-abi-linux.sh /absolute/altra-static static
bash scripts/verify-c-abi-linux.sh /absolute/altra-static /official/stories15M-q8_0.gguf
```

The output directory must not already exist. The verifier requires the
pinned official local TinyStories Q8 file SHA-256
`2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`.
No model is bundled or acquired by these scripts.

For a C consumer, include the generated `altra_abi.h` and link the shared
library using your loader configuration or the static archive explicitly.
Static linking of the ALTRA archive does not imply a fully static executable:
the tested host consumer still depends on the platform libc/loader.

## Functions

| Function | Contract |
| --- | --- |
| `altra_abi_version_v1()` | Packed ABI major/minor as above. |
| `altra_engine_version_v1()` | Packed engine release version. |
| `altra_codec_flags_v1(code)` | Bit 0 = row decode; bit 1 = row encode. Both are reference codecs, **not** inference support. Zero means unsupported. |
| `altra_row_bytes_v1(code,elements)` | Exact packed little-endian bytes for a complete aligned row of up to 1,048,576 elements; zero for invalid shape/code/limit. |
| `altra_decode_row_v1(code,packed,packed_len,output,output_len)` | Decode exactly one caller-owned row into FP32. Reject unsupported format, invalid shape/value; never write on ordinary failure. |
| `altra_encode_row_v1(code,input,input_len,packed,packed_len)` | Encode exactly one finite FP32 row using reference encoder's explicit supported codes. Reject unsupported or invalid; never write on ordinary failure. |
| `altra_gguf_preflight_v1(prefix,prefix_len,file_len)` | The caller supplies an in-memory prefix (up to 16 MiB) and asserted file length. Checks ordinary single-file little-endian GGUF v2/v3 header syntax and tensor spans using the native parser. Does **not** read the file, verify payload or hash, inspect portable shards, admit architecture, or prove model inference compatibility. |

Lengths use `size_t`. For FP32 arrays length is the element count, not bytes.
For packed input/output and GGUF prefix length is bytes. The public maximum
is 1,048,576 row elements / 4 MiB of packed bytes; decode/encode stage one
bounded row before copying back on success.

## Status and caller responsibility

Status-returning functions (encode/decode/preflight) return unsigned values:
`1` success, `2` invalid shape/length, `3` unsupported codec,
`4` nonfinite or malformed numerical value, `5` resource limit,
`6` invalid/unsupported GGUF header. Zero is reserved for an embedding
runtime trap. Capability/size queries also use zero as their ordinary
negative response; immediately examine `altra_v1_last_trap_code()` if
a zero must be distinguished from a runtime trap.

All pointers and lengths are caller-owned. The caller must supply properly
aligned readable/writable storage of the indicated extent for the duration
of the call, with exclusive access to mutable buffers. Foreign address
validity beyond the declared pointer/extent cannot be proven by an ABI:
never pass dangling, invalid, misaligned, or undersized allocations.
The generated wrappers reject overlapping mutable slices and nonempty
null slices on entry. Empty null slices are accepted at the ABI boundary
but fail ordinary row shape checks. No implicit dtype conversion or fallback.

For foreign threads call `altra_v1_thread_enter()` (zero means successful registration) before calling the API
and `altra_v1_thread_leave()` when done, pairing the same thread. Each
thread owns its trap record. If a function returns zero, call
`altra_v1_last_trap_code()` and `altra_v1_last_trap_msg()` immediately
on that same thread before another call can overwrite the record.
Treat any trap as a failed call; do not consume output on trap.
Ordinary failed codec operations preserve caller output (staged commit).
The C test runs invalid ABI argument traps in separate processes and
exercises four foreign threads with independent buffers and no shared
mutable model state.

## Qualified scope and limitations

Actual Linux x86_64 shared and static artifacts were built and linked in
an independent C11 witness (including 40 separate threaded roundtrips,
malformed late-block and NaN transactional refusal, shape and bounds
checks, real TinyStories prefix, separate null/alias traps). The generated
headers for shared and static modes are byte-identical. This is an ABI
source/local artifact qualification, not a model/session API or a published
release. No raw model handles, generation, asynchronous callbacks, Python
SDK, cross-OS packages, or cross-version ABI stability trials are claimed.

## Experimental desktop build paths

For native macOS ARM64, with the pinned compiler and SDK:

```sh
bash scripts/build-c-abi-macos.sh /absolute/altra-shared shared
bash scripts/verify-c-abi-macos.sh /absolute/altra-shared /official/stories15M-q8_0.gguf
bash scripts/build-c-abi-macos.sh /absolute/altra-static static
bash scripts/verify-c-abi-macos.sh /absolute/altra-static /official/stories15M-q8_0.gguf
```

On Windows x64, use a native developer shell (LLVM and Windows SDK):

```powershell
./scripts/build-c-abi-windows.ps1 -OutputDirectory C:/altra-shared
python tests/verify_c_abi_shared.py C:/altra-shared/lib/altra.dll C:/models/stories15M-q8_0.gguf
```

The independent shared-library verifier requires exactly the twelve
documented function/runtime exports, the exact official model digest,
version negotiation, strict row shapes, transactional invalid-input
refusal, both nonempty-null and overlapping pointer traps, and 80 threaded
Q8_0/K-block codec roundtrips across four foreign threads. It implements no
engine operations. The Linux shared build passes this check; the desktop
build and verification workflows establish separate operating-system
qualification. Windows static output is unsupported by the pinned
compiler. No new model generation ABI or published package is inferred.

The initial Windows x64 DLL function-level witness passed all expected names,
80 threaded codec roundtrips, GGUF prefix validation, transactional refusal
and pointer traps, but its original 12-export check failed because the
pinned compiler also exported five unprefixed runtime hooks. Its
[upstream source contract](https://github.com/anomalyco/blood/blob/v0.0.28/compiler/llvm/ffi/cdylib_embed.blood)
specifies that --rt-prefix should keep those original names local.
[Historical functional and negative export receipt](evidence/sprint-19-windows-abi-function.json).

The Windows build now stages the compiler's output privately and uses a
strict PE32+ packaging workaround before checksumming any distributable.
Only the five known trailing runtime aliases are removed, including their
ordinal resolutions; the twelve documented names, their ordinals and code
addresses remain unchanged. Unrelated image bytes, code, imports and
relocations remain untouched. Signed/checksummed DLLs, unknown layouts,
forwarders and mismatched runtime alias addresses are refused. The raw
compiler DLL/import library is not shipped. Python is used for offline
packaging metadata only, not inference. The before/after export manifest
and image SHA-256 are in `EXPORT-RECEIPT.json`. Named exports are the public
ABI contract; consumers can dynamically bind them on Windows. Native
`dumpbin /exports` and `GetProcAddress` must both pass independently; this
workaround does not replace the functional threading/trap/model test.
See [Microsoft PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#the-edata-section-image-only)
for export directory structure. The native shared-library gate subsequently
passed (see hosted verification below). Static output remains unavailable.

### Windows static archive: pinned compiler blocker

The exact official BLOOD 0.0.28 compiler was independently probed with a
minimal exported function. Its target admission explicitly rejects static
archives for Windows before emission. Both object emission spellings are
unsupported; ordinary IR cannot emit the C header, and even library-mode
sharded IR refuses `--rt-prefix` because symbol isolation occurs at the
library link step. The reviewed [target guard](https://github.com/anomalyco/blood/blob/v0.0.28/compiler/drive/build/targets.blood)
and [CLI guard](https://github.com/anomalyco/blood/blob/v0.0.28/compiler/drive/cli_parse.blood)
match the actual command diagnostics. [Reproducible refusal receipt](evidence/sprint-31-windows-static-compiler-refusal.json)
contains the package/source, exact arguments, exit codes and verified
upstream blob identities. No `.lib`, object, header or IR artifact was
created by these refusal probes. A DLL import library is **not** a static
engine archive, and repackaging compiler internals without verified runtime
initialization, trap ownership and symbol isolation is not an approved
substitute.

To reproduce the upstream guard in a disposable directory, create
`package.blood` and `lib.blood` with the following contents respectively:

```text
Package {
  name: "probe"
  version: "0.1.0"
  ffi: Ffi { symbols: ["probe_v1"] }
}
```

```blood
@export("probe_v1") pub fn probe_v1(x: u32) -> u32 { x+1u32 }
```

Then use the pinned compiler:

```sh
BLOOD_OFFLINE=1 blood build --emit staticlib --target windows-x64 \
  --rt-prefix probe_v1 --emit-header probe.h -o probe.lib
```

Expected exit: 1, with a diagnostic that static libraries are available
only for ARM64 Apple and Linux ELF targets. Reconsider Windows static
support when a compiler version officially admits COFF static archives,
then run an independent native static link/loader test (including exact
symbols, header, threaded calls, transactional refusals and trap ownership).
The current C18-R2 acceptance remains partial; Windows x64 DLL is qualified
separately and should not be confused with static output.

## ABI lifecycle

Consumers negotiate by calling `altra_abi_version_v1()` before other
entry points (major 1 required); a greater compatible minor provides only
additive functionality. Do not require unknown minor features without
a separate capability check. Major mismatch must be refused. Any deprecated
v1 function remains available throughout v1 and for at least two subsequent
minor releases after an announcement in CHANGELOG and these docs; an
incompatible replacement receives new v2 symbols. Security-related emergency
refusal is documented rather than substituted with unsafe behavior. The
independent C and Python foreign-consumer checks exercise the frozen v1
codec ABI. Full model/session ABI support remains a separate requirement.

**Hosted verification:** native Windows x64 exact 12-export `dumpbin` and GetProcAddress (removed names and ordinal slots refused), 80 threaded codec roundtrips, pinned Tiny GGUF preflight and pointer traps passed in [run 52942952606](https://github.com/MitulPM/ALTRA/actions/runs/52942952606). Mac ARM64 shared/static also passed. Windows static archive remains unqualified. See [receipt](evidence/sprint-30-hosted-windows-abi.json).
