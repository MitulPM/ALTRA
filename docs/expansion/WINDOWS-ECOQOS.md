# Explicit Windows process EcoQoS

The opt-in Windows x64 local command uses the documented execution-speed power-throttling control on its own disposable process. It does not change any machine-wide power plan, CPU affinity, priority class, registry setting, timer-resolution policy, external process or system service, and never attempts elevation.

```
altra windows-power-observe
altra cpu-policy-run inherit 1 inherit win-ecoqos cpu cpu --model <TinyStories GGUF> --sha256 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 --mode scalar --threads 1 --context 128 --max-tokens 8 --ids 1 9038 2501
```

The exact pinned TinyStories scalar graph, one worker, 128-position context cap and 32-output-token cap apply. Invalid shape, priority combinations, unrecognized policy masks, unsupported readback and wrong target refuse. The engine validates the artifact before mutation, uses Get/SetProcessInformation on its own process, and verifies the exact original mask on restoration before releasing buffered output. It attempts restoration on an interrupted/failed path where a policy was applied. The separate read-only observation command reports the scoped process policy, not physical power state.

The process route avoids an unsupported thread readback. Microsoft explicitly states that GetThreadInformation cannot query ThreadPowerThrottling. EcoQoS asks the scheduler for energy-efficient behavior; it does not establish actual energy savings, thermal limits, hardware core selection, physical laptop performance or a measured system power policy. Those are separate qualifications. Existing ordinary inference remains unchanged.

References:

- [Microsoft GetProcessInformation](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessinformation)
- [Microsoft SetProcessInformation](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation)
- [Microsoft inference efficiency guidance](https://learn.microsoft.com/windows/ai/new-windows-ml/efficiency-tips)

The independent Windows qualification uses the existing native desktop workflow and polls only the owned disposable child using GetProcessInformation. Acceptance requires actual transition and independently observed restoration, exact ordinary baseline output and clean refusals; neither cross-codegen nor a native application receipt alone is sufficient.
