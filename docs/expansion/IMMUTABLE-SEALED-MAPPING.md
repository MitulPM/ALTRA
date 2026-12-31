# Explicit Linux immutable model snapshot

The original ordinary mmap entry points preserve their conservative
cooperative file identity contract. They are not safe against hostile
concurrent truncation of the regular mapped file. **Do not treat ordinary
read-only mmap as an OS immutability guarantee.**

The explicit Linux-only, pinned TinyStories workflow is:

```sh
altra sealed-run /absolute/stories15M-q8_0.gguf \
  2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 32 1 9038 2501
```

The engine rejects other expected digests, invalid prompt/step budgets,
symlinks and sources larger than 64 MiB. It checks the actual host available
RAM bound, reserves two artifact sizes plus one MiB copy buffer, ordinary
16 MiB reference workspace and 256 MiB host headroom before allocating.
The source is opened read-only with no symlink follow and checked for change.
It copies bounded chunks into a new anonymous Linux memfd; the source is never
mapped or modified by the engine. This explicit bounded copy is not an
automatic policy for large weights.

Before inference, the actual kernel descriptor is irreversibly sealed
against writes, shrinking, growing and further seal changes
(`F_SEAL_WRITE|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_SEAL`). All bits must be
observed, and actual write/shrink/grow EPERM checks are required. The complete
sealed descriptor is hashed against a trusted external digest; only then is
its exact unchanged read-only mapping admitted to ordinary reference
generation. The final mapped-byte digest and current kernel seal bits are
checked again after generation. Failed hostile writes may still update
mtime/ctime on this Linux kernel; irreversible seal bits plus retained
device/inode/kind/length and exact bytes determine sealed integrity, so
incidental timestamp churn does not invalidate a verified snapshot. Ordinary
regular-file mmap continues to use its full-stat cooperative checks.

This is native BLOOD using the Linux libc interface and owned FD lifecycle;
no external process, on-disk copied model, permission change, filesystem
verity enablement, or implicit fall back. A source mutation after a
successfully sealed copy does not change the private admitted snapshot;
future invocations must verify their own source afresh. The CLI emits
JSON with exact generated IDs and seal receipt; the stderr ready marker is
not a result until exit status succeeds.

Run `python3 tests/verify_sealed_mapping.py /absolute/altra /exact/stories15M-q8_0.gguf`
on Linux. The independent disposable witness must compare actual tokens
against ordinary generation; inspect the live memfd mapping; verify external
write/shrink/grow/shared-write mapping/further-seal EPERM; mutate only the
disposable original during the active inference session; and verify the
final generated IDs and exact digest. Original official weights remain
unchanged.

Other operating systems, large models, filesystem-specific fs-verity,
default mmap and streaming experts retain their separate evidence/limits.
No physical GPU, RSS or performance claim follows from this mode.
