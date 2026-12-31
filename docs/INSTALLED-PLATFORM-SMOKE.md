# Actual installed platform smoke

The independent platform smoke exercises existing ordinary native BLOOD CLI
operations against a fresh private manual portable installation. It does
not add an engine dependency, require an administrator, download weights,
modify source models, or install a system package.

```sh
python3 tests/verify_installed_platform_smoke.py \
  --binary /exact/native/altra \
  --tiny /exact/stories15M-q8_0.gguf \
  --output /new/installed-platform-receipt.json
```

On Windows use the exact native executable and normal Python executable.
The existing package archive, installer and C ABI tests remain separate;
copying the exact binary to a private directory is an explicit manual
installation, not a package-manager claim.

This test exercises:

- A new executable, pinned TinyStories GGUF and sparse test file at
  Unicode paths with non-BMP characters, combining marks, CJK and Devanagari.
- Read-only model and sparse file mode (POSIX) or file attribute (Win32),
  exact in-process executable/model digest, correct and erroneous model
  identity requests, native CPU reference generation and unchanged original
  source model/binary/cache.
- A genuine sparse **nonmodel** GGUF with a logical 4 GiB+8-byte tensor.
  Three actual positioned read proofs verify four bytes in the sparse hole,
  twelve exact bytes crossing the 32-bit tensor offset, and eight exact bytes
  above it. Invalid boundary, zero-length and overflow requests must return
  the native refusal exit code.
- Physical allocation below 1 MiB, not a dense 4 GiB download or fabricated
  offset. The test establishes sparsity with a small probe before attempting
  the large logical extent. On Windows it uses the documented
  [FSCTL_SET_SPARSE](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_set_sparse)
  and verifies FILE_ATTRIBUTE_SPARSE_FILE and
  [GetCompressedFileSizeW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getcompressedfilesizew);
  POSIX checks actual allocated blocks. An unqualified filesystem refuses
  before any large physical allocation. Only the selected ranges are
  verified; the rest of the sparse tensor is not authenticated or executed.
- Native doctor OpenCL status plus actual ordinary CPU generation. It does
  not infer driver absence solely from a zero-device or no-platform report,
  nor claim accelerator execution.

The native Linux x64, Linux ARM64, Windows x64 and macOS ARM64 workflows
run this against their existing exact compiled executable and existing
pinned TinyStories fixture. A local Linux witness alone does not establish
the other three host results. No hosted VM is a qualified physical laptop,
and this smoke does not test an older CPU without the compiled ISA or
physically remove a GPU driver. The separate runtime-floor and package
qualification receipts keep those held requirements explicit.
