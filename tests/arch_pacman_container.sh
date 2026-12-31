#!/usr/bin/env bash
# Executed ONLY inside the pinned disposable offline Arch container.
set -euo pipefail
pkg=/proof/package.pkg.tar.gz
name=altra-local-dev-proof
doc=/usr/share/$name
test "$(id -u)" -eq 0
test -f /.dockerenv
grep -q '^ID=arch$' /etc/os-release
test ! -e /usr/bin/altra
if pacman -Q "$name"; then exit 2; fi
# No trust-policy changes. The unmodified official distribution policy
# must independently permit this explicit local unsigned development file.
echo "ALTRA_LOCAL_SIGLEVEL=$(pacman-conf LocalFileSigLevel | tr '\n' ' ')"
echo "ALTRA_PACMAN_NOEXTRACT=$(pacman-conf NoExtract | tr '\n' ' ')"
echo "ALTRA_PACMAN_VERSION=$(pacman -Q pacman)"
echo "ALTRA_GLIBC_PACKAGE=$(pacman -Q glibc)"
echo "ALTRA_GLIBC_RUNTIME=$(getconf GNU_LIBC_VERSION)"
test "$(sha256sum "$pkg" | cut -d' ' -f1)" = "$ALTRA_PACKAGE_SHA"
test "$(sha256sum /model.gguf | cut -d' ' -f1)" = "$ALTRA_MODEL_SHA"
# Wrong external package digest refuses independent pinned preflight.
if printf '%s  %s\n' "$(printf '%064d' 0)" "$pkg" | sha256sum --check --status; then exit 2; fi
echo "ALTRA_WRONG_PACKAGE_SHA_REFUSED=true"
pacman -Q > /tmp/before
pacman -Qip "$pkg"
pacman -Qlp "$pkg"
# File collision must refuse rather than overwrite an existing file/database.
printf 'retain pre-existing conflict sentinel\n' >/usr/bin/altra
if pacman -U --noconfirm "$pkg" >/tmp/conflict.log 2>&1; then cat /tmp/conflict.log; exit 2; fi
cat /tmp/conflict.log
grep -q 'exists in filesystem' /tmp/conflict.log
test "$(cat /usr/bin/altra)" = 'retain pre-existing conflict sentinel'
if pacman -Q "$name"; then exit 2; fi
pacman -Q > /tmp/after-conflict
test -s /tmp/before
test -s /tmp/after-conflict
before_sha=$(sha256sum /tmp/before | cut -d' ' -f1)
conflict_sha=$(sha256sum /tmp/after-conflict | cut -d' ' -f1)
test "$before_sha" = "$conflict_sha"
rm /usr/bin/altra # only this disposable test's own sentinel
echo "ALTRA_FILE_CONFLICT_REFUSED=true"
# Actual package-manager transaction: no --nodeps, no --overwrite, no
# signature disabling or host filesystem mount.
pacman -U --noconfirm "$pkg"
pacman -Q "$name"
pacman -Qk "$name"
test -f "$doc/SHA256SUMS"
(cd / && sha256sum --check --strict "$doc/SHA256SUMS")
test "$(sha256sum /usr/bin/altra | cut -d' ' -f1)" = "$ALTRA_BINARY_SHA"
test "$(pacman -Qoq /usr/bin/altra)" = "$name"
test "$(stat -c '%u:%g:%a' /usr/bin/altra)" = "0:0:755"
echo "ALTRA_INSTALLED_PACKAGE=$(pacman -Q "$name")"
# Native execution as unprivileged uid/gid inside the private container.
run_native() { setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs /usr/bin/altra "$@"; }
test "$(run_native version)" = "ALTRA 0.0.1 (development build)"
doctor=$(run_native doctor --json --model /model.gguf)
ids=$(run_native run-ids /model.gguf 8 1 9038 2501 | paste -sd, -)
echo "ALTRA_DOCTOR=$doctor"
echo "ALTRA_IDS=$ids"
pacman -R --noconfirm "$name"
if pacman -Q "$name"; then exit 2; fi
test ! -e /usr/bin/altra
test ! -e "$doc"
pacman -Q > /tmp/after-remove
test -s /tmp/after-remove
remove_sha=$(sha256sum /tmp/after-remove | cut -d' ' -f1)
test "$before_sha" = "$remove_sha"
echo "ALTRA_PACMAN_REMOVE_BASELINE_RESTORED=true"
test "$(sha256sum /model.gguf | cut -d' ' -f1)" = "$ALTRA_MODEL_SHA"
