# Named execution profiles (native BLOOD, development)

This command family stores local execution **defaults**, not prompts, paths, credentials, model weights, or shell commands. A named profile can be used for a particular hardware/model/workload by explicit selection. It does not yet certify that hardware/model identity or automatically choose a profile. Only the already-supported ALTRA_PROFILE_V1 options are persisted.

## Quick start

Choose an absolute, physical path under a trusted parent that is not group/other-writable. The registry must not exist and must not be located within an existing registry. The native private-mode and no-symlink checks are POSIX only; the registry refuses Windows until ACL/reparse-point qualification is available.

```sh
altra profiles-init /absolute/private/profiles
altra profiles-create /absolute/private/profiles quiet_cpu exact
altra profiles-list /absolute/private/profiles
altra profiles-show /absolute/private/profiles quiet_cpu
```

The create/show/list receipt contains `revision_sha256`. Use the current full lowercase SHA on every write or selected configuration execution:

```sh
altra profiles-effective /absolute/private/profiles quiet_cpu CURRENT_SHA \
  --model /absolute/model.gguf --max-tokens 8 --ids 1
altra generate --named-profile /absolute/private/profiles quiet_cpu CURRENT_SHA \
  --model /absolute/model.gguf --max-tokens 8 --ids 1
```

Precedence is **explicit CLI > named saved defaults > ordinary defaults**. Effective output is redacted: mode, context, max tokens and requested worker count with each source, not the model path or token IDs. Hardware admission and worker clamping still occur in ordinary generation. Unsupported/stale/incompatible named profiles fail closed; to use ordinary defaults, explicitly omit the named profile. Existing `--config` and `config-save/show/clone` behavior remains unchanged.

## Lifecycle

- `profiles-import DIR NEW_NAME INPUT.altra-profile`: create from validated canonical config, removing comments/formatting.
- `profiles-edit DIR NAME CURRENT_SHA INPUT.altra-profile`: replace settings with the next immutable revision.
- `profiles-clone DIR NAME CURRENT_SHA NEW_NAME`: copy the active profile to a fresh name.
- `profiles-export DIR NAME CURRENT_SHA NEW.altra-profile`: publish a new canonical private file; never overwrite or write into a registry.
- `profiles-history DIR NAME`: inspect immutable ordered revisions.
- `profiles-show DIR NAME [REVISION]`: inspect current or historical revision.
- `profiles-remove DIR NAME CURRENT_SHA`: append a logical tombstone; old versions remain.
- `profiles-rollback DIR NAME CURRENT_SHA HISTORICAL_REVISION`: append a new active revision using a prior active revision. Works after tombstone removal. Cannot roll a profile back to a tombstone.
- `profiles-backup DIR NEW_BACKUP_DIR`: copy an exact verified log snapshot, then seal it with record count/head SHA. Sealed backups are read-only through the registry commands.
- `profiles-restore BACKUP_DIR NEW_REGISTRY_DIR`: verify the completion seal and all record bytes, then restore into a new writable registry. Never overwrite an existing registry. An interrupted incomplete backup is not accepted as a complete restore source.

## Integrity and limits

The registry stores a maximum 1,024 sequential canonical immutable records; names are lowercase ASCII letters/digits and interior hyphens/underscores, up to 48 bytes. Each record binds its previous global and named revision hashes. The current head is derived from the bounded contiguous log, not a mutable pointer. Publication writes and syncs a private temporary file, verifies the bytes and anchor, then uses an atomic kernel no-replace link to the next sequence. Contending writers cannot both publish the same sequence. A stale conflict requires re-reading the current history. No automatic deletion of user profile/history files.

An operation can link the next record but encounter a subsequent sync/cleanup failure. In that case its receipt explicitly reports the failure and returns nonzero; re-read before retrying. No claim of storage immunity against a malicious registry owner or external manual deletion/rewriting. Owner-only mode checks and no-follow/ancestor checks reject unsupported paths; platform-wide ACL/signing/Windows support remains unqualified.
