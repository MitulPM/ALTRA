# Shareable named model presets (C29-R6)

An operator can explicitly approve the current revision of a named local
CPU profile for an exact official catalog model on an observed hardware
class with a specific executable. Approval snapshots all four execution
knobs (mode, context, requested workers, maximum generated tokens), and
does not guess missing defaults. The snapshot is canonical JSON with the
named revision digest, full model and executable SHA-256, an observed
hardware-class digest and toolchain pin. It includes no registry name,
alias, path, credential, prompt, input token, hostname, device serial or
raw host observations. It is a user-approved configuration, not a
signature, numerical/performance certificate, or claim of arbitrary
model/backend compatibility.

## Ordinary local workflow

Use a private absolute directory. The config is full and explicit:

```text
ALTRA_PROFILE_V1
mode=scalar
context=128
threads=1
max-tokens=3
```

```sh
altra profiles-init /private/profiles
altra profiles-import /private/profiles local_name /private/input.altra-profile
# Use the full current revision SHA returned by profiles-import.
# Use the author-published SHA for an exact model from catalog-official.
altra profile-preset-approve /private/profiles local_name CURRENT_REVISION /private/model.gguf MODEL_SHA > /private/new-approved.json
sha256sum /private/new-approved.json
# Share only the JSON and its exact SHA through a trusted channel.
altra profile-preset-check /private/new-approved.json PRESET_SHA /private/model.gguf
altra profile-preset-run /private/new-approved.json PRESET_SHA /private/model.gguf 1
```

The approve command writes only stdout; choose a fresh output with shell
noclobber if preserving previous output. The check and run commands refuse
changed preset bytes, unrecognized shape or fields, different full model
digest, executable digest or observed hardware class (including affinity
mask), or unavailable Linux identity. Ordinary native generation retains
its own model, numerical-mode and context admission checks; no hidden
fallback, network calls, or override of snapshot knobs. Requested workers
are still subject to ordinary host admission/clamping. No automatic
application. Preset integrity depends on the externally verified snapshot
SHA; SHA is not an authenticity signature.

A new approval requires the current active registry revision, and checks
that revision again after hashing. The transferred snapshot remains an
immutable explicitly approved revision even if the source registry later
changes. It is not a live revocation service; recipients must choose updated
approved snapshots where appropriate. No registry or model is modified by
approval, check or run.

The implementation reuses the existing redacted doctor and exact observed
CPU calibration identity contract. Physical GPU and non-Linux hardware
identity are unqualified; unavailable identity refuses. This is a narrow
CPU sharing workflow, distinct from auto-profile selection and cross-OS
profile-store ACL qualification.

Independent actual acceptance test:
```sh
python3 tests/verify_approved_preset.py /absolute/altra /absolute/stories15M-q8_0.gguf
```
