# Architecture

ALTRA treats the CPU, GPU, RAM, VRAM and SSD as one resource-constrained system while retaining native model behavior.

```text
validated GGUF → model adapter + tokenizer
                        │
                 execution planner
                        │
         memory admission / placement / cache
                ├ CPU kernel lane
                └ GPU kernel + transfer lane
                        │
             transactional graph executor
                        │
              verified committed tokens
```

- Model adapter owns exact tensor, graph, tokenizer, expert-routing and state semantics.
- Memory manager holds allocation identity, generation, leases and fences; it never double-counts shared physical memory.
- Planner selects legal schedules from measured costs. It never changes mathematical routes or hidden precision.
- Executor owns safe step commit/rollback; unverified speculative tokens are never delivered.
- Profiler retains low-overhead evidence without logging private prompts by default.

Refer to specs 03–15 in [the specification directory](https://github.com/MitulPM/ALTRA/tree/main/docs/specs) for implementation contracts. Actual GPU path and model family are subject to qualification.
