#!/usr/bin/env bash
# Only in the pinned network-none disposable Nix OCI.
set -euo pipefail
test -f /.dockerenv
test "$(id -u)" = 0
export NIX_CONFIG=$'experimental-features = nix-command\nsubstituters =\nfallback = false\nsandbox = false\nbuild-users-group ='
test "$(nix --version)" = 'nix (Nix) 2.36.1'
(cd /proof && sha256sum --check --strict INPUT-SHA256SUMS)
test "$(sha256sum /model.gguf | cut -d' ' -f1)" = "$ALTRA_MODEL_SHA"
test "$(sha256sum /proof/patchelf | cut -d' ' -f1)" = "$ALTRA_PATCHER_SHA"
bash_bin=$(readlink -f "$(command -v bash)")
core=$(dirname "$(dirname "$(readlink -f "$(command -v cp)")")")
loader=$(/proof/patchelf --print-interpreter "$bash_bin")
libdir=$(dirname "$loader")
glibc=$(dirname "$libdir")
test -f "$loader";test -f "$libdir/libc.so.6"
case "$loader" in /nix/store/*/lib/ld-linux-x86-64.so.2) ;; *) exit 2;; esac
echo "ALTRA_LOADER=$loader"
echo "ALTRA_LIBC=$("$loader" --version | head -n1)"
input=$(nix-store --add /proof/payload)
patcher=$(nix-store --add /proof/patchelf)
# Explicit preexisting image closure and exact immutable input, no nixpkgs
# import, flakes, channels, fetchers, IFD, or substituters.
cat >/tmp/altra.nix <<EOF
derivation {
  name = "altra-local-dev-proof-0.0.1";
  system = "x86_64-linux";
  builder = (builtins.storePath "$(dirname "$(dirname "$bash_bin")")") + "/bin/bash";
  args = [ "-e" "-c" ''
    export PATH=\${builtins.storePath "$core"}/bin
    mkdir -p "\$out/bin" "\$out/share/altra-local-dev-proof"
    cp -r \${builtins.storePath "$input"}/. "\$out/share/altra-local-dev-proof/"
    cp "\$out/share/altra-local-dev-proof/altra" "\$out/bin/altra"
    chmod 755 "\$out/bin/altra"
    \${builtins.storePath "$patcher"} --set-interpreter \${builtins.storePath "$glibc"}/lib/ld-linux-x86-64.so.2 --set-rpath \${builtins.storePath "$glibc"}/lib "\$out/bin/altra"
  '' ];
}
EOF
out=$(nix-build --no-out-link /tmp/altra.nix)
test -x "$out/bin/altra"
test "$(/proof/patchelf --print-interpreter "$out/bin/altra")" = "$loader"
test "$(/proof/patchelf --print-rpath "$out/bin/altra")" = "$libdir"
test "$(sha256sum "$out/share/altra-local-dev-proof/altra" | cut -d' ' -f1)" = "$ALTRA_BINARY_SHA"
(cd "$out/share/altra-local-dev-proof" && sha256sum --check --strict SHA256SUMS)
nix-store --verify-path "$out"
nix-store --query --references "$out" | grep -Fx "$glibc"
profile=/tmp/altra-private-profile
test ! -e "$profile"
nix-env --profile "$profile" --install "$out"
nix-env --profile "$profile" --query --out-path | grep -F "$out"
test "$(readlink -f "$profile/bin/altra")" = "$out/bin/altra"
echo "$out" >/tmp/altra-out
echo "ALTRA_INSTALLED=$out"
