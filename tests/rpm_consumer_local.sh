#!/usr/bin/env bash
set -Eeuo pipefail
trap 'rc=$?; echo "RPM proof failed at line $LINENO (exit $rc): $BASH_COMMAND" >&2' ERR
# Root only within a private network-none disposable Fedora consumer.
test "$(id -u)" -eq 0
test -f /.dockerenv
grep -q '^ID=fedora$' /etc/os-release
name=altra-local-rpm-proof
doc=/usr/share/doc/$name
state=/tmp/altra-rpm-state
inventory() { rpm -qa --qf '%{NAME}-%{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n' | LC_ALL=C sort; }
keys() { rpmkeys --list 2>&1 | LC_ALL=C sort; }
# Strengthen verification on every explicit package transaction; never
# relax the image policy or write a system configuration file.
strict_rpm() { rpm --define "_pkgverify_level all" "$@"; }
strict_keys() { rpmkeys --define "_pkgverify_level all" "$@"; }
digest() { sha256sum "$1" | cut -d' ' -f1; }
if [[ "$1" = install ]]; then
  test ! -e /usr/bin/altra
  if rpm -q "$name"; then exit 2; fi
  mkdir "$state"
  inventory >"$state/before"
  keys >"$state/keys-before"
  test -s "$state/before"
  default_policy=$(rpm --eval '%{_pkgverify_level}')
  echo "ALTRA_RPM_IMAGE_SIGNATURE_POLICY=$default_policy"
  case "$default_policy" in digest|signature|all) ;; *) exit 2;; esac
  test "$(strict_rpm --eval '%{_pkgverify_level}')" = all
  echo "ALTRA_RPM_SIGNATURE_POLICY=all"
  echo "ALTRA_RPM_HOST=$(rpm -q rpm)"
  echo "ALTRA_RPM_GLIBC=$(rpm -q glibc)"
  echo "ALTRA_RPM_GLIBC_RUNTIME=$(getconf GNU_LIBC_VERSION)"
  test "$(digest /proof/signed.rpm)" = "$ALTRA_SIGNED_SHA"
  test "$(digest /proof/unsigned.rpm)" = "$ALTRA_UNSIGNED_SHA"
  test "$(digest /proof/local-proof.pub)" = "$ALTRA_PUB_SHA"
  test "$(digest /model.gguf)" = "$ALTRA_MODEL_SHA"
  if printf '%064d  %s\n' 0 /proof/signed.rpm | sha256sum --check --status; then exit 2; fi
  # Unmodified RPM 6 signature policy must independently refuse both the
  # exact unsigned development RPM and signed RPM without the local key.
  if strict_rpm -i /proof/unsigned.rpm >/tmp/unsigned.log 2>&1; then cat /tmp/unsigned.log; exit 2; fi
  cat /tmp/unsigned.log
  grep -Ei 'signature|verification|not trusted|not signed' /tmp/unsigned.log
  if strict_rpm -i /proof/signed.rpm >/tmp/untrusted.log 2>&1; then cat /tmp/untrusted.log; exit 2; fi
  cat /tmp/untrusted.log
  grep -Ei 'signature|verification|not trusted|nokey|not signed|not available' /tmp/untrusted.log
  if rpm -q "$name"; then exit 2; fi
  test ! -e /usr/bin/altra
  inventory >"$state/after-refusals";test "$(digest "$state/before")" = "$(digest "$state/after-refusals")"
  echo "ALTRA_UNSIGNED_AND_UNKNOWN_KEY_REFUSED=true"
  fp=$(cat /proof/fingerprint.txt);[[ "$fp" =~ ^[A-F0-9]{40}$ ]]
  rpmkeys --import /proof/local-proof.pub
  keys | grep -i "$fp"
  strict_keys --checksig /proof/signed.rpm
  strict_rpm -i /proof/signed.rpm
  installed=$(rpm -q "$name")
  echo "ALTRA_RPM_PACKAGE=$installed"
  rpm -V "$name"
  test "$(rpm -qf --qf '%{NAME}' /usr/bin/altra)" = "$name"
  test "$(stat -c '%u:%g:%a' /usr/bin/altra)" = "0:0:755"
  test "$(digest /usr/bin/altra)" = "$ALTRA_BINARY_SHA"
  (cd / && sha256sum --check --strict "$doc/SHA256SUMS")
  test "$(digest "$doc/SHA256SUMS")" = "$ALTRA_SUMS_SHA"
  # Reinstall of already-installed exact package without --replacepkgs
  # must fail and preserve the installed executable (no silent overwrite).
  if strict_rpm -i /proof/signed.rpm >/tmp/duplicate.log 2>&1; then cat /tmp/duplicate.log; exit 2; fi
  grep -Ei 'already installed' /tmp/duplicate.log
  test "$(digest /usr/bin/altra)" = "$ALTRA_BINARY_SHA"
  rpm -V "$name"
  echo "ALTRA_RPM_DUPLICATE_REFUSED=true"
elif [[ "$1" = remove ]]; then
  fp=$(cat /proof/fingerprint.txt)
  rpm -e "$name"
  if rpm -q "$name"; then exit 2; fi
  test ! -e /usr/bin/altra
  test ! -e "$doc"
  rpmkeys --erase "$fp"
  inventory >"$state/after";keys >"$state/keys-after"
  test "$(digest "$state/before")" = "$(digest "$state/after")"
  test "$(digest "$state/keys-before")" = "$(digest "$state/keys-after")"
  test "$(digest /model.gguf)" = "$ALTRA_MODEL_SHA"
  echo "ALTRA_RPM_BASELINE_RESTORED=true"
else exit 2
fi
