# Separate hosted Docker OpenCode isolation variant

S62's bubblewrap job completed but its actual receipt reported
`blocked_sandbox_launch_or_harness_failure`, `named_host_accepted: false`
and stderr SHA-256 ed3471f7900377f86150471417911309833a36d664cb5af7409e139103f67ddf.
That receipt does not establish whether sandbox startup or the in-sandbox
harness failed; no named-host compatibility follows. Keep that original
negative result intact.

This separate workflow pins the Docker Official Image
[Python 3.12.16 slim-trixie linux/amd64](https://github.com/docker-library/repo-info/blob/master/repos/python/remote/3.12-slim-trixie.md):
exact platform manifest SHA-256
`c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`,
image configuration SHA-256
`723f5e668f1236dad0dddf33cafd94cf6761ae91d42885cc04213133fb41d6d9`.
No floating tag, npm installation, third-party provider, or container
image redistribution. The image's full OS package license/advisory
coverage is not established.

The hosted runner first verifies the same official OpenCode standalone
archive, BLOOD toolchain and Qwen weight SHA pins as the original lane.
Only the read-only verified inputs are mounted, not the repository,
Docker socket, real home or real credentials. Docker is pulled using a
fresh empty configuration; the platform manifest and configuration ID
are checked before execution. Run uses network none, UID/GID 65534,
read-only filesystem, no capabilities, no-new-privileges, private
bounded tmpfs home/work/tmp, PID/memory limits and no image pull during
execution. Independent container checks verify actual read-only mounts,
nonroot, no effective capabilities, no-new-privileges, exact loopback-only
interfaces, successful local TCP, refused reserved nonloopback address
and absent credentials before checking linked runtime ABI or launching
OpenCode.

The original shared native read-only canary/wire test runs unchanged
inside the verified container. The separate receipt distinguishes image,
container, isolation, runtime ABI and shared harness failure from actual
named host status. No alternative sandbox or model is attempted within
this job. A normal job conclusion is not a product acceptance claim;
only an actual positive `named_host_accepted` receipt qualifies this
specific read-only workflow.
