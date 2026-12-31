#!/usr/bin/env bash
# macOS ARM64 reference ABI; no installation, network or model weights.
set -euo pipefail
[[ $# -eq 2 && "$(uname -s)" = Darwin && "$(uname -m)" = arm64 ]] || { echo "usage (macOS ARM64): $0 <new-output-dir> shared|static" >&2; exit 2; }
case "$2" in
  shared) emit=cdylib; lib=libaltra.dylib ;;
  static) emit=staticlib; lib=libaltra.a ;;
  *) exit 2 ;;
esac
version="$(blood --version)"
[[ "$version" = 'blood 0.0.28 (#43475fb3, store vintage #b6a0044a)' ]] || { echo "Pinned BLOOD macOS build required" >&2; exit 2; }
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -- "$1"
out="$(cd -- "$1" && pwd -P)"
mkdir "$out/include" "$out/lib" "$out/licenses"
export BLOOD_OFFLINE=1
cd "$root"
blood build --emit "$emit" --rt-prefix altra_v1 --emit-header "$out/include/altra_abi.h" -o "$out/lib/$lib"
cmp "$root/include/altra_abi.h" "$out/include/altra_abi.h"
cp LICENSE NOTICE docs/C-ABI.md "$out/"
cp docs/licenses/{llama.cpp-MIT.txt,BLOOD-MIT.txt,BLOOD-THIRD-PARTY-NOTICES.md,BLOOD-UNICODE-LICENSE.txt,Arm-Optimized-Routines-LICENSE.txt} "$out/licenses/"
(
  cd "$out"
  printf 'format=altra-c-abi-v1\ntarget=macos-arm64\nmode=%s\ntoolchain=%s\nmodel_weights_bundled=false\n' "$2" "$version" > BUILD-METADATA
  shasum -a 256 "lib/$lib" include/altra_abi.h LICENSE NOTICE C-ABI.md BUILD-METADATA licenses/* > SHA256SUMS
)
