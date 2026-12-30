#!/usr/bin/env bash
# Assemble a local Linux x86-64 development archive from an already built binary.
# No release publishing, model weights, downloads, or privileged installation.
set -euo pipefail
if [[ $# != 2 ]]; then
    printf 'usage: %s <built-altra-binary> <new-output-directory>\n' "$0" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
binary="$(realpath -- "$1")"
out="$2"
[[ -f "$binary" && -x "$binary" && "$(uname -m)" == x86_64 && "$(uname -s)" == Linux ]] || exit 2
# mkdir, not mkdir -p: never overwrite an existing delivery directory.
mkdir -- "$out"
out="$(realpath -- "$out")"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
stage="$tmp/altra-0.0.1-dev-linux-x86_64"
mkdir -p -- "$stage/bin" "$stage/licenses"
install -m 0755 -- "$binary" "$stage/bin/altra"
install -m 0644 -- "$root/LICENSE" "$root/NOTICE" "$root/docs/IMPLEMENTATION.md" "$stage/"
install -m 0644 -- "$root/docs/licenses/llama.cpp-MIT.txt" "$stage/licenses/"
"$stage/bin/altra" version
"$stage/bin/altra" status
"$stage/bin/altra" gpu-probe
(
  cd -- "$stage"
  sha256sum bin/altra LICENSE NOTICE IMPLEMENTATION.md licenses/llama.cpp-MIT.txt > SHA256SUMS
)
archive="altra-0.0.1-dev-linux-x86_64.tar.gz"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=ustar -C "$tmp" -cf - "$(basename -- "$stage")" | gzip -n > "$out/$archive"
(cd -- "$out"; sha256sum "$archive" > "$archive.sha256")
printf 'Created local development archive %s/%s\n' "$out" "$archive"
