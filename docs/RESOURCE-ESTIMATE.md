# Native resource-estimate dry run

Use an existing local GGUF, requested context, target storage directory and explicit hypothetical device budget in MiB or auto:

    altra resource-estimate /absolute/model.gguf 128 /absolute/storage-dir auto
    altra resource-estimate /absolute/model.gguf 128 /absolute/storage-dir 4096

No inference, runtime model allocation, downloads, benchmark or hardware qualification is performed. Native graph/header validation and retained path identity checks are required; This command does not hash all model weights or decode tensor payloads; bounded header-prefix reads may include some payload bytes. The result reports exact model file extent, packed tensor bytes and per-storage-type inventory, expert packed bytes, model-specific FP32 KV/recurrent state reserve and selected existing CPU scratch/headroom policy. Page rounded decoder state and fixed Tiny capacity are matched to ordinary native allocation contracts. For pinned streamed MoE, no whole model mapping is charged; its 2 GiB cumulative read budget plus 64 MiB header/vectors reserve is a deliberately conservative scratch upper bound, not predicted simultaneous physical memory.

Observed system RAM, cgroup-conservative admission upper bound and system swap are reported separately; swap does not extend admitted RAM. An unknown observation is null, not zero or success. There is no guarantee of actual RSS, bandwidth or sustained performance.

OpenCL device inventory reports driver capacity and maximum single-allocation size only when actually discoverable. It never asserts free VRAM or a physical GPU qualification. The optional explicit MiB budget is a hypothetical scenario even on a machine reporting a physical GPU. Driver margin is a conservative estimate (max 256 MiB or 10%, clipped to budget), not a measured driver reservation. Packed rank-two Q8 projection accounting uses the same per-buffer arithmetic as the native residency planner; only LFM2 dense is an existing projection-graph candidate. Other models' accelerator projections are hypothetical. The hybrid scenario asks whether every Q8 projection admits at least one chunk for a 50% row split under the existing 512 MiB combined stream cap; it is not a prediction of execution scheduling or throughput. Full graph GPU and hybrid admission remain false until actual allocation and numerical qualification. Reserve accelerator buffers conservatively against host RAM too; unified/discrete physical occupancy is not inferred. No dedicated pinned-host allocator is requested in this estimate; driver-internal page pinning is unknown.

Storage reports existing logical artifact size and the additional full-copy-plus-64-MiB-reserve scenario separately. Actual target available bytes come from the existing fixed local GNU df observation when supported; unknown targets/platforms yield null. Storage media and actual SSD performance are unknown. Existing streamed MoE support uses bounded selected expert ranges; the estimator does not advertise arbitrary dense SSD offload. Remedies for insufficient capacity are smaller supported artifacts, lower context, smaller explicit stream budgets or CPU-only execution—not silent quantization, fallback or swapping. Every fit is arithmetic only, never an execution permission.

Independent actual verification:

    python3 tests/verify_resource_estimate.py --binary /absolute/altra --tiny /absolute/official-TinyStories.gguf --dense /absolute/LFM2.5.gguf --qwen /absolute/pinned-Qwen2.5.gguf

Optional --moe needs the exact official full stored file. No model is downloaded by the verifier.
