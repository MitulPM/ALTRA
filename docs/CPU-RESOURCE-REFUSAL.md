# CPU resource refusal and recovery

Linux process admission intersects observed available RAM/cgroup headroom with
actual RLIMIT_AS soft limit minus `/proc/self/status` VmSize. Address space is
not physical memory; it is a separate conservative upper bound. Unreadable or
malformed limit information refuses Linux admission; an observed unlimited
limit adds no extra bound. `doctor --json` reports the actual process ceiling
separately. Windows and macOS existing native memory observers are unchanged.

Ordinary decoder-only generation and Tiny/Qwen listeners return normal refusal
exit 2 before output/listening when admission fails. A budget is not a promise
that allocation will succeed later, nor a guarantee against an asynchronous
system OOM kill. Physical device loss is unqualified.

`tests/verify_cpu_resource_refusal.py` uses a genuine per-child Linux RLIMIT_AS,
verifies the native observer, low-budget refusal and no listener/output, and
optionally proves an independent kernel ENOMEM on the exact larger model file
under the same limit. It never induces whole-system memory pressure or OOM kill.
It checks a normal restart, explicit private-session recovery/erase, failed
low-budget history publication, wrong revision and public input refusal, and
no automatic persistent history. Existing native queue and cancellation
witnesses cover actual expired/cancelled requests and cleared pending work.
