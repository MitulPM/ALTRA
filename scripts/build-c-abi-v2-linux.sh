#!/usr/bin/env bash
# Development-only separate ABI library: v1 remains source/header/export stable.
set -euo pipefail
[[ $# -ge 1 && $# -le 2 && "$(uname -s)" == Linux ]] || { echo "usage (Linux): $0 <new-output-dir> [shared|static]" >&2; exit 2; }
kind="${2:-shared}"
case "$kind" in
  shared) emit=cdylib; lib=libaltra_v2.so ;;
  static) emit=staticlib; lib=libaltra_v2.a ;;
  *) exit 2 ;;
esac
case "$(uname -m)" in
  x86_64) expected='blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)' ;;
  aarch64) expected='blood 0.0.28 (#cfa97bf2, store vintage #b6a0044a)' ;;
  *) echo 'Linux x86-64 or ARM64 required' >&2; exit 2 ;;
esac
[[ "$(blood --version)" == "$expected" ]] || { echo 'Pinned BLOOD compiler required' >&2; exit 2; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -- "$1"
out=$(realpath -- "$1")
mkdir -- "$out/include" "$out/lib" "$out/licenses"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
python3 "$root/scripts/stage-c-abi-v2.py" "$root" "$stage"
export BLOOD_OFFLINE=1
cd -- "$stage"
blood build --emit "$emit" --rt-prefix altra_v2 --emit-header "$out/include/altra_abi_v2.h" -o "$out/lib/$lib"
cmp -- "$root/include/altra_abi_v2.h" "$out/include/altra_abi_v2.h" || { echo "v2 header drift" >&2; exit 1; }
cp -- "$root/LICENSE" "$root/NOTICE" "$root/docs/C-ABI-V2.md" "$out/"
install -m 0644 -- "$root/docs/licenses/llama.cpp-MIT.txt" "$root/docs/licenses/BLOOD-MIT.txt" "$root/docs/licenses/BLOOD-THIRD-PARTY-NOTICES.md" "$root/docs/licenses/BLOOD-UNICODE-LICENSE.txt" "$root/docs/licenses/Arm-Optimized-Routines-LICENSE.txt" "$out/licenses/"
(cd "$out"; sha256sum "lib/$lib" include/altra_abi_v2.h LICENSE NOTICE C-ABI-V2.md licenses/* > SHA256SUMS)
