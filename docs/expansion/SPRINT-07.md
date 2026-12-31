# Seventh integration pass — OS admission qualification

Base 58a5d187ff978f5bf2710a320b53d5388314f1ad. The previous actual
macOS ARM64 probe passed linking and exact native physical memory
observation. This pass connects the validated macOS-only observer
to the ordinary resource admission path. Linux stays on the existing
procfs/cgroup contract; Windows still returns unavailable for normal
admission pending native observation qualification.

The propagation is a typed BLOOD service effect across existing callers,
not a new abstraction, guessed capacity or relaxation of the memory budget.
An ordinary session regression tests a valid mapping, a workspace larger
than all observed physical RAM (must reject before mmap), then recovery.
The actual macOS workflow now tests session/host boundaries and genuine
official TinyStories CPU generation against exact expected tokens.

A separate explicitly triggered Windows x64 probe checks the pinned
official released toolchain, a native SDK link, and observed physical,
commit and virtual capacity bounds. Windows execution or model readiness
is not claimed from source or target IR. No changes to release publishing,
main, existing frozen profile, or model weights.

Integrated Linux source check, 365/365 native tests, native build and 20/20
independent harness unit tests passed. Ordinary real TinyStories generation
matches all eight expected tokens and Linux doctor retains observed capacity.
Foreign OS hosted checks remain pending until their actual results.
