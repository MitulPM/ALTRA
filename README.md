<p align="center">
  <img src="docs/assets/altra-hero.jpg" alt="ALTRA: an armored machine knight under a crimson eclipse" width="100%">
</p>

<div align="center">

### MAKE YOUR HARDWARE FIGHT ABOVE ITS WEIGHT.

A laptop-first inference engine, written in [BLOOD](https://blood-lang.org/).

[The blueprint](docs/PLAN.md) · [The arsenal](#the-arsenal) · [The gauntlet](#the-gauntlet) · [Handbook](docs/wiki/Home.md)

</div>

---

## A good machine deserves a better engine.

Your laptop has a GPU, a CPU, RAM, and a stubborn amount of potential.

The problem is not that your hardware is weak. It's that every wasted byte, pointless transfer, idle processor and bad placement decision adds friction to local inference.

ALTRA is an attempt to change that.

**Make the CPU and GPU fight as one. Make every byte count. Make the numbers speak.**

> [!IMPORTANT]
> ALTRA runs TinyStories Q8_0 and the official LFM2.5-2.6B Q8_0 natively on CPU, with a verified routed FFN sublayer from official LFM2-8B-A1B weights. Experimental GPU offload code exists; actual laptop GPU execution, full MoE generation and competitive qualification are still pending. See [implementation status and evidence](docs/IMPLEMENTATION.md) and [18-spec progress](docs/PROGRESS.md).

## The doctrine

**01. Spend bandwidth like blood.** Stream packed weights, reuse state, fuse what matters. A microsecond is not free.

**02. Place work where it wins.** GPU for the work it can finish faster. CPU for the work it can finish faster. Both when cooperation actually helps.

**03. Cache time, not bytes.** Keep the experts and state that eliminate real stalls. Prefetch only when the payoff exceeds the cost.

**04. No hollow victories.** Native model behavior remains the reference. Generated tokens must be valid. A benchmark with weaker output is a different race.

**05. Survive the laptop.** A ten-second sprint proves little. Thermal saturation, memory pressure, long contexts and recovery are part of the contest.

## The weapon

```text
       GGUF / native model graph
                  |
            ALTRA planner
             /    |    \
          CPU    VRAM   GPU
           |      |      |
           +--- RAM -----+
                  |
           SSD-backed weights
                  |
           verified generation
```

One execution planner. One resource budget. Many ways to do the work.

Planned techniques include quantized SIMD/tensor-core kernels, dynamic CPU/GPU placement, cost-weighted expert caches, asynchronous loading, shape-tuned prefill, reusable context, and verified speculative decoding. Nothing stays in the engine merely because it sounds fast.

## The arsenal

Eighteen targets. Each has a technical specification and a corresponding uncompiled BLOOD implementation sketch. This is the path into development, not a feature checklist pretending to be a finished engine.

<details>
<summary><strong>CHAPTER I — The foundation</strong></summary>

- **01** Competitive benchmark harness · [Spec](docs/specs/01-competitive-benchmark-harness.md) · [BLOOD draft](docs/sketches/01-competitive-benchmark-harness.sketch.md)
- **02** Hardware discovery & calibration · [Spec](docs/specs/02-hardware-discovery-calibration.md) · [BLOOD draft](docs/sketches/02-hardware-discovery-calibration.sketch.md)
- **03** GGUF model loader · [Spec](docs/specs/03-gguf-model-loader.md) · [BLOOD draft](docs/sketches/03-gguf-model-loader.sketch.md)
- **04** Model architecture & tokenizer · [Spec](docs/specs/04-model-architecture-tokenizer.md) · [BLOOD draft](docs/sketches/04-model-architecture-tokenizer.sketch.md)
- **05** Unified memory manager · [Spec](docs/specs/05-unified-memory-manager.md) · [BLOOD draft](docs/sketches/05-unified-memory-manager.sketch.md)

</details>

<details>
<summary><strong>CHAPTER II — The blade</strong></summary>

- **06** CPU kernel engine · [Spec](docs/specs/06-cpu-kernel-engine.md) · [BLOOD draft](docs/sketches/06-cpu-kernel-engine.sketch.md)
- **07** GPU kernel engine · [Spec](docs/specs/07-gpu-kernel-engine.md) · [BLOOD draft](docs/sketches/07-gpu-kernel-engine.sketch.md)
- **08** Graph execution runtime · [Spec](docs/specs/08-graph-execution-runtime.md) · [BLOOD draft](docs/sketches/08-graph-execution-runtime.sketch.md)
- **09** Hybrid CPU/GPU execution · [Spec](docs/specs/09-hybrid-cpu-gpu-execution.md) · [BLOOD draft](docs/sketches/09-hybrid-cpu-gpu-execution.sketch.md)
- **10** Adaptive execution planner · [Spec](docs/specs/10-adaptive-execution-planner.md) · [BLOOD draft](docs/sketches/10-adaptive-execution-planner.sketch.md)

</details>

<details>
<summary><strong>CHAPTER III — The hunt</strong></summary>

- **11** Expert cache & memory placement · [Spec](docs/specs/11-expert-cache-memory-placement.md) · [BLOOD draft](docs/sketches/11-expert-cache-memory-placement.sketch.md)
- **12** Predictive data movement · [Spec](docs/specs/12-predictive-data-movement.md) · [BLOOD draft](docs/sketches/12-predictive-data-movement.sketch.md)
- **13** Prefill optimization · [Spec](docs/specs/13-prefill-optimization.md) · [BLOOD draft](docs/sketches/13-prefill-optimization.sketch.md)
- **14** Attention & context management · [Spec](docs/specs/14-attention-context-management.md) · [BLOOD draft](docs/sketches/14-attention-context-management.sketch.md)
- **15** Speculative decoding · [Spec](docs/specs/15-speculative-decoding.md) · [BLOOD draft](docs/sketches/15-speculative-decoding.sketch.md)

</details>

<details>
<summary><strong>CHAPTER IV — The crucible</strong></summary>

- **16** Thermal & power optimization · [Spec](docs/specs/16-thermal-power-optimization.md) · [BLOOD draft](docs/sketches/16-thermal-power-optimization.sketch.md)
- **17** Runtime reliability & distribution · [Spec](docs/specs/17-runtime-reliability-distribution.md) · [BLOOD draft](docs/sketches/17-runtime-reliability-distribution.sketch.md)
- **18** Integrated performance qualification · [Spec](docs/specs/18-integrated-performance-qualification.md) · [BLOOD draft](docs/sketches/18-integrated-performance-qualification.sketch.md)

</details>

## The gauntlet

No self-appointed crown. ALTRA will face current, applicable builds of llama.cpp, Pithos and specialized hybrid contenders such as Strata, PolyStrata and Keyhole under matched model, quantization, hardware and quality conditions.

The scoreboard:

- Time to first token and sustained valid tokens per second.
- Tail latency and time to finish a real task.
- Peak RAM, VRAM, transfer volume and energy per token where measurable.
- Correctness, long-context behavior and recovery under pressure.

If a method loses, it gets cut. If a competitor wins, we study why.

## Forged in BLOOD.

Initial target: Linux x86-64, one qualified GPU backend and one model family. Pinned experimental toolchain: BLOOD v0.0.28. Read the [BLOOD language docs](https://blood-lang.org/) and [ALTRA development notes](docs/DEVELOPMENT.md).

A native development build can be compiled and exercised with the two narrow reference models. See [the build and run guide](docs/IMPLEMENTATION.md). No production installation or release is available yet.

---

<div align="center">

**The limit is not the machine. It is the work left to do.**

</div>

[Apache 2.0](LICENSE) · [Contributions closed](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md)

<sub>Research-stage project. No bundled models, binaries, benchmark wins or public release. Third-party licenses and attribution will be reviewed before reuse and redistribution.</sub>
