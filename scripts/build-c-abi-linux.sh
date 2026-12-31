#!/usr/bin/env bash
# Offline local ABI build, no model files, root installation or publication.
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 ]]; then printf 'usage: %s <new-output-dir> [shared|static]\n' "$0" >&2; exit 2; fi
kind="${2:-shared}"
case "$kind" in
  shared) emit=cdylib; lib=libaltra.so ;;
  static) emit=staticlib; lib=libaltra.a ;;
  *) printf 'Unknown ABI library kind\n' >&2; exit 2 ;;
esac
[[ "$(uname -s)" == Linux ]] || { printf 'Linux required\n' >&2; exit 2; }
case "$(uname -m)" in
  x86_64) architecture=x86_64; expected='blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)' ;;
  aarch64) architecture=arm64; expected='blood 0.0.28 (#cfa97bf2, store vintage #b6a0044a)' ;;
  *) printf 'Linux x86_64 or ARM64 required\n' >&2; exit 2 ;;
esac
version="$(blood --version)"
[[ "$version" == "$expected" ]] || { printf 'Pinned BLOOD build required: %s\n' "$expected" >&2; exit 2; }
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
# Refuse a preexisting output directory, including symlinks.
mkdir -- "$1"
out="$(realpath -- "$1")"
mkdir -- "$out/include" "$out/lib" "$out/licenses"
export BLOOD_OFFLINE=1
cd -- "$root"
blood build --emit "$emit" --rt-prefix altra_v1 --emit-header "$out/include/altra_abi.h" -o "$out/lib/$lib"
cmp -- "$root/include/altra_abi.h" "$out/include/altra_abi.h" || { printf 'ABI header drift: update contract and version before packaging\n' >&2; exit 1; }
install -m 0644 -- "$root/LICENSE" "$root/NOTICE" "$root/docs/C-ABI.md" "$out/"
install -m 0644 -- "$root/docs/licenses/llama.cpp-MIT.txt" "$root/docs/licenses/BLOOD-MIT.txt" "$root/docs/licenses/BLOOD-THIRD-PARTY-NOTICES.md" "$root/docs/licenses/BLOOD-UNICODE-LICENSE.txt" "$root/docs/licenses/Arm-Optimized-Routines-LICENSE.txt" "$out/licenses/"
(
  cd -- "$out"
  printf 'format=altra-c-abi-v1\ntarget=linux-%s\nmode=%s\ntoolchain=%s\nmodel_weights_bundled=false\n' "$architecture" "$kind" "$version" > BUILD-METADATA
  sha256sum "lib/$lib" include/altra_abi.h LICENSE NOTICE C-ABI.md BUILD-METADATA licenses/* > SHA256SUMS
)
printf 'Built ALTRA ABI %s: %s\n' "$kind" "$out"
