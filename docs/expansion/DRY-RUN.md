# Exact CPU raw generation dry-run

Use the ordinary explicit raw-token options without generating:

`altra dry-run --model /local/model.gguf --sha256 TRUSTED_SHA --max-tokens 2 --context 128 --mode scalar --ids 1`

The native route validates model headers, scoped architecture/core roles, exact trusted bytes, explicit modes, model context and input token IDs, actual observed CPU resource budget and authoritative graph roles. It uses retained-mapping validation on Tiny and dense LFM; supported decoder graphs use their ordinary full header-role preflight and exact identity recheck. Pinned Qwen 2/3 require their official reference artifact digest. The receipt includes required conservative RAM allocation and observed availability, exact requested/effective settings and a concrete remedy on refusal. No numerical inference is executed. Ordinary generation still rechecks live identity, resource admission and the numerical path.

This is an explicit CPU-only dry-run for admitted raw generation. CPU needs no GPU driver, so the receipt explicitly says none-cpu-only, no accelerator qualified. Unsupported families and modes, unknown hardware observation, invalid input IDs and mismatches refuse. Full physical GPU driver admission, arbitrary architecture and broader text/agent task qualification remain independent. No network or automatic offload.
