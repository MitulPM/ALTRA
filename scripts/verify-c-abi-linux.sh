#!/usr/bin/env bash
# Independent foreign-caller smoke against a locally built ABI and real GGUF.
# Caller supplies an existing local official fixture; this never downloads it.
set -euo pipefail
if [[ $# != 2 ]]; then printf 'usage: %s <ABI-build-dir> <local-TinyStories-Q8-model>\n' "$0" >&2; exit 2; fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(realpath -- "$1")"
model="$(realpath -- "$2")"
[[ -f "$model" && -f "$out/include/altra_abi.h" ]] || exit 2
[[ "$(sha256sum -- "$model" | cut -d' ' -f1)" == 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 ]] || { printf 'Pinned official TinyStories model required\n' >&2; exit 2; }
(cd -- "$out" && sha256sum -c SHA256SUMS)
cmp -- "$root/include/altra_abi.h" "$out/include/altra_abi.h"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
if [[ -f "$out/lib/libaltra.so" && ! -e "$out/lib/libaltra.a" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_consumer.c" -L"$out/lib" -laltra -pthread -lm -Wl,-rpath,"$out/lib" -o "$tmp/consumer"
elif [[ -f "$out/lib/libaltra.a" && ! -e "$out/lib/libaltra.so" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_consumer.c" "$out/lib/libaltra.a" -pthread -lm -ldl -o "$tmp/consumer"
else
  printf 'Expected exactly one ABI library type\n' >&2; exit 2
fi
ulimit -c 0
"$tmp/consumer" "$model"
"$tmp/consumer" null
"$tmp/consumer" overlap
