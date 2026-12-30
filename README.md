<p align="center">
  <img src="docs/assets/altra.svg" alt="ALTRA — inference for the machine you already own" width="100%">
</p>

# ALTRA

**A native, laptop-first inference engine being designed in BLOOD.**

A laptop is not a small inference server. It has limited VRAM, shared thermal capacity, a changing memory budget, and a CPU that can do useful work while the GPU is busy. ALTRA is an experiment in making those resources cooperate, so that capable local models can run on the computers people already have.

The target is sustained, correct inference: less time waiting, less unnecessary weight movement, and better use of available memory. Performance claims will come from matched, reproducible benchmarks, not design promises.

> **Project status:** specification and implementation-sketch stage. The BLOOD toolchain has been verified with a native hello program. There is no qualified inference engine, model support, GPU execution result or downloadable release yet.

## Design direction

| Focus | Intended approach |
|---|---|
| Hybrid execution | Choose CPU, GPU or cooperative execution from real costs |
| Memory | Keep immutable weights backed by a mapped file; budget RAM, VRAM and context explicitly |
| Model compute | Shape-specialized quantized kernels and measured fusion |
| Routing | Preserve native expert selection; place and prefetch useful weights |
| Generation | Reuse exact context and verify speculative output |
| Laptop behavior | Optimize sustained latency, memory and energy where measurable |

```text
GGUF model
    │
Model adapter + native tokenizer
    │
Calibrated execution planner ↔ memory / expert cache
    ├──────── CPU kernels
    └──────── GPU kernels
    │
Prefill / decode / verified generation
    │
Committed output
```

## Project blueprint

The [canonical plan](docs/PLAN.md) is the current technical direction. The following are **planned engineering specifications**, not implemented features. Each has a BLOOD-style [implementation sketch](#specifications).

### Specifications

| # | Engineering specification | Sketch |
|---|---|---|
| 01 | [Competitive benchmark harness](docs/specs/01-competitive-benchmark-harness.md) | [Draft](docs/sketches/01-competitive-benchmark-harness.sketch.md) |
| 02 | [Hardware discovery & calibration](docs/specs/02-hardware-discovery-calibration.md) | [Draft](docs/sketches/02-hardware-discovery-calibration.sketch.md) |
| 03 | [GGUF model loader](docs/specs/03-gguf-model-loader.md) | [Draft](docs/sketches/03-gguf-model-loader.sketch.md) |
| 04 | [Model architecture & tokenizer](docs/specs/04-model-architecture-tokenizer.md) | [Draft](docs/sketches/04-model-architecture-tokenizer.sketch.md) |
| 05 | [Unified memory manager](docs/specs/05-unified-memory-manager.md) | [Draft](docs/sketches/05-unified-memory-manager.sketch.md) |
| 06 | [CPU kernel engine](docs/specs/06-cpu-kernel-engine.md) | [Draft](docs/sketches/06-cpu-kernel-engine.sketch.md) |
| 07 | [GPU kernel engine](docs/specs/07-gpu-kernel-engine.md) | [Draft](docs/sketches/07-gpu-kernel-engine.sketch.md) |
| 08 | [Graph execution runtime](docs/specs/08-graph-execution-runtime.md) | [Draft](docs/sketches/08-graph-execution-runtime.sketch.md) |
| 09 | [Hybrid CPU/GPU execution](docs/specs/09-hybrid-cpu-gpu-execution.md) | [Draft](docs/sketches/09-hybrid-cpu-gpu-execution.sketch.md) |
| 10 | [Adaptive execution planner](docs/specs/10-adaptive-execution-planner.md) | [Draft](docs/sketches/10-adaptive-execution-planner.sketch.md) |
| 11 | [Expert cache & memory placement](docs/specs/11-expert-cache-memory-placement.md) | [Draft](docs/sketches/11-expert-cache-memory-placement.sketch.md) |
| 12 | [Predictive data movement](docs/specs/12-predictive-data-movement.md) | [Draft](docs/sketches/12-predictive-data-movement.sketch.md) |
| 13 | [Prefill optimization](docs/specs/13-prefill-optimization.md) | [Draft](docs/sketches/13-prefill-optimization.sketch.md) |
| 14 | [Attention & context management](docs/specs/14-attention-context-management.md) | [Draft](docs/sketches/14-attention-context-management.sketch.md) |
| 15 | [Speculative decoding](docs/specs/15-speculative-decoding.md) | [Draft](docs/sketches/15-speculative-decoding.sketch.md) |
| 16 | [Thermal & power optimization](docs/specs/16-thermal-power-optimization.md) | [Draft](docs/sketches/16-thermal-power-optimization.sketch.md) |
| 17 | [Runtime reliability & distribution](docs/specs/17-runtime-reliability-distribution.md) | [Draft](docs/sketches/17-runtime-reliability-distribution.sketch.md) |
| 18 | [Integrated performance qualification](docs/specs/18-integrated-performance-qualification.md) | [Draft](docs/sketches/18-integrated-performance-qualification.sketch.md) |

## Evaluation

ALTRA will compare against qualified current engines such as llama.cpp and Pithos first, then applicable specialized contenders on the same hardware, model and numerical settings. Benchmarks will report:

- sustained valid output tokens per second, prefill throughput, TTFT and p95 inter-token latency;
- peak RAM/VRAM, memory traffic, and energy per token where independently measurable;
- reference-output correctness, long-context behavior, failure/recovery and installed experience.

No synthetic acceptance, changed quantization or unsupported run counts as a competitive win.

## Development environment

The initial target is Linux x86-64, one real GPU backend, and one model family. BLOOD v0.0.28 is the pinned research toolchain for the first experiment. See [upstream BLOOD installation](https://blood-lang.org/) and [toolchain guidance](https://github.com/anomalyco/blood/blob/dev/skills/blood/SKILL.md).

Implementation and distribution instructions will be added after the first qualified build. Until then the repository contains architecture, specifications and uncompiled code sketches only.

## Boundaries

No model weights, credentials, benchmark claims or experimental binaries are bundled. Third-party code and model licenses will be checked before adoption and redistribution. A project license will be selected separately before any public release.
