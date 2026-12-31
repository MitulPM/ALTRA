# Explicit desktop CPU priority

The native `cpu-policy-run` supports lower-only scheduling priority on
the exact pinned Tiny CPU scalar raw-ID path with one prefill/target
worker, inherited affinity and NUMA, context 1..128 and output 1..32.
Other desktop scheduling/backend/model combinations refuse before
changing a priority. Linux's existing calling-thread nice behavior is
unchanged.

- **macOS ARM64:** `cpu-policy-run inherit 1 inherit nice+3 cpu cpu ...`
  lowers this disposable CLI **process's** POSIX nice with
  `getpriority(PRIO_PROCESS,0)` and `setpriority(PRIO_PROCESS,0,...)`,
  read back before and after generation. No PID search or other process
  writes, elevation, ambiguous -1, overflow, or restoration by elevation.
- **Windows x64:** `cpu-policy-run inherit 1 inherit win-below-normal cpu cpu ...`
  or `win-lowest` lowers the current calling **thread's** relative
  priority (0→−1, 0→−2 or −1→−2) with documented
  [GetThreadPriority](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadpriority)
  and [SetThreadPriority](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadpriority).
  No same/higher priority, realtime/high class, process class change,
  thread background-mode side effects or other thread writes. Pseudo
  handles are borrowed. Same calling TID and unchanged
  [GetPriorityClass](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getpriorityclass)
  are verified before/after generation.

The exact model header and SHA are validated before any priority change;
ordinary generation rechecks its own retained mapping. The priority
expires with the CLI process. Unavailable APIs, unsupported priority,
identity or readback refuse; no implicit fallback and no global OS
power, clock, governor, thermal or fan changes. No power savings or
physical core/speed claim.

The explicit `desktop-priority-qualification.yml` workflow uses native
macOS ARM64 and Windows x64 runner processes. The independent Python
test observes actual live child state (macOS getpriority + ps, Windows
open the initial suspended child thread before resuming and query its
thread priority/process class). It uses a normal populated prompt, not
a test-only engine sleep/priority fixture, compares exact ordinary
installed output, checks native post-generation observation and confirms
caller priority unchanged. Negative results remain separate receipts.
This is a desktop process-control qualification, not a physical laptop
power-plan or general cross-platform scheduling claim.
