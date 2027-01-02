<p align="center">
  <img src="docs/assets/altra-hero.jpg" alt="ALTRA — a lone armored warrior beneath a crimson eclipse" width="100%">
</p>

<div align="center">

### WRING EVERY TOKEN FROM THE MACHINE.

A laptop-first, local LLM inference engine forged in [BLOOD](https://blood-lang.org/).

**CPU · GPU · GGUF · Apache 2.0**

[The engine](#the-engine) · [Get started](#get-started) · [The gauntlet](#the-gauntlet)

</div>

---

## The machine is yours.

A laptop is not a datacenter. It runs on a finite pool of memory, power and bandwidth. Every unnecessary allocation, idle core and round trip across the bus takes something away from the model.

ALTRA is built for that fight: run open-weight language models locally, place work where it belongs, and get more useful inference out of the hardware already in your hands.

No cloud requirement. No rented accelerator. No surrender to wasted cycles.

## The engine

| | |
| :--- | :--- |
| **One machine. Two processors.** | Native CPU execution and experimental GPU cooperation. Put compute where it pays, rather than forcing everything onto one device. |
| **Keep the weights packed.** | Quantized GGUF loading and packed CPU kernels reduce unnecessary memory movement. |
| **Hold the line.** | Bounded context, resource-aware execution, explicit cancellation and checkpoint mechanisms. |
| **Make it useful.** | A native command line, model inspection, local generation and authenticated loopback serving. |
| **Forged in BLOOD.** | The inference engine is written in BLOOD, without embedding another inference engine. |

ALTRA aims to support open-weight GGUF language models across laptop hardware. Model architecture, quantization and device compatibility are qualified individually.

## Get started

> [!IMPORTANT]
> **Development preview.** Native CPU generation is available for supported models. Hybrid execution remains experimental, and broad model compatibility, physical GPU acceleration and comparative speed are not established. There is no stable public release yet.

The [development branch](https://github.com/MitulPM/ALTRA/tree/develop) contains the native engine. Bring your own compatible GGUF model and install the pinned [BLOOD](https://blood-lang.org/) 0.0.28 toolchain.

```sh
git clone --branch develop https://github.com/MitulPM/ALTRA.git
cd ALTRA
blood check
blood build -o ./altra
./altra --help
./altra support-matrix
```

Inspect a model before using it:

```sh
./altra model-info /path/to/model.gguf
./altra generate --model /path/to/model.gguf --max-tokens 32 --prompt "Once upon a time"
```

The support matrix identifies admitted model and execution combinations. Unsupported inputs are refused rather than silently presented as successful inference. See the [command reference](https://github.com/MitulPM/ALTRA/blob/develop/docs/CLI-CONTRACT.md) for exact options.

## The gauntlet

No self-appointed crown.

Judge an inference engine by what it does on real hardware:

- **Speed:** time to first token, prefill and sustained generation.
- **Efficiency:** peak RAM and VRAM, memory transfers and energy per token.
- **Endurance:** long contexts, repeated requests and resource pressure.
- **Integrity:** correct tokens, equivalent quality, honest failure and recovery.

A faster answer at the expense of correctness is a different contest. A benchmark win must be earned on matched models, settings and hardware.

## The oath

Spend bandwidth like blood. Move only what must move. Keep the compute that earns its place. Measure the whole task.

**The hardware sets the battlefield. The engine decides how well you fight.**

---

<div align="center">

[Apache 2.0](LICENSE) · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Contributions currently closed](CONTRIBUTING.md)

</div>
