#!/bin/sh
# Must run exclusively in the dedicated disposable, network-none container.
set -eu
test "${ALTRA_DISPOSABLE_FLOOR_WITNESS:-}" = 1
test -e /.dockerenv
test "$(id -u)" -ne 0
test "$(ls /sys/class/net)" = lo
test "$(awk '/^CapEff:/ {print $2}' /proc/self/status)" = 0000000000000000
test "$(awk '/^NoNewPrivs:/ {print $2}' /proc/self/status)" = 1
awk '$5=="/" {if ($6 !~ /^ro(,|$)/) exit 1; found=1} END {if (!found) exit 1}' /proc/self/mountinfo
awk '$5=="/inputs" {if ($6 !~ /^ro(,|$)/) exit 1; found=1} END {if (!found) exit 1}' /proc/self/mountinfo
test ! -e /dev/dri && test ! -e /dev/kfd && test ! -e /dev/nvidia0 && test ! -e /dev/nvidiactl && test ! -e /dev/nvidia-uvm
/sbin/ldconfig -p > /evidence/ldconfig.txt
! grep -Ei 'lib(OpenCL|cuda|nvidia|vulkan|hsa-runtime|ze_loader|hip)' /evidence/ldconfig.txt
test ! -e /etc/OpenCL/vendors
getconf GNU_LIBC_VERSION > /evidence/libc.txt
uname -m > /evidence/machine.txt
uname -r > /evidence/kernel.txt
sha256sum /inputs/altra /inputs/tiny.gguf > /evidence/hashes.txt
test "$(sha256sum /inputs/altra | cut -d ' ' -f 1)" = "$2"
test "$(sha256sum /inputs/tiny.gguf | cut -d ' ' -f 1)" = 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6
case "$1" in
  positive)
    test "$(cat /evidence/libc.txt)" = 'glibc 2.36'
    # Record resolved dependency names inside the same nonroot, driverless,
    # network-none positive container; no host ldd of an executable.
    case "$(uname -m)" in
      x86_64) loader=/lib64/ld-linux-x86-64.so.2 ;;
      aarch64) loader=/lib/ld-linux-aarch64.so.1 ;;
      *) exit 2 ;;
    esac
    "$loader" --list /inputs/altra > /evidence/loader-list.txt
    /inputs/altra doctor --json > /evidence/doctor.json
    /inputs/altra run-ids /inputs/tiny.gguf 8 1 9038 2501 > /evidence/ids.txt
    printf '%s\n' 263 931 29892 727 471 263 2217 7826 > /tmp/expected
    cmp /tmp/expected /evidence/ids.txt
    set +e
    /inputs/altra generate --model /inputs/tiny.gguf --sha256 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 --max-tokens 8 --backend opencl --device gpu --ids 1 9038 2501 > /evidence/gpu.out 2> /evidence/gpu.err
    rc=$?
    set -e
    test "$rc" = 2 && test ! -s /evidence/gpu.out
    echo "$rc" > /evidence/gpu.exit
    if test "$(uname -m)" = x86_64; then
      /inputs/altra process-isa-check baseline > /evidence/isa-baseline.json
      set +e
      GLIBC_TUNABLES=glibc.cpu.hwcaps=-AVX,-AVX2,-FMA,-F16C /inputs/altra process-isa-check avx > /evidence/isa-masked.json
      rc=$?
      set -e
      test "$rc" = 2; echo "$rc" > /evidence/isa-masked.exit
    fi
    ;;
  negative)
    test "$(cat /evidence/libc.txt)" = 'glibc 2.31'
    set +e
    /inputs/altra version > /evidence/loader.out 2> /evidence/loader.err
    rc=$?
    set -e
    test "$rc" != 0 && test ! -s /evidence/loader.out
    grep -E "version .GLIBC_([0-9.]+|ABI_DT_RELR). not found" /evidence/loader.err
    echo "$rc" > /evidence/loader.exit
    ;;
  *) exit 2 ;;
esac
sha256sum -c /evidence/hashes.txt
printf '%s\n' 'container checks passed' > /evidence/isolation.txt
