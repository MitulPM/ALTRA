# ALTRA portable development packages

A native CPU executable can be distributed independently of its model
weights or optional SDK. This is a local, unsigned development archive
format, not a public release or a package-manager installation.

Supported native packaging targets: Linux x64/ARM64, macOS ARM64 and
Windows x64. The build tool operates on the exact already built native
binary plus license notices and source/build manifests. The archive
contains one executable and documentation, no model, external backend
SDK, Python or Node runtime. The Python script is only a build-time
packager/test consumer; ALTRA execution is native BLOOD.

Build two identical archives from the same binary and verify them:

```sh
python scripts/package-portable.py /absolute/compiled/altra /new/output-dir
python tests/verify_portable_package.py --packager scripts/package-portable.py \
  --binary /absolute/compiled/altra --model /exact/stories15M-q8_0.gguf \
  --output /new/verification.json
```

On Windows use a fully qualified path to `altra.exe`. Verify the
archive SHA-256 before extraction, and every contained file against
`SHA256SUMS`. The verifier rejects links, nonregular entries, path
traversal, duplicate entries, unexpected binary/model payloads and
changed hashes. Extract into a new private directory; on Linux/macOS
preserve executable mode or set it explicitly for `bin/altra`.
On Windows run `bin/altra.exe`. Run `version` and `doctor --json`
before choosing a model. No install in a privileged directory or
automatic model acquisition is performed.

`BUILD-METADATA.json` binds the archive to the exact binary and source
manifest, declares the compiler version, and makes unsigned/unpublished
status explicit. Deterministic compression of the same binary does not
claim reproducible compiler output or signatures. Existing model/cache
files are not touched; uninstalling this portable copy means removing its
extracted directory. Do not erase model directories implicitly.

Actual Linux x64, [Mac ARM64](https://github.com/MitulPM/ALTRA/actions/runs/52922609684) and [Windows x64](https://github.com/MitulPM/ALTRA/actions/runs/52922609682) two-archive same-binary reproducibility and fresh installed TinyStories exact token generation passed; Linux ARM64 previously passed native tar archive qualification. Windows ARM64/macOS x64 remain
unqualified. No package-manager, GPU installation or release claim.

For one-command installation of an exact local archive, use the optional
standard-library installer from a trusted checkout. Obtain the SHA-256 from
a trusted independent channel (not merely the downloaded sibling manifest):

```sh
python3 scripts/install-portable.py /local/altra-0.0.1-dev-linux-x64.zip \
  --sha256 <trusted-64-hex-digest> --destination /home/me/altra-dev
```

The destination's parent must already exist; the installer refuses any
existing destination, checks its disk reserve, the archive SHA, exact supported
target and version, fixed regular-file allowlist and every member hash before
creating a private directory. It writes an explicit completion receipt last.
Models and cache are neither downloaded nor modified. It does not execute the
binary, modify PATH, install dependencies, require administrator elevation or
claim signatures. Run the installed native executable directly; the optional
Python installer is not a native inference dependency. For an eventual
published ALTRA release, an explicit `--download` opt-in accepts only a pinned
HTTPS ALTRA GitHub release ZIP and a bounded official GitHub asset redirect;
there is no public release or live download qualification yet. A killed
installation may leave an incomplete private directory; it is never reused or
overwritten automatically. Delete only that incomplete installation directory
if confirmed disposable.

For upgrade/rollback, keep the previous verified archive and state separate.
Use [the upgrade and format migration contract](UPGRADE-COMPATIBILITY.md)
to verify old model/profile exports, checkpoint state and compatibility
before selecting a new local executable; unsigned package metadata alone
cannot prove the relationship between a binary and source checkout.
