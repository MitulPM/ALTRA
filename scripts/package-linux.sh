#!/usr/bin/env bash
# Assemble a local Linux x86-64 or ARM64 development archive from an already built binary.
# No release publishing, model weights, downloads, or privileged installation.
set -euo pipefail
if [[ $# != 2 ]]; then
    printf 'usage: %s <built-altra-binary> <new-output-directory>\n' "$0" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
binary="$(realpath -- "$1")"
out="$2"
[[ -f "$binary" && -x "$binary" && "$(uname -s)" == Linux ]] || exit 2
case "$(uname -m)" in x86_64) architecture=x86_64 ;; aarch64) architecture=arm64 ;; *) exit 2 ;; esac
# mkdir, not mkdir -p: never overwrite an existing delivery directory.
mkdir -- "$out"
out="$(realpath -- "$out")"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
stage="$tmp/altra-0.0.1-dev-linux-$architecture"
mkdir -p -- "$stage/bin" "$stage/licenses"
install -m 0755 -- "$binary" "$stage/bin/altra"
install -m 0644 -- "$root/LICENSE" "$root/NOTICE" "$root/docs/IMPLEMENTATION.md" "$stage/"
install -m 0644 -- "$root/docs/licenses/llama.cpp-MIT.txt" "$root/docs/licenses/BLOOD-MIT.txt" "$root/docs/licenses/BLOOD-THIRD-PARTY-NOTICES.md" "$root/docs/licenses/BLOOD-UNICODE-LICENSE.txt" "$root/docs/licenses/Arm-Optimized-Routines-LICENSE.txt" "$stage/licenses/"
"$stage/bin/altra" version
"$stage/bin/altra" status
"$stage/bin/altra" gpu-probe
# Record the source tree and exact packaged binary. The compiler pin is the
# declared build contract; independent compiler reproducibility needs a rebuild.
{
  printf 'format=altra-development-package-v2\n'
  printf 'target=linux-%s\n' "$architecture"
  printf 'declared_blood_toolchain=0.0.28\n'
  printf 'declared_cpu_profile=%s\n' "${ALTRA_BUILD_CPU_PROFILE:-unknown-prebuilt}"
  printf 'model_weights_bundled=false\n'
  printf 'external_gpu_driver=OpenCL_optional\n'
  printf 'external_system_tools=optional_external_comparator_only; package_verification_uses_sha256sum\n'
  printf 'binary_sha256='
  sha256sum "$stage/bin/altra" | cut -d' ' -f1
  printf 'source_manifest_sha256='
  (cd "$root" && find src -maxdepth 1 -type f -name '*.blood' -print0 | sort -z | xargs -0 sha256sum && sha256sum package.blood) | sha256sum | cut -d' ' -f1
  if command -v readelf >/dev/null 2>&1; then
    readelf -d "$stage/bin/altra" | sed -n 's/.*Shared library: \[\(.*\)\]/dynamic_dependency=\1/p' | sort -u
  else
    printf 'dynamic_dependency=unknown_readelf_unavailable\n'
  fi
} > "$stage/BUILD-METADATA"
(
  cd -- "$stage"
  sha256sum bin/altra LICENSE NOTICE IMPLEMENTATION.md BUILD-METADATA licenses/* > SHA256SUMS
)
archive="altra-0.0.1-dev-linux-$architecture.tar.gz"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=ustar -C "$tmp" -cf - "$(basename -- "$stage")" | gzip -n > "$out/$archive"
(cd -- "$out"; sha256sum "$archive" > "$archive.sha256")
printf 'Created local development archive %s/%s\n' "$out" "$archive"
