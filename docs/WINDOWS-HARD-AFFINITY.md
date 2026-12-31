# Windows process hard-affinity observation

The existing desktop native doctor now reports a nested Windows
`process_affinity` observation. This is a **single processor group hard
affinity mask**, not a scheduler entitlement or a guarantee that all of those
CPUs are available for work. The implementation is read-only. It neither
sets affinity nor changes CPU Sets, job settings or the host scheduler.

The native pointer-slot ABI is limited to Windows x64/ARM64. Five Win32 read
operations are target-guarded:

- [GetCurrentProcess](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getcurrentprocess)
  and GetCurrentThread supply opaque current-process/thread pseudo handles.
  The observer never dereferences or closes them.
- [GetProcessAffinityMask](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getprocessaffinitymask)
  supplies the process hard mask and active group system mask.
- [GetProcessGroupAffinity](https://learn.microsoft.com/en-us/windows/win32/api/processtopologyapi/nf-processtopologyapi-getprocessgroupaffinity)
  validates a single process group.
- [GetThreadGroupAffinity](https://learn.microsoft.com/en-us/windows/win32/api/processtopologyapi/nf-processtopologyapi-getthreadgroupaffinity)
  reads the calling thread's native 16-byte GROUP_AFFINITY.

The observer requires exactly one active system processor group, one process
group and matching group zero; nonzero process/system/thread masks; the
thread mask contained within the process mask and process within the system;
the system popcount matching GetActiveProcessorCount; and two identical
snapshots plus a final active-count/group-count recheck. Any failed read,
multigroup host, contradictory relationship or changed snapshot remains
unknown. Masks are encoded as decimal strings so JavaScript consumers do
not lose high-bit precision.

The result's `hard_process_cpu_count` and
`hard_process_cpu_upper_bound` exactly count the process mask. The calling
thread has a separate count. `effective_schedulable_cpu_count` and the
parent desktop `allowed_process_cpu_count` remain null. Windows
[CPU Sets](https://learn.microsoft.com/en-us/windows/desktop/ProcThread/cpu-sets)
and core reservation or job-object policy may constrain usable scheduling
beyond conventional hard affinity; this observer does not inspect those
policies or invent a quota. Multigroup hosts are not silently flattened
(Windows 11 and Server 2022 can default to multiple groups).

## Hosted qualification

```sh
python tests/verify_windows_affinity.py --binary /exact/native/altra.exe \
  --output /new/win-affinity.json
```

Run only inside a disposable test process on a native Windows runner with
one group and at least two allowed logical CPUs. The independent ctypes
observer reads the real parent process and system masks. A new native
doctor child must inherit the process mask. The test temporarily narrows
only its **own** process to one CPU, invokes a new child, verifies the exact
single-bit process and calling-thread masks, and restores its initial mask
in a finally block before another child verifies recovery. Microsoft
[documents child inheritance of the process mask](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setprocessaffinitymask).
The engine itself never calls this setter. No host-wide settings, user
workspace, or model bytes are changed.

Windows x64 hosted execution is a separate acceptance gate. Cross-target IR
and synthetic mask tests do not qualify Windows runtime, Windows ARM64,
a multigroup computer, CPU Sets, job quotas, actual physical laptop
hardware, full ISA floor or GPU execution.
