#!/usr/bin/env bash
set -euo pipefail
[[ $# -eq 2 && "$(uname -s)" = Darwin && "$(uname -m)" = arm64 ]] || exit 2
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(cd -- "$1" && pwd -P)"
model="$(cd -- "$(dirname -- "$2")" && pwd -P)/$(basename -- "$2")"
[[ "$(shasum -a 256 "$model" | cut -d' ' -f1)" = 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 ]] || exit 2
(cd "$out" && shasum -a 256 -c SHA256SUMS)
cmp "$root/include/altra_abi.h" "$out/include/altra_abi.h"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
if [[ -f "$out/lib/libaltra.dylib" && ! -e "$out/lib/libaltra.a" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_consumer.c" "$out/lib/libaltra.dylib" -Wl,-rpath,"$out/lib" -pthread -lm -o "$tmp/consumer"
  python3 "$root/tests/verify_c_abi_shared.py" "$out/lib/libaltra.dylib" "$model"
elif [[ -f "$out/lib/libaltra.a" && ! -e "$out/lib/libaltra.dylib" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_consumer.c" "$out/lib/libaltra.a" -pthread -lm -o "$tmp/consumer"
else
  exit 2
fi
"$tmp/consumer" "$model"
"$tmp/consumer" null
"$tmp/consumer" overlap
