# Development upgrades, format migration and rollback

ALTRA has no published release yet. The following applies to explicitly
installed, unsigned development candidates; it does not authorize a release,
tag, automatic updater or package-manager deployment.

## Compatibility and deprecation

Keep versioned contracts separate: native CLI v1.0 (documented stable verbs
and stdout), native HTTP schema/protocol v1 (authenticated capability
negotiation), independent SDK semver, C ABI major/minor (explicit packed
version and exported `_v1` symbols), and each on-disk format version. Adding
a command or response member does not grant a new supported model/backend
claim. Unknown executable semantics, duplicate/ambiguous fields and
unsupported major versions refuse instead of attempting a lossy fallback.
Do not remove or retype an existing stable field, command, error/status
meaning or ABI name within its major.

Deprecation requires a changelog announcement, explicit compatible
replacement and removal major. Keep a deprecated v1 entry functional
throughout v1 and for at least two subsequent minor releases after
announcement. For an unavoidable security refusal, document the specific
behavior and evidence, rather than guessing a substitute. Breaking CLI/API,
ABI or state changes require a new major/format, an explicitly selected
migration if supported, or a clear refusal and old-version retention
instructions. See [CLI contract](CLI-CONTRACT.md), [HTTP API](HTTP-API.md),
[Python SDK](../sdk/python/README.md), and [C ABI](C-ABI.md).

## Identify the candidate before use

Build ALTRA from an independently verified source revision using the pinned
official BLOOD toolchain. Record the revision and exact executable SHA-256 from the
build witness. A local portable package identifies its constituent binary
and source-file manifest; pass the independently recorded expected binary
digest before packaging and verify the archive digest, each contained file,
source manifest and metadata before extraction. The packager does not
prove its input binary was compiled from the source manifest. This association
comes from the independently controlled build and its receipt, not an
unsigned ZIP or version string. Never replace a previously verified archive
or existing install in place.

Extract old and new archives into separate new private directories. Retain
the old archive, hash, exact source revision, SDK/ABI qualification and
immutable state backup until the candidate's same-artifact workflow and
failure paths pass. Do not change the model weights: the independently
trusted model SHA is part of all qualification. Switch the explicit executable
path only after successful local verification; rollback means selecting the
retained executable with its retained state copy. ALTRA does not silently
change a system PATH, create a global installation, delete another version,
or track a global active release.

## State and format transition contract

| Format / state | Existing behavior and upgrade rule |
| --- | --- |
| Validated single GGUF v2/v3 LE model | Retain immutable original; inspect/verify exact digest, then re-run claimed native graph. Unknown executable semantics refused. Split GGUF can be verified and explicitly merged to a new file; BE and sharded inspection is not native execution. |
| Safetensors | Retain original exact digest; metadata inspection only, never auto-convert/execute. |
| Reference catalog V1 | Continue reading its canonical references. Explicitly migrate each exact, verified model to a new managed catalog using catalog-import. Original reference store and model stay untouched. |
| Managed catalog V1 | Existing pre-release records remain readable. Release/reclaim records are irreversible by design; older executables refuse newer unknown release records. Preserve old state before upgrading, never roll back a post-release active catalog in place. Re-import or restore separately retained artifacts only under explicit owner control. |
| ALTRA_PROFILE_V1 | Continue reading plain profiles. Export/import copies only validated configuration fields; no prompt, credential or execution mode substitution. Unknown format versions refused. |
| Named profile registry + sealed backup V1 | Back up old registry, restore into a new private directory, verify record/revision identities and generated outputs. Rollback to historical settings is a new CAS revision; binary rollback uses a separate untouched old backup. |
| ALTRCP01 dense context | Verify digest, revision, arithmetic mode, shape, extent, checksum and bounds. Reuse the checkpoint only for the exact admitted model/mode; unknown versions refuse. Copy the prior private directory before resuming, which creates new revision files. Never overwrite prior state. |
| ALTRCP02 executable-bound dense context | New snapshots bind the actual executable digest. Read legacy ALTRCP01 only under its documented old identity limits; create new bound snapshots or a monotonic rollback revision. Older binaries refuse V2; retain a separate old backup and executable. Explicit retention/erase is irreversible for released checkpoint revisions. |
| Scoped named/profile metadata | Existing unbound V1 settings stay readable; new scoped records include exact model and observed hardware class. An older executable must not be pointed at newly extended records; use the untouched backup and old binary. |
| Approved preset / calibration certificate | Exact binary/host/model/revision binding invalidates approval after relevant change. Preserve records for audit, create a fresh calibration or explicitly approve a new preset against the upgraded executable. Never rewrite identities or silently apply stale approval. |
| Plan receipt | Redo admission and fit check for the exact current build/model/config. Receipts are estimates, not runtime or quality guarantees; do not transfer a different build's proof by renaming. |

### Explicit copy migration examples

```sh
# Existing reference catalog, independent source model digest already known.
altra catalog-show /private/legacy tiny
altra catalog-managed-init /private/managed-new
altra catalog-import /private/managed-new tiny new /models/tiny.gguf <trusted-model-sha>
# Existing plaintext profile exported by prior executable.
altra profiles-init /private/new-profiles
altra profiles-import /private/new-profiles exact /private/old.altra-profile
# Registry upgrade into a separate restored copy.
old-altra profiles-backup /private/old-profiles /private/sealed-v1-backup
new-altra profiles-restore /private/sealed-v1-backup /private/candidate-profiles
old-altra profiles-restore /private/sealed-v1-backup /private/rollback-profiles
```

Never attempt migration by editing version strings, checksum files,
revision journals or model weights in place. An unsupported future format
requires a reviewed migration implementation that validates the old bytes,
writes only a new format/new destination, compares semantic results and
preserves the original. No unsupported future migration is claimed today.

## Actual qualification procedure

```sh
python3 tests/verify_upgrade_compatibility.py \
  --old-source /verified/old-source --new-source /verified/new-source \
  --old-binary /verified/old-altra --new-binary /verified/new-altra \
  --old-sha <recorded-old-binary-sha> --new-sha <recorded-new-binary-sha> \
  --tiny /models/stories15M-q8_0.gguf --dense /models/LFM2.5-2.6B-Q8_0.gguf
bash tests/verify_sdk_compatibility.sh /verified/old-source /verified/new-altra /models/stories15M-q8_0.gguf
bash scripts/build-c-abi-linux.sh /private/candidate-abi shared
bash /verified/old-source/scripts/verify-c-abi-linux.sh /private/candidate-abi /models/stories15M-q8_0.gguf
```

Run with the pinned official TinyStories and LFM2.5 SHA-256 fixtures already
present, from verified old/current source and binary pairs. The first test
creates and verifies portable archives, exercises old-to-new model/profile
copies and old checkpoints, and runs the retained old binary on a distinct
rollback copy. It refuses unsupported future profile/checkpoint versions.
The SDK check installs two dependency-free wheels offline; the old C consumer
links against the newly built candidate shared library. No actual user state,
network, installation outside disposable directories or published release is
involved. Actual evidence is per native target, artifact and build, not a
blanket guarantee across operating systems, unbuilt library variants or
future incompatible formats.

Malformed or incompatible future checkpoint envelopes are checked before acquiring the new lifecycle lock in a legacy copied directory; the authoritative full read and identity check are repeated under the lock after admission. This preserves the prior unknown-format refusal without creating a new lock artifact in the rejected copy.
