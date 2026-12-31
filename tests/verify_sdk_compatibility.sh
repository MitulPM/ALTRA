#!/usr/bin/env bash
# Reproduce the old/new installed consumer checks with local checkouts only.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "Usage: $0 <checkout-of-17c21e9> <native-altra> <official-tiny-model>" >&2
  exit 2
fi
old="$(realpath "$1")"
binary="$(realpath "$2")"
model="$(realpath "$3")"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/old-source" "$work/new-source"
cp -a "$old/sdk/python/." "$work/old-source/"
cp -a "$root/sdk/python/." "$work/new-source/"
# Never use installed project packages or online build dependencies.
python3 -m pip wheel --no-index --no-deps --no-build-isolation "$work/old-source" -w "$work/wheels"
python3 -m pip wheel --no-index --no-deps --no-build-isolation "$work/new-source" -w "$work/wheels"
for version in 0.0.1 0.0.2; do
  wheel="$work/wheels/altra_client-$version-py3-none-any.whl"
  python3 - "$wheel" "$version" <<'PY'
import email,sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    metadata=email.message_from_bytes(archive.read(next(n for n in archive.namelist() if n.endswith("/METADATA"))))
assert metadata["Version"]==sys.argv[2]
assert not metadata.get_all("Requires-Dist")
PY
  python3 -m pip install --no-index --no-deps --target "$work/$version" "$wheel"
done
PYTHONNOUSERSITE=1 PYTHONPATH="$work/0.0.1" python3 "$old/tests/verify_python_sdk.py" "$binary" "$model"
PYTHONNOUSERSITE=1 PYTHONPATH="$work/0.0.2" python3 "$root/tests/verify_python_sdk.py" "$binary" "$model"
echo "Both installed SDK consumers passed on the same native v1 binary"
