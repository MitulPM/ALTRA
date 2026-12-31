#!/usr/bin/env bash
# Only used as uid 65534 inside the isolated, network-disconnected Fedora builder.
set -euo pipefail
test "$(id -u)" -eq 65534
test -f /.dockerenv
export HOME=/tmp/altra-rpm-home GNUPGHOME=/tmp/altra-rpm-home/gnupg
export SOURCE_DATE_EPOCH=1704067200 LC_ALL=C
umask 022
mkdir -p "$GNUPGHOME" /tmp/altra-out
chmod 700 "$GNUPGHOME"
test "$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}' rpm-build)" = 6.0.2-1.fc44.x86_64
test "$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}' rpm-sign)" = 6.0.2-1.fc44.x86_64
test "$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}' gnupg2)" = 2.4.9-16.fc44.x86_64
(cd /proof && sha256sum --check --strict INPUT-SHA256SUMS)
for suffix in a b; do
  top="/tmp/altra-rpmbuild-$suffix"
  mkdir -p "$top"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
  rpmbuild -bb --define "_topdir $top" --define "_sourcedir /proof" \
    --define "_buildhost altra-local-development-proof" \
    --define "use_source_date_epoch_as_buildtime 1" --define "clamp_mtime_to_source_date_epoch 1" \
    /proof/altra.spec
  rpmfile="$top/RPMS/x86_64/altra-local-rpm-proof-0.0.1-1.dev.x86_64.rpm"
  test -f "$rpmfile"
  cp "$rpmfile" "/tmp/altra-out/$suffix.rpm"
done
a_sha=$(sha256sum /tmp/altra-out/a.rpm | cut -d' ' -f1)
b_sha=$(sha256sum /tmp/altra-out/b.rpm | cut -d' ' -f1)
test "$a_sha" = "$b_sha"
mv /tmp/altra-out/a.rpm /tmp/altra-out/unsigned.rpm
rm /tmp/altra-out/b.rpm
cp /tmp/altra-out/unsigned.rpm /tmp/altra-out/signed.rpm
# Entirely disposable signing key, created AFTER container networking was
# disconnected. Export only the public certificate and signed local artifact.
gpg --batch --pinentry-mode loopback --passphrase '' --quick-gen-key 'ALTRA disposable RPM proof <local-proof@invalid.example>' rsa3072 sign 0
fingerprint=$(gpg --batch --with-colons --list-secret-keys | awk -F: '$1=="fpr"{print $10;exit}')
[[ "$fingerprint" =~ ^[A-F0-9]{40}$ ]]
gpg --batch --armor --export "$fingerprint" >/tmp/altra-out/local-proof.pub
test -s /tmp/altra-out/local-proof.pub
rpmsign --define "_openpgp_sign gpg" --key-id "$fingerprint" --addsign /tmp/altra-out/signed.rpm
test "$(sha256sum /tmp/altra-out/signed.rpm | cut -d' ' -f1)" != "$a_sha"
printf '%s\n' "$fingerprint" >/tmp/altra-out/fingerprint.txt
rpm -qa --qf '%{NAME}-%{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n' | LC_ALL=C sort >/tmp/altra-out/builder-inventory.txt
rpm -q rpm-build rpm-sign gnupg2 gnupg2-gpg-agent gnupg2-gpgconf gnupg2-keyboxd >/tmp/altra-out/direct-tools.txt
echo "ALTRA_UNSIGNED_REPRODUCIBLE_SHA=$a_sha"
# No private key is exported, copied, persisted or used for release.
