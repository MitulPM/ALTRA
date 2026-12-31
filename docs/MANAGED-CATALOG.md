# Native managed local model catalog (POSIX)

ALTRA retains the older reference-only catalogue contract unchanged. A managed
catalog is an explicit new private directory with a separate marker, immutable
revision history and content-addressed blobs. No automatic download, migration,
deletion of source files or model execution occurs during import. Ordinary
alias generation continues to use the native digest-bound admission path.
Linux is the qualified reference target; Windows managed private-directory ACL
behavior is refused rather than inferred. Other OS qualification is separate.

Start in a trusted owner-controlled directory. Source is an explicit absolute
path to a valid single-file GGUF or structurally recognized Safetensors. The
expected SHA is supplied independently; managed import does not establish native
execution support. Existing unsupported formats remain refused.

```sh
altra catalog-managed-init /absolute/private-parent/models
altra catalog-import /absolute/private-parent/models example new /absolute/model.gguf <trusted-sha256>
altra catalog-list /absolute/private-parent/models
altra catalog-show /absolute/private-parent/models example
altra catalog-history /absolute/private-parent/models example
```

The import response contains `record.revision_sha256`. Use that exact current
revision identity for every mutation:

```sh
altra catalog-copy /absolute/private-parent/models example <current-revision-sha> another
altra catalog-export /absolute/private-parent/models example <current-revision-sha> /absolute/private-parent/export.gguf
altra catalog-import /absolute/private-parent/models example <current-revision-sha> /absolute/new-model.gguf <trusted-new-sha>
altra catalog-remove /absolute/private-parent/models example <current-revision-sha>
altra catalog-rollback /absolute/private-parent/models example <current-or-tombstone-revision-sha> <historical-active-revision-sha>
altra catalog-generate /absolute/private-parent/models example --max-tokens 3 --ids 1 9038 2501
```

- Import streams and hashes bytes with a bounded buffer, checks source identity
  and exact digest, verifies written bytes independently, synchronizes and links
  a new blob without overwriting an existing file. The actual source is never
  renamed or unlinked; a second exact artifact shares the existing private blob.
- Copy creates a new alias sharing the existing verified blob, not another
  allocation. Export writes a real byte-identical copy to a new destination
  outside the managed tree; existing files and symlinked ancestors are refused.
- Every record has a single global sequence and alias-local revision chain.
  Atomic no-replace publication serializes competing writers. A stale expected
  revision is refused, and rollback is a new revision, never a rewritten record.
- Remove publishes a tombstone. The alias disappears from normal listing and
  cannot generate/export until an explicit rollback/new revision. **Physical bytes remain intentionally retained** by default while any historical active revision references them. A separate explicit history release, followed by exact blob reclamation, is the only supported storage removal path below.
- List and history read bounded receipt metadata only, never hash/load weights.
  The two reference counts are computed from immutable history: active alias
  count and total active historical revision count (including current revision).
  Show and export explicitly verify actual bytes. Generation passes the exact
  receipt digest to the native model admission path.
- An interrupted import can leave an unreferenced complete managed blob in the
  private store; no cleanup automatically deletes it. Retrying import reuses
  exact bytes. Orphans that never had a history receipt are not reclaimable by
  this path; they are deliberately left for explicit recovery inspection. If publication durability is uncertain, inspect history before
  retrying. No arbitrary path deletion or implicit cleanup is performed.
- This is local integrity checking under trusted owner-controlled ancestors,
  not authenticity against the owning user or hostile concurrent directory
  replacement. Corrupt/malformed revision logs, bad source or digest, stale
  revision, bad alias, wrong marker and destination collisions fail closed.

Run `python3 tests/verify_managed_catalog.py /absolute/altra /exact/stories15M-q8_0.gguf`
for actual pinned TinyStories import, byte-identical export, distinct inode
proof, shared reference counts, stale revision refusal, logical remove,
history/rollback and native alias generation. All writes/tamper tests use
disposable copies only. Windows ACL qualification is separate; no claim is made.

## Explicit release of history and physical storage

Default remove only tombstones the alias. Reclaim is an irreversible operation
for one exact digest, never automatic or global. A durable history-release record
permanently invalidates all retained historical active revisions for the digest
up to that sequence. It does not delete bytes. A later independent reclaim
command is required.

```sh
altra catalog-list /absolute/private-parent/models
altra catalog-release-history /absolute/private-parent/models <blob-sha> <catalog-head-sha> RELEASE-HISTORY
altra catalog-list /absolute/private-parent/models
altra catalog-reclaim /absolute/private-parent/models <blob-sha> <new-catalog-head-sha> RECLAIM-BLOB
```

Release refuses while any current alias references the blob, stale catalog
heads, missing literal confirmation and incorrect/corrupt artifact identity.
After release, list reports zero retained historical refs and the release
sequence; history shows released revisions as not rollback eligible. Re-importing
the identical digest later does not re-enable released revisions.

Reclaim verifies a separate literal confirmation, exact current catalog head,
durable release record, zero active and retained refs, private exact
content-addressed pathname, single link, stable file identity and full SHA.
It unlinks only that store-owned blob and synchronizes its directory. Missing
already-released bytes are an idempotent result, not an error. It never accepts
an arbitrary filesystem path, and refuses hardlinks, symlinks or damaged bytes.
No source model or unrelated file is touched.

All managed operations use one native nonblocking path lock, held across the
full mutation, verification and physical unlink. A durable release record is
published first; interruption before unlink leaves a released blob for retry,
and interruption after unlink can be retried idempotently. A stale CAS cannot
reclaim a blob imported under a newer alias revision. Existing v1 logs without
release records remain readable; older executables fail closed on new release
records. The filesystem/owner trust boundary remains explicit.

Run `python3 tests/verify_managed_reclaim.py /absolute/altra /exact/stories15M-q8_0.gguf`
for actual disposable physical reclaim, live-ref refusal, hardlink/corruption
refusal, exact CAS, import/reclaim race, and forced termination of a native
process while the lock is held. Test only disposable stores and copies.
