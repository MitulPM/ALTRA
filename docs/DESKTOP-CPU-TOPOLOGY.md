# Desktop native CPU topology observation

The native `altra doctor --json` exports a new `desktop_cpu_topology`
object on Windows and macOS, separate from the already established Linux
affinity-scoped runtime floor. Linux exports null for this desktop-only
field. This is read-only OS-visible **system** topology, not a per-process
CPU entitlement, physical hardware identity, benchmark, compiled ISA floor
or accelerator admission. It does not change worker scheduling, clocks,
affinity or resource admission.

## Windows x64 / ARM64 source contract

The new guarded Win32 interfaces are
[GetActiveProcessorCount](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getactiveprocessorcount)
with ALL_PROCESSOR_GROUPS, GetActiveProcessorGroupCount,
[GetLogicalProcessorInformationEx](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformationex)
with RelationProcessorCore, and
[IsProcessorFeaturePresent](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent).

The bounded 32 KiB aligned buffer accepts only exact native 64-bit 48-byte
core records, following the
[PROCESSOR_RELATIONSHIP](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-processor_relationship)
and GROUP_AFFINITY layout. It validates the single processor-group mask per
core, disjoint masks, SMT flag semantics, active logical count, and stable
group count. Larger, malformed or incomplete observations remain unknown.
Core efficiency classes retain the OS numeric index rather than inventing
P-core/E-core identities. Microsoft documents higher efficiency-class values
as relatively greater performance and lower efficiency; no frequencies,
power, or actual work capacity are inferred.

[GetNumaHighestNodeNumber](https://learn.microsoft.com/en-us/windows/win32/api/systemtopologyapi/nf-systemtopologyapi-getnumahighestnodenumber)
provides a highest node ID, **not** a count. Node count and process
affinity/quota remain unknown. Win32 feature booleans report only what the
OS API reports; a false result may mean the hardware detection is not
implemented by the HAL. No physical CPUID or full target ISA inference.
Windows x64 and ARM64 have separate selected feature lists. The 32-bit/WOW64
variable-record ABI is not supported.

## macOS x64 / ARM64 source contract

Apple's [system capabilities](https://developer.apple.com/documentation/kernel/1387446-sysctlbyname/determining_system_capabilities)
document enabled physical/logical counters, performance-level indexed counters
and sysctlbyname. The implementation requests exact 32-bit values, checks
physical <= logical, reads up to four performance levels when available,
checks totals, and resamples aggregate counters. Missing or unstable levels
are unknown, not guessed. No implicit CPU affinity or quota is inferred.
The translation indicator is an optional `sysctl.proc_translated` observation.

Selected features use the
[Apple instruction set characteristics](https://developer.apple.com/documentation/kernel/1387446-sysctlbyname/determining_instruction_set_characteristics)
and the [pinned XNU xnu-11215.1.10 feature selectors](https://github.com/apple-oss-distributions/xnu/blob/xnu-11215.1.10/bsd/kern/kern_mib.c).
Missing selectors or non-boolean values are null. The observed feature set
cannot establish the native toolchain's complete target ISA or kernel floor.

## Qualification

```sh
python3 tests/verify_desktop_cpu_topology.py \
  --binary /absolute/native/altra \
  --output /new/topology-receipt.json
```

The test invokes the exact native doctor's ordinary read-only interface,
verifies its executable digest, and independently queries Win32 through
ctypes or macOS sysctl through the system program, compares all reported
topology/feature values, and checks that no unsupported execution claim
appears. Windows x64 and macOS ARM64 hosted qualification workflows run
this after native linking, with no duplicate compiler or fixture download.
Native Windows ARM64/macOS x64, non-hosted bare metal, NUMA topology
completeness, process CPU bounds, physical energy/temperature, older
OS/CPU floor, administrative package installation and GPU execution are
separate acceptance gates. Cross-generated IR proves only target-specific
link symbol and lowering scope, not execution.
