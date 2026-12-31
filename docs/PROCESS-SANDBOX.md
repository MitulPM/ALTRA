# Optional local Linux CPU process restriction

`sandbox-generate` is an opt-in, single-worker, exact-model-digest offline generation profile. It requires an absolute path with non-symlink ancestors and a regular final model file. The existing native model mapping/digest checks still apply. It uses system libseccomp to load an actual architecture-specific default-deny Linux filter, sets no-new-privileges and requires thread synchronization (TSYNC). An unavailable library, rejected filter or unsupported OS refuses before generation; there is no silently unrestricted fallback.

The allowlist admits only the selected CPU inference read-only open, memory, clock, signal, process observation and exit operations. New file write opens, filesystem mutation, socket creation, execution, thread/process creation, io_uring, executable-memory mappings and writable shared mappings are not allowed. Writes are restricted to inherited stdout/stderr. This mode does not expose HTTP, tools, GPU/device access or persistence. Standard streams and the invoking environment must be trusted; effects of preexisting descriptors/mappings are not comprehensively isolated. The process intentionally retains access to readable filesystem paths for model mapping and resource discovery. **It is not a full filesystem read-confidentiality sandbox, hostile plugin execution environment, or cross-platform certification.** Linux Landlock availability is separate; no Landlock support is claimed. Use OS-managed read-only filesystem containment for stronger isolation.

```sh
altra sandbox-probe /absolute/path/to/disposable-readable-owner-writable-file
altra sandbox-generate --model /absolute/model.gguf --sha256 DIGEST --max-tokens 4 --threads 1 --mode scalar --ids 1
python tests/verify_process_sandbox.py --binary ./altra --tiny /absolute/stories15M-q8_0.gguf
```

The independent witness checks a real owner-writable disposable file, kernel EPERM on write-open, socket and exec, exact unchanged model bytes and identical ordinary generation, explicit invalid input refusals and absence of persistent files. Tests never execute a model-proposed command. The exec probe attempts `/dev/null`, which is not an executable even if the filter were absent. The repository's existing private session/cache permission checks remain in force for their separate opt-in paths.
