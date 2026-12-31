#!/usr/bin/env bash
# Experimental native macOS ARM64 v2 shared/static package, no weights.
set -euo pipefail
[[ $# -eq 2 && "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "usage (macOS ARM64): $0 <new-output-dir> shared|static" >&2; exit 2; }
case "$2" in
  shared) emit=cdylib; lib=libaltra_v2.dylib ;;
  static) emit=staticlib; lib=libaltra_v2.a ;;
  *) exit 2 ;;
esac
[[ "$(blood --version)" == 'blood 0.0.28 (#43475fb3, store vintage #b6a0044a)' ]] || { echo 'Pinned macOS BLOOD required' >&2; exit 2; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -- "$1"
out=$(cd -- "$1" && pwd -P)
mkdir "$out/include" "$out/lib" "$out/licenses"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
python3 "$root/scripts/stage-c-abi-v2.py" "$root" "$stage"
export BLOOD_OFFLINE=1
cd -- "$stage"
blood build --emit "$emit" --rt-prefix altra_v2 --emit-header "$out/include/altra_abi_v2.h" -o "$out/lib/$lib"
cmp "$root/include/altra_abi_v2.h" "$out/include/altra_abi_v2.h"
cp "$root/LICENSE" "$root/NOTICE" "$root/docs/C-ABI-V2.md" "$out/"
cp "$root/docs/licenses/"{llama.cpp-MIT.txt,BLOOD-MIT.txt,BLOOD-THIRD-PARTY-NOTICES.md,BLOOD-UNICODE-LICENSE.txt,Arm-Optimized-Routines-LICENSE.txt} "$out/licenses/"
(cd "$out"; shasum -a 256 "lib/$lib" include/altra_abi_v2.h LICENSE NOTICE C-ABI-V2.md licenses/* > SHA256SUMS)
