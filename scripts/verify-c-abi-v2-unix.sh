#!/usr/bin/env bash
# Native same-host C11/ctypes Tiny v2 proof. No publication.
set -euo pipefail
[[ $# -eq 3 ]] || { echo "usage: $0 <package-dir> <Tiny-model> <native-cli>" >&2; exit 2; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
out=$(cd -- "$1" && pwd -P)
model=$(cd -- "$(dirname -- "$2")" && pwd -P)/$(basename -- "$2")
cli=$(cd -- "$(dirname -- "$3")" && pwd -P)/$(basename -- "$3")
case "$(uname -s):$(uname -m)" in
  Linux:x86_64|Linux:aarch64) hash=(sha256sum); shared=libaltra_v2.so ;;
  Darwin:arm64) hash=(shasum -a 256); shared=libaltra_v2.dylib ;;
  *) exit 2 ;;
esac
[[ "$("${hash[@]}" "$model" | cut -d' ' -f1)" == 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 ]]
(cd "$out"; "${hash[@]}" -c SHA256SUMS)
cmp "$root/include/altra_abi_v2.h" "$out/include/altra_abi_v2.h"
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
if [[ -f "$out/lib/$shared" && ! -e "$out/lib/libaltra_v2.a" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_v2_consumer.c" "$out/lib/$shared" -Wl,-rpath,"$out/lib" -pthread -lm -o "$tmp/consumer"
  python3 "$root/tests/verify_c_abi_v2.py" "$out/lib/$shared" "$model" "$cli"
elif [[ -f "$out/lib/libaltra_v2.a" && ! -e "$out/lib/$shared" ]]; then
  cc -std=c11 -O2 -Wall -Wextra -Werror -I"$out/include" "$root/tests/c_abi_v2_consumer.c" "$out/lib/libaltra_v2.a" -pthread -lm -o "$tmp/consumer"
else
  exit 2
fi
"$tmp/consumer" "$model"
