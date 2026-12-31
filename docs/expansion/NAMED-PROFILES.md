# Named execution profiles (native BLOOD, development)

This command family stores local execution **defaults**, not prompts, paths, credentials, model weights, or shell commands. Named profiles can remain generic or bind to an exact model artifact SHA, observed CPU hardware class SHA and bounded usage label. Bound scope is immutable per revision and checked at admission; explicit scoped selection is available without claiming tuning quality. The ALTRA_PROFILE_V1 settings format remains backward-compatible for generic profiles; scoped files additionally contain a complete identity triple.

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

Precedence is **explicit CLI > named saved defaults > ordinary defaults**. Effective output is redacted: mode, context, max tokens and requested worker count with each source, not the model path or token IDs. Hardware admission and worker clamping still occur in ordinary generation. Unsupported/stale/incompatible named profiles fail closed; to use ordinary defaults, explicitly omit the named profile or use the scoped selector with the explicit no-match defaults policy below. Existing `--config` and `config-save/show/clone` behavior remains unchanged.

## Exact scoped profile selection

Bind an existing active named profile at an explicit current revision. The
model is a local absolute path and the expected model SHA is independently
supplied. ALTRA fingerprints its exact bytes and derives a redacted observed
hardware class from CPU/architecture, ISA, affinity, kernel and host limits.
A changed model or hardware observation cannot reuse the binding. Usage is a
user-chosen lowercase slug (e.g. `interactive`, `batch`, `quiet`) up to
32 bytes; no command, path, prompt or secret is stored.

```sh
altra profiles-bind /absolute/private/profiles quiet_cpu CURRENT_SHA /absolute/model.gguf MODEL_SHA interactive
altra profiles-select /absolute/private/profiles interactive /absolute/model.gguf MODEL_SHA refuse
altra profiles-run /absolute/private/profiles interactive /absolute/model.gguf MODEL_SHA refuse --max-tokens 8 --ids 1
altra profiles-run /absolute/private/profiles interactive /absolute/model.gguf MODEL_SHA defaults --max-tokens 8 --ids 1
```

Selection uses exact current model, hardware and usage. Only a unique
matching active revision is eligible; no guessing, wildcard or name-based
fallback. An absent match under `refuse` is rejected. The separately
explicit `defaults` policy uses ordinary defaults **only when no compatible
active scope exists**, recording the choice in its selection receipt. Wrong
digest, unavailable hardware identity, ambiguous matches, malformed registry,
stale selected revision and downstream model/mode/fit refusal never fall back.
`profiles-run` delegates to the same native generate path with exact digest
and named revision, supporting raw IDs and normal input/output flags; do not
repeat model or SHA arguments. Text generation uses the same bound admission.
No profile is automatically installed, chosen without explicit scope, or
certified for performance.

Binding creates an immutable revision with optional canonical fields:
`model-sha256`, `hardware-sha256`, `usage`. They must occur together, so
partially specified identities fail closed. Generic old files are unchanged.
A bound profile's ordinary `generate --named-profile` and exported
`generate --config` both verify actual hardware/model identity and bind
the expected digest, even when `--sha256` is omitted. Numeric CLI overrides
remain ephemeral and may not change scope. Editing defaults preserves the
same identity triple; explicitly `profiles-bind` to change scope. Clone,
export, import, backup, restore and rollback preserve the bound profile
bytes exactly. A cloned profile with duplicate scope is an ambiguity until
one is removed/rebound. Scope is observed only on Linux, and unqualified
platforms fail closed; no Windows ACL or GPU qualification is implied.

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

Actual scoped lifecycle verification:

```sh
python3 tests/verify_scoped_profiles.py /absolute/altra /exact/stories15M-q8_0.gguf
```

The test needs two available Linux CPU-affinity classes and the independently
pinned TinyStories file. It uses only disposable registries and checks exact
real generation, same-count different affinity selection, ordinary text path,
ambiguous and incompatible identity refusal, explicit missing-scope defaults,
bound export, unsaved CLI overrides, immutable backup/restore/rollback and
corruption refusal. No model weights or user profiles are modified.
