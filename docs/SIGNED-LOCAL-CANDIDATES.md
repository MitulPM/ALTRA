# Detached signed local development candidates

The optional `scripts/signed-portable.py` lifecycle adds a detached Ed25519 envelope to the existing unsigned portable archive and native immutable candidate journal. It never publishes, tags, downloads or creates a release identity. It accepts an explicit local operator key, exact source checkout and previously reviewed qualification receipt/log. The key must be owner-private, single-link, regular, and is never copied into the envelope. OpenSSL is an optional independent build-time signer. The native BLOOD engine independently verifies the detached signature over exact manifest bytes using an explicitly supplied raw trusted public key. It does not load a private key, accept a key claimed by the envelope, or authorize model execution.

The envelope contains canonical manifest, signature, CycloneDX 1.6 document (exact file hashes and **declared** build/test inputs), dependency inventory and reviewed receipt/log. It binds exact archive bytes, binary SHA, source manifest, compiler declaration, license file hashes, SBOM/inventory hashes, reviewed baseline and qualification evidence. It compares the supplied source checkout with the archive's source manifest before signing. It does not certify reproducible compiler output, complete OS-transitive dependencies, representative model quality, official trust roots or public release status.

From an owner-private directory, sign with an independently provisioned local Ed25519 test key:

```sh
python scripts/signed-portable.py sign --archive /private/altra.zip \
  --source /verified/exact-source --private-key /private/local-ed25519.pem \
  --receipt /private/reviewed.receipt --log /private/qualification.log \
  --envelope /private/new-envelope
```

The signing result prints the raw public key; distribute/compare that key via an independent trusted channel. Do not trust a key merely because it accompanies an archive. Each of the following commands requires the same explicit archive/envelope/trusted verifier binary and public key:

```sh
python scripts/signed-portable.py verify --archive /private/altra.zip \
  --envelope /private/new-envelope --native /trusted/altra --public-key TRUSTED_RAW_HEX
```

Use `stage`, `promote`, or `rollback` with `--store /private/candidate-store --head EXACT_HEAD_SHA` to perform existing native compare-and-swap operations only after verifying the detached envelope and exact receipt. The ordinary unsigned candidate journal remains separately available; its entries do not become signed just because this wrapper exists. Use `install --destination /private/new-install` to install the exact verified archive into a new private path. The internal archive remains unsigned, while `SIGNED-INSTALL.json` records detached verification from the independent trusted key.

Use `uninstall --destination /private/exact-install --confirm-preserve-model-cache` to explicitly remove **only** the exact verified installed copy. The operation requires the exact signed envelope/archive, exact receipts and all installed files/directories to match; extra data, symlinks, hard links, changed bytes, ownership or modes are refused before deletion. It uses anchored directory descriptors and only deletes known files, not a recursive directory sweep. Model/cache files outside the installation remain untouched; extra data inside the install blocks uninstall. Concurrent same-owner filesystem mutation is not supported; if interrupted, inspect the remaining private directory, never automatically delete arbitrary files.

The signed wrapper is currently POSIX-only and requires OpenSSL for signing and a trusted native verifier for verification. The independent disposable witness uses two real prebuilt native candidates and their exact source trees, fresh unrelated Ed25519 keys, exact model generation, tamper/wrong-key/no-overwrite refusal, native historical rollback and owner-explicit uninstall. No production key or publication is created. A complete release SBOM, reproducible compiler build provenance, production signing and broader installers remain separate.
