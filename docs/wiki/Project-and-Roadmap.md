# Project & roadmap

ALTRA explores cooperative local inference on ordinary laptops. The first target is Linux x86-64, one local request, one qualified GPU backend and one model family. The native BLOOD toolchain was verified with a hello-world program; no working model or benchmark claim exists yet.

## Evidence gates

- G0: pinned reference workloads and actual hardware profiles.
- G1: correct CPU end-to-end generation.
- G2: verified native GPU operators and generation on actual hardware.
- G3: fixed hybrid execution, then bounded adaptive planner.
- G4: measured expert caching and data movement.
- G5: context/prefill optimization.
- G6: verified speculation.
- G7: installed, sustained laptop qualification and matched comparisons.

The [canonical plan](https://github.com/MitulPM/ALTRA/blob/main/docs/PLAN.md) is authoritative. [All 18 engineering specs](https://github.com/MitulPM/ALTRA/tree/main/docs/specs) and [BLOOD-style sketches](https://github.com/MitulPM/ALTRA/tree/main/docs/sketches) are planned, not accepted implementation. Update them when measured results change the decisions.
