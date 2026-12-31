# Discoverable explicit CPU presets

`altra preset-catalog` is the native machine-readable inventory. Save a selected preset with `altra config-save balanced /private/new.altra-profile` or create a named revision via `profiles-create`. Use `generate --config ...`, or a named profile at its exact revision; explicit CLI flags override saved settings. `altra feature-flags` explains supported controls and actual runtime reports selected inference settings separately from requested values. No environment toggles select hidden modes.

- Balanced: fast CPU arithmetic, one worker, default context derived from request.
- Max-performance: explicit fast CPU arithmetic and four requested workers; host bound still applies; Tiny and decoder-only admission require one worker, so this preset requires an explicit override there. No claim of optimum performance.
- Quiet/battery: scalar one worker, context128. Resource cap only; no acoustic or battery measurements claimed.
- Exact: scalar one worker. This is a reproducibility setting, not universal external comparator equality.
- Low-memory: scalar one worker, requested context64, model weights unaffected. Model-specific actual fit remains mandatory.
- Manual: no stored overrides; explicit flags or ordinary defaults govern execution.
- Legacy fast retained as compatibility alias of max-performance.

Unknown presets/options refuse. Unsupported mode/worker combinations refuse before numerical generation, never silently recalibrate or fall back. Models and GPU/energy optimizations remain independently qualified.
