# Local Debian development package

The development-only `altra-dev_0.0.1~dev.1_amd64.deb` artifact is an
ordinary Debian binary package assembled from an **exact observed native
compiler build**, not a new compiler invocation, script-based runtime, model
bundle, package-manager repository or signed public release. Linux ARM64
packaging is expressed by the same architecture checks, but this package lane
has actual amd64 evidence only. No package or OS dependency is installed
automatically; this helper needs Python 3, the host's `readelf` and
`dpkg-deb` only while building the package.

Create a package from a trusted observed build and independent trusted
SHA-256 values for that executable and its compiler receipt:

```sh
python3 scripts/package-deb.py \
  --source /exact/source/tree \
  --binary /exact/build/altra \
  --binary-sha256 <trusted-native-binary-sha256> \
  --build-provenance /exact/build/BUILD-PROVENANCE.json \
  --provenance-sha256 <trusted-observed-receipt-sha256> \
  --build-log /exact/build/build.log \
  --output-directory /new/private/package-dir
```

A host-optimized candidate requires explicit `--allow-host-optimized`. This
does not qualify a CPU ISA floor or justify distributing that candidate to
older computers. The output directory must be new. The packager verifies the
actual observed build receipt, original compiler-archive pin, source tree,
dependency inventory, binary, build log and license hashes before creating
the archive. It never executes the binary while packaging, uses no network,
and writes no model or cache. Fixed payload, root-owner archive metadata,
zero timestamps and one gzip thread support deterministic packaging of the
same input. It embeds the exact compiler receipt and log along with
the source manifest, license notices, dependency inventory and ELF dependency
contract; all payload files carry SHA-256, and Debian's conventional md5sums
are provided for package-manager integrity bookkeeping, not for authentication.

The placeholder `local-build@invalid.example` maintainer is intentionally not
a public support identity. This local package is not submitted to Debian or a
package repository. Its receipt and independently authenticated outer digest
bind the package's bytes; it is not signed by the existing portable-candidate
envelope or any official release key. Use the separate signed portable
candidate flow for signed local promotion until a Debian package signature
and genuine installation lifecycle are independently qualified.

## Rootless inspection and execution

Obtain the package digest from a trusted independent channel; a sibling hash
downloaded from the same source is not independent trust. With an explicit,
new private destination only:

```sh
# First compare the observed digest to your trusted independent digest.
sha256sum /local/altra-dev_0.0.1~dev.1_amd64.deb
dpkg-deb --info /local/altra-dev_0.0.1~dev.1_amd64.deb
mkdir -m 700 /new/private/altra-deb
dpkg-deb --extract /local/altra-dev_0.0.1~dev.1_amd64.deb /new/private/altra-deb
(cd /new/private/altra-deb && sha256sum -c usr/share/doc/altra-dev/SHA256SUMS)
/new/private/altra-deb/usr/bin/altra version
/new/private/altra-deb/usr/bin/altra doctor --json
```

This is extraction, not system installation, dependency resolution, package
database configuration, PATH modification or entry into an apt repository.
The package contains only one executable plus documentation, with no
maintainer scripts, triggers, SDK, model weights or optional GPU driver. To
remove the private extracted copy, remove only its explicitly chosen directory
after checking that it contains no user data. Keep models/caches elsewhere.

## Actual runtime dependency discovery

The packager's ELF checks refuse non-native architecture, unknown interpreter,
RPATH/RUNPATH, unreviewed required libraries, unknown glibc symbol-version
requirements and inconsistent RELR linkage. For the tested S42 Linux x64
candidate, the required dynamic library is `libc.so.6`, the numeric symbol
maximum is GLIBC_2.34, and `GLIBC_ABI_DT_RELR` raises the conservative
dependency declaration to **libc6 >= 2.36**. This is supported by the upstream
[glibc 2.36 release announcement](https://sourceware.org/pipermail/libc-alpha/2022-August/141193.html)
and the upstream [GLIBC_ABI_DT_RELR implementation](https://sourceware.org/pipermail/glibc-cvs/2022q2/078142.html).
The S42 tested host used glibc 2.41. S78 exact hosted x64 generic compiler
ELFs (both raw floor build and observed package build) add `libm.so.6`,
with only the old math ABI symbol requirement GLIBC_2.2.5, alongside
the separately validated libc/RELR requirement above. Both DSOs belong to the
same official Debian libc6 package ([bookworm amd64](https://packages.debian.org/bookworm/amd64/libc6/filelist),
[trixie amd64](https://packages.debian.org/trixie/amd64/libc6/filelist)).
Accordingly, the package dependency remains **libc6 >= 2.36** for those
ELFs. The contract admits only this x64 math ABI or the original libc-only
case; unknown DSOs, other math ABI versions, and ambiguous bindings are
refused. S78 native glibc 2.36/2.31 container execution behavior was observed
on x64 and ARM64, but the x64 aggregate ELF gate and package-manager
transaction remained held pending this contract's hosted qualification.
The ARM64 aggregate gate passed, with numerical declared minimum 2.34,
no RELR, actual positive 2.36 and negative 2.31.
An ELF tag alone cannot establish kernel, optional driver or CPU feature
compatibility. `doctor --json` reports the actual host and runtime probe;
a failing binary cannot run its own doctor, so compare package metadata before
attempting execution. For an incompatible loader/ISA, obtain or build a
qualified generic CPU candidate on an appropriate target, rather than
overriding the dynamic-loader's version checks.

## Verification

Use the independent witness with an exact observed source and build:

```sh
python3 tests/verify_deb_package.py \
  --packager scripts/package-deb.py --source /exact/source/tree \
  --binary /exact/build/altra --provenance /exact/build/BUILD-PROVENANCE.json \
  --log /exact/build/build.log --tiny /exact/stories15M-q8_0.gguf \
  --output /new/verification.json
```

It checks two byte-identical native package archives, actual `dpkg-deb`
control and payload members and all checksums, actual unprivileged extraction,
exact installed binary identity, real native doctor and TinyStories output,
six fail-closed cases for the optimized candidate, and unchanged source
binary/receipt/log/model/private cache. It also attempts an actual
`dpkg --unpack` transaction in a fresh **separate private root and package
database**, no triggers or maintainer scripts. On the tested unprivileged
host the transaction safely refused root-ownership changes and the isolated
status remained not-installed. Do not mistake that for package-manager
installation acceptance. Full administrative apt/dpkg installation,
configuration/removal, ARM64 Debian packaging, other package managers,
OCI/service delivery, older OS/ISA and optional drivers remain unqualified.

## Disposable apt/dpkg qualification lane

The hosted `debian-managed-qualification.yml` prepares an independently observed generic native candidate and exact development .deb. It pins the reviewed Docker Official Python/Debian image manifest and config, checks the runner's package database before and after, then uses only a disposable network-none root container with a minimal capability grant, no host package database/home mounts, and read-only source/inputs. The exact local package's control and full payload hashes are rechecked, apt's no-download install plan must contain only ALTRA, genuine apt install must reach dpkg status install ok installed, and the installed native binary runs as UID65534 with exact Tiny IDs and doctor identity. Actual apt purge must remove all payload and restore the complete installed package inventory while the separate model and cache are unchanged. Local actual host guard refuses before package or model access. Full manager hosted acceptance is pending; no owner install, package signature, production publication or oldest-OS claim.
