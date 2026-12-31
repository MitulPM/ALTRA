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
