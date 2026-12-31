# Explicit extended full-context qualification

S61's exact binary 1552270c2cf607f7d0215ff985a839e2333b43c73feafdd8a5b62b999872b44b reached 7168 observed real committed graph positions and then exited 124 at the original 1,800,000 ms native bound, with empty stdout and no final result. That run remains an incomplete witness, not a pass.

A separate opt-in `execute-compat-full-extended` diagnostic admits the identical exact pinned Qwen2.5 Q8_0 model, F32 KV, q8compat graph, 8192 raw IDs, and explicit precontent memory accounting, with an independent maximum safe-boundary deadline of 2,700,000 ms (45 minutes). The ordinary `execute-compat-full` 30-minute ceiling and existing test remain unchanged. Neither command automatically retries, resumes, reduces context, changes the graph/default, or fabricates partial success. If the extended gate fails, no whole-range claim is made.

The dedicated hosted job builds from the exact checked-out revision, verifies the same published model SHA, invokes the actual full graph plus independent early full-head bit-exact oracle, checks all selected populated high-boundary cached/uninterrupted states, verifies each real progress position and memory accounting, and preserves JSON/stderr on failure or success. No broad semantic quality, inference speed, full publisher 32768, hardware or other family claim.
