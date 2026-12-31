# Explicit prompt intent, no fallback

`prompt-mode <model> <SHA> <auto|completion|instruction|chat|fim> <inspect|run> <context> <steps> <text|ids|roles|fim-files> <data...>`

An exact verified artifact digest selects the known profile, never filename.
Auto routes plain Tiny text to completion, qualified LFM/Smol/Qwen text to
a single-user instruction template, explicit role pairs to native chat,
and raw token IDs to completion. The separately qualified Coder profile
accepts explicit prefix/suffix file FIM only, not ordinary chat/completion.
Override requests must use a compatible input and model; invalid template,
roles, control marker, digest, or capacity refuses rather than falling back.
Ordinary generation rechecks full digest and executes the same prepared IDs;
FIM uses its existing exact pinned native adapter. Inspect supplies exact
rendered bytes and ID evidence; normal generation diagnostics omit prompt
content. No general template interpreter or arbitrary model auto-discovery.
