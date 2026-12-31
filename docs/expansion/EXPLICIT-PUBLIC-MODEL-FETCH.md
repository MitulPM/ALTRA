# Explicit resumable public model acquisition (C04-R2 partial)

The ordinary CPU inference CLI still performs no network acquisition.
On Linux only, a user may explicitly request a pinned **public** official
catalog artifact:

```sh
altra catalog-fetch stories15m-q8 /absolute/private/new-tiny.gguf allow-network
```

This command is experimental. It refuses an unknown catalog ID, mutable
revision, missing consent token, existing destination, unsafe/symlink
destination ancestors, non-Linux OS, or ALTRA_OFFLINE=1. Output filename
must end .gguf. Gated/authenticated models and credentials are **not**
supported by this public command; no environment model tokens, arbitrary external URLs, remote
code or implicit download are accepted. The separate owner-authorized gated
workflow is documented in [GATED-ACQUISITION.md](GATED-ACQUISITION.md). Official host source coordinates,
expected content SHA-256 and exact bytes come from the pinned catalog.

The native BLOOD engine orchestrates state, validation, progress, locking,
disk allocation, digest and publication. TLS uses the explicitly required
system-maintained /usr/bin/curl transport instead of the pinned BLOOD
toolchain's own unaudited TLS package (the latter explicitly warns against
production use). System GNU /usr/bin/df checks available bytes. These tools
are optional acquisition-only host tools, not shipped dependencies or
required for offline inference. No shell, user curl config, .netrc,
credential forwarding or alternative transport fallback is used. No
ambient proxy or custom CA environment is forwarded; direct system-trust
HTTP/1.1 over HTTPS only. Curl is restricted to HTTPS including redirects from pinned HF
origins, with at most four redirects, bounded connect/transfer deadlines,
and exact single-range response/status/body-size checks. Signed redirect
URLs and transport stderr are never exposed in normal logs. Public external acquisition warns when the reviewed curl version floor is unknown or unmet; exact artifact hashes do not establish transport-process safety. See [dependency advisory qualification](../DEPENDENCY-ADVISORY-QUALIFICATION.md). Use a maintained host transport; direct connections may be unavailable in proxy-only environments.

The chosen output parent must prevent group/other modification. A private
adjacent <output>.altra-download directory holds canonical progress bound to
the exact source, SHA and size, an exclusive nonblocking lock and an
unpublished PAYLOAD file. Full artifact space is reserved with the OS
preallocation primitive only when available disk can accommodate the
artifact and another 64 MiB; this margin is checked before every bounded
4 MiB request. Other processes may still consume the safety margin; that
causes refusal, not a guarantee of system-wide reserved free space.

Each received range is held in bounded memory, checked against exact
Content-Range and byte count, written to the preallocated descriptor,
synced and then committed through atomic durable progress publication.
Cancellation (SIGINT/SIGTERM) is polled at chunk boundaries; an in-flight
transport has a bounded timeout, not instantaneous cancellation. The
completed prefix remains resumable by repeating the exact original command.
An uncommitted range is overwritten on retry, not treated as committed.
A full content SHA-256 plus ordinary official GGUF structural header gate
must pass; then a no-replace hardlink atomically publishes the finished
file and parent is synced. Only the known staging payload link is removed;
small progress and lock records remain for diagnosis. No overwrite or
delete of the user's original destination occurs. A failed complete hash
retains staging without a published file; use a new output or explicitly
inspect and remove the matching staging directory before restarting.
An interrupted initialization without valid progress refuses, rather than
guessing or deleting data.

Developer-only transport verification uses
`catalog-fetch-loopback-test` with explicit loopback-test authority, a
numeric 127.0.0.1 port and fixed /fixture path; no redirects or proxy and
at most 64 MiB. The included independent Python server is a disposable
test fixture, not an engine dependency. Public official transfer proof
must be separately recorded; loopback evidence does not establish HTTPS
compatibility, and neither establishes gated-model access.

The frozen bundle remains **PARTIAL** until actual authorized gated model
access, broader platform support, and external transport/security
qualification are established.

The separate gated command retains this public workflow without forwarding credentials. Its synthetic authenticated transport qualification is documented separately; actual authorized gated-provider acceptance remains a distinct verification requirement.
