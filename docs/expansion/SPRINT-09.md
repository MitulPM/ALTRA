# Ninth integration pass — desktop ABI and real quality evidence

Base 63a2fe716e71fa73cf7b81b7771a4060b8b62a0f. The exact official
8.87 GB LFM2-MoE frozen quality gate passed 10/10 measured token
comparisons on GitHub Actions (both prompts, five measured each) plus exact
warmup output, using the explicit qualified comparator arithmetic. The
[raw report](../evidence/sprint-13-moe-five-pair.json) clearly distinguishes
quality from matched performance. Actual Windows x64 CPU generation and
capacity refusal/recovery passed; actual macOS ARM64 generation matched
eight expected tokens; separate Mac session regression remains open.

Desktop ABI work adds native build commands for Mac ARM64 shared/static
and Windows x64 shared, pinned toolchain and generated header comparison.
A new independent foreign caller checks twelve exact dynamic exports,
80 threaded Q8/K-block row roundtrips, transactional failures and
null/alias traps, actual official GGUF prefix preflight and model identity.
The [actual Linux native shared receipt](../evidence/sprint-14-linux-shared-abi.json)
passes. No engine math is implemented in Python. Dedicated hosted desktop
ABI qualification will verify these new paths independently of the Mac
session test. Windows staticlib is unsupported by the pinned compiler;
macOS x64 and other architectures remain unqualified. No model handles
or general SDK acceptance inferred.

Actual [desktop ABI run 52920297545](https://github.com/MitulPM/ALTRA/actions/runs/52920297545):
macOS ARM64 shared and static C ABI both passed. Windows x64 successfully
linked the DLL and exported every expected symbol but additionally exported
five unprefixed BLOOD runtime aliases (`blood_thread_enter/leave`,
`blood_last_trap_code/msg`, `blood_cdylib_last_trap`). The strict exact
export gate failed. This is not permission to widen the ALTRA API. The next
attempt gathers function-level evidence despite exactly these known compiler
aliases, while retaining a failed export gate and refusing any other drift.
