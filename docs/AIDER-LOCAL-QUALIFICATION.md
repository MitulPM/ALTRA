# Aider named-host qualification boundary

The current official Aider distribution is `aider-chat==0.86.2`, from
the [official PyPI release metadata](https://pypi.org/pypi/aider-chat/0.86.2/json).
The non-yanked Python wheel is 377,009 bytes, SHA-256
`64f6a0c66c9f4633ad9f479bca3e64ebcba02b9da03c6b604b74a44736b2416e`.
The applicable release manifest requires 107 exact dependency versions on
the observed CPython 3.12 host. Only 13 match; 64 are absent and 30 differ.
The exact official Linux-compatible wheel metadata for just nine required
large dependencies totals 106,128,506 compressed bytes before extraction,
the remaining 85 missing or incompatible versions, or compiler headroom.
The measured temporary filesystem free space was 167,882,752 bytes. No
package payload or dependency was downloaded or installed.

A safer independent qualification also requires a real loopback-only
network namespace. Current environment interface enumeration was refused
with EPERM; the preflight therefore refused `--run` with exit 2 before
reading a model, spawning the agent or issuing any HTTP. Prior native
OpenCode isolation evidence remains separate; Codex namespace startup
remains blocked; Claude Code sign-in and Cline/Continue remain unqualified.
No Aider compatibility claim follows from this metadata/preflight.

## Reproducible future read-only ask witness

Official documentation supports
[OpenAI-compatible API endpoints](https://aider.chat/docs/llms/openai-compat.html),
[ask mode](https://aider.chat/docs/usage/modes.html),
[one-shot and safety-related CLI options](https://aider.chat/docs/config/options.html),
and [advanced unknown-model metadata/settings](https://aider.chat/docs/config/adv-model-settings.html).

In a disposable Linux test environment with only loopback networking,
sufficient space and no real credentials or private files, resolve and
verify all official exact wheel hashes before installing offline in a
fresh isolated Python environment. Do not install older/mismatched
dependencies or omit mandatory pinned packages to force this qualification.
Keep the full wheel lock, verified wheelhouse and exact runtime versions.
Run the preflight first:

```sh
python3 tests/qualify_aider_local.py --preflight docs/aider-official-metadata.json
```

If the actual dependencies and loopback-only TCP preflight both pass,
provide a complete official hash lock and wheelhouse in an externally
isolated disposable environment:

```sh
python3 tests/qualify_aider_local.py --run docs/aider-official-metadata.json \
  "$ALTRA_BIN" "$PINNED_QWEN_GGUF" "$FULL_OFFICIAL_LOCK" "$WHEELHOUSE"
```

The prepared harness is **not yet executed against Aider**. It uses the
official ask mode and one-shot CLI with no Git/commits/lint/test/web
dispatch or analytics, exact native model alias and synthetic local key.
Only a read-only disposable canary is available. Its guarded proxy permits
only non-streaming Chat Completions for that exact model and forwards
request bytes unmodified to the native bounded 512/480/32 profile. It
records actual native status, error code, usage and digests, requires a
genuine native answer and unchanged fixture, and preserves failed client
startup, transport or context/schema outcomes as negative evidence.
The Python audit hook is defense in depth, **not** an OS security boundary;
run only inside a disposable environment that also excludes arbitrary
network access, real credentials, and private filesystem data. The
guard denies agent command execution, nonapproved socket/DNS, and
out-of-scope Python writes; if a third-party startup insists on one of
those operations, retain the refusal instead of weakening safeguards.

This first witness deliberately qualifies no edit/command/tool behavior.
A successful native answer would establish a narrow real Aider read-only
local workflow; a provider schema or context refusal would instead
identify the actual adapter gap. General named-host compatibility remains
partial until real external harnesses are qualified.

## Disposable hosted offline install and exact wire witness

The separate workflow `.github/workflows/aider-docker-qualification.yml`
prepares actual official wheel data for the frozen Aider release and all
107 applicable CPython 3.12/Linux dependency requirements (108 distributions
including Aider). It compares the main release metadata with the tracked
publisher record; every selected non-yanked wheel must have compatible
Python/ABI/platform tags, an exact pinned version, a files.pythonhosted.org
HTTPS URL, byte count and publisher SHA-256 from the official PyPI release
endpoint. Redirects, source distributions, extra unpinned dependencies and
oversized wheelhouses are refused. The completed wheel lock is retained,
not the packages themselves. Package acquisition is not installation,
runtime qualification, or vulnerability clearance.

The runner separately proves the same freshly built native Qwen binary and
exact model on the 481-token no-head prefill workflow. The nonroot Docker
container rechecks that receipt and model/binary identity before offline
wheel installation and `pip check`. Its official Python 3.12.16 image
manifest/configuration are the reviewed exact pins from the OpenCode
qualification. Root and input mounts are read-only, capability set empty,
NNP enabled and real network isolation verified. A bounded disposable
runtime tmpfs permits loading the official native Python wheel libraries;
there is no host home, repository or credential mount.

The existing official Aider `--chat-mode ask --no-git --no-stream --read`
attachment workflow runs through the stricter 768-token ALTRA profile only
after the same-build proof. The actual provider request is never rewritten;
model, auth, route, declared tools and stream mode remain guarded, and
native parser constraints are authoritative. A bounded handler drain
distinguishes a delivered response before actual CLI exit from a late
diagnostic result. Acceptance requires actual successful native HTTP,
native prompt/usage agreement, actual CLI exit zero and visible answer 7,
unchanged public canary, zero audit refusals, and no tools or fallback.
The hook is still defense in depth, not an OS security boundary.

This is a prepared hosted witness, not a claim of Aider operation. A
missing compatible publisher wheel, inconsistent dependency closure,
startup/ABI refusal, actual unsupported provider request, deadline or
answer mismatch remains a material held result. No named-host write/tool
qualification, broader model support, package redistribution, or release
trust claim follows from a passing read-only fixture.

Security qualification note (S75): the actual exact top-level `aider-chat==0.86.2` OSV response has four active advisory IDs representing two CVEs ([receipt](evidence/aider-s75-osv-single.json)); GitHub advisory records identify [architect-mode code injection](https://github.com/advisories/GHSA-7w7m-v5vp-w699) and [AWS metadata SSRF](https://github.com/advisories/GHSA-hchg-qm84-cj9p), with no patched version reported. This historical compatibility witness is confined to isolated read-only ask mode, synthetic fixture data, no credentials, network-none, no architect mode or cloud fallback. The external client and its dynamically resolved wheel closure are not a security-qualified or bundled ALTRA dependency, nor a recommendation for use on owner repositories.

Actual [S75 hosted run](https://github.com/MitulPM/ALTRA/actions/runs/53056843395) exact artifact was independently extracted and matched receipt hashes. The 108 selected wheels (125,519,775 bytes) and same-build long native proof passed. Offline pip install exited1; no Aider launch or native forwarded requests. [Held receipt](evidence/aider-s75-hosted-held.json), [verified artifact](evidence/aider-s75-artifact-verification.json). No security or named-host acceptance.

Actual S78 held retry identified `storage-capacity` during offline pip install, not missing selected packages or dependency conflicts; all 108 exact wheel pins remained unchanged, no client launch. S79 gives only the existing non-executable private temporary filesystem a 1 GiB limit instead of 256 MiB, retains the total 4 GiB memory cap and 2 GiB runtime mount, and samples private mount free bytes during installation. No relaxation of credentials, networking, hashes or nonroot isolation. [Held actual receipt](evidence/aider-s78-hosted-held.json). New real result pending.

Actual S79 hosted installed all 108 exact distributions and pip-check passed after bounded temp capacity fix. Actual Aider started but exited1 after four write-audit denials, no forwarded native request or answer. [Held receipt](evidence/aider-s79-hosted-held.json). Next rerun collects only fixed write-region/flag/origin categories (no raw paths or secrets), preserves unchanged audit restrictions and fixture identity.

S80 exact hosted offline wheel install and pip check passed (107 exact dependencies). The real Aider process was held before its first native request: four literal /dev/null O_RDWR opens were denied. S82 allows only that exact Linux char device (major 1, minor 3), the observed read/write mode with harmless descriptor flags, and no create/truncate/append. Counts permitted sink opens separately; all other outside-fixture writes, nonapproved process and network controls remain unchanged. The named-host test and advisory holds are not yet cleared. [Exact receipt](evidence/aider-s80-hosted-held.json).
