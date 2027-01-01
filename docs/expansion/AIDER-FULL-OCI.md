# Exact Aider full official Python image candidate

S85 authenticated Aider evidence verified all 108 offline wheel pins and 107
dependencies, but the first actual git version probe failed because system Git
was absent in the official slim image. Two other Git version probes were
refused for changed environment; the remaining uname request still had
unreviewed argv. No native request or named-host response was accepted.

The optional hosted qualification only uses Docker Official Library Python
3.12.16-trixie, full Linux/amd64 image, with exact identities checked from the
[official Docker registry](https://registry-1.docker.io/v2/library/python/manifests/3.12.16-trixie)
and [official repo-info](https://github.com/docker-library/repo-info/blob/master/repos/python/remote/3.12-trixie.md):

- Index: sha256:6a5147c10864953ec4f0bfb231392018cf6eef451f6226a1355f8009864d4a31.
- Platform manifest: sha256:389e902ef17f72e4f0675962b09a07e584f26fab3d15f927926cade9dfcfa6c4.
- Image config: sha256:19cb58cb84890aba5904110d918126bfed5be047d20a0ac3e2d4f1daf96bd6d2.

Actual registry response bytes were independently hashed. Index/platform
manifest digests matched official Docker-Content-Digest response headers and
the exact config bytes matched the manifest config-digest field. Official
repo-info confirms matching platform digests, Python3.12.16 and buildpack
layer installing git. The full image has additional distro tooling and
dependencies; no blanket advisory/license/SBOM coverage is claimed and
nothing from the image is distributed by ALTRA.

No host package install. The same exact wheel lock, loopback-only nonroot
UID65534, read-only root/input mounts, no capabilities, no-new-privileges,
bounded memory/process counts and no real credentials remain mandatory.
The hosted witness checks Python3.12.16 x64 ABI, Debian trixie identity and
literal root-owned nonwritable executable /usr/bin/git and /usr/bin/uname
identities, records their hashes, and does not execute either in preflight.
The existing Aider audit remains unchanged: only exact git version metadata
under its independent strict gate is eligible, no arbitrary commands, tools,
other git invocations, environment changes or uname execution. Missing or
incompatible host tools remain held; actual native answer acceptance requires
the same separate end-to-end positive receipt.
