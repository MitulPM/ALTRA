# Explicit checkpoint lifecycle (Linux/POSIX reference)
Ordinary generation remains stateless; no checkpoint directories or conversations are created by default. To opt in, provide a dedicated, existing absolute 0700 directory whose ancestors you control and which contains no symlink components. Keep it on a filesystem that supports durable file and directory sync and atomic no-replace hardlink publication. Windows ACL qualification is not established; do not use this lifecycle there.

```sh
mkdir -m 700 /absolute/private-session
altra lfm-checkpoint-save /absolute/LFM2.5.gguf /absolute/private-session 8 124894
altra checkpoint-list /absolute/private-session
altra lfm-checkpoint-resume /absolute/LFM2.5.gguf /absolute/private-session 1 1 124894
```

The listed inventory includes the exact SHA of each validated snapshot, byte count, revision and an inventory SHA; token IDs and paths are not included. New ALTRCP02 snapshots bind the exact engine executable digest, exact model digest, arithmetic mode, capacity, revision, committed tokens, KV/state and logits, with nested SHA integrity. New files use 0600 permissions, and publication is fsynced and no-replace. Same engine/model/mode are required for reproducibility; state is not claimed portable across hardware or new engine builds. Legacy ALTRCP01 snapshots remain explicit read compatible inside private directories (including old 0644 files), but lack executable identity, so do not claim exact same-build reproducibility. Only the owner-controlled state integrity, not authentication against a malicious owner or hostile concurrent ancestor mutation, is claimed.

A current resume must publish from the newest retained revision; stale branches cannot overwrite or advance the head. Rollback is an explicit restoration of an earlier valid snapshot into a **new monotonic revision**, not destruction of newer snapshots:

```sh
altra lfm-checkpoint-rollback /absolute/LFM2.5.gguf /absolute/private-session 1 <current-inventory-sha>
```

No state is silently evicted. Limits: 32 saved snapshot files, 2 GiB total snapshot payload, 512 MiB per file and 4096 directory entries. Reclaim with explicit, compare-and-set operations:

```sh
altra checkpoint-retain /absolute/private-session <current-inventory-sha> 2
altra checkpoint-erase /absolute/private-session <current-inventory-sha> 1
```

Retention removes oldest revisions first; zero retains none. Each invalidation first publishes a durable tombstone, then unlinks only the exact validated checkpoint path. If interrupted after tombstone publication, the bytes may remain but that revision can no longer load or be republished through normal CLI. Re-list and explicitly erase the same revision to complete cleanup. Retention is individually durable, not a multi-file atomic delete. No unrelated files are deleted. Keep tombstones; removing them out of band defeats the owner-managed invalidation history. This is filesystem unlink, **not cryptographic secure erasure** of backups, SSD media, logs or copies.

The checkpoint payload is sensitive and plaintext; no optional encryption implementation has been qualified. Use an independently configured encrypted private volume if needed. Never upload checkpoints, secrets or prompts to an external service. Export, cloud sync, OS ACL and hostile filesystem recovery are not inferred.
