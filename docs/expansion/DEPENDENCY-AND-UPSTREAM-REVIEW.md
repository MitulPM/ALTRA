# Dependency inventory and upstream discovery

The engine is BLOOD-native and the basic CPU artifact needs no Python,
Node, GPU SDK, comparator, network service or separately downloaded runtime.
Python tools in this document are independent repository maintenance tools,
not inference implementations. The optional Python SDK has no runtime
package dependencies; setuptools/wheel are build-only. Platform OS C runtime
and loader and optional OpenCL system driver are host-provided, not vendored
packages.

## C30-R5: review direct declared dependencies

Run from the repository root:

```sh
python3 tools/dependency_inventory.py --check
python3 -m unittest discover -s tests -p 'test_review_inventory.py' -v
```

The deterministic lock has the SHA-256 of first-party and incorporated
license notices, exact reviewed GitHub Actions commit pins, compiler and
comparator archive digests, every direct CI model input URL and expected
digest, and optional SDK build-only dependencies. The BLOOD toolchain is pinned
at 0.0.28; its per-target compiler archives are checksum-verified separately
by native CI. No license conclusion about a model permits redistribution
without reviewing its pinned source. The fixture with a mutable source
revision is still exact through its immutable content hash. The inventory
explicitly identifies platform OS build tools and unqualified model licenses.
This is not a transitive OS SBOM, vulnerability scan, release signature or
claim of cross-platform hardware support.

The offline CI checks the lock on pushes/PRs. New workflow action or artifact
identities, toolchain versions, optional SDK dependency contracts, license
bytes or references require explicit review. The tool refuses unreviewed
actions (including floating tags), artifacts without their reviewed hash in
the consuming workflow, and newly mandatory SDK runtime/native package
dependencies. The actual per-artifact integrity gate remains the existing CI
download/checksum/build process: inventory is not a security scanner.

To approve an explicit dependency change, inspect upstream origin, pinned
identity/digest, license notices, necessity, native and isolated tests, and
operational compatibility. Revise the reviewed identities/tool contract,
then:
```sh
python3 tools/dependency_inventory.py > docs/dependencies.lock.json
python3 tools/dependency_inventory.py --check
```
Review the diff. Do not automatically replace the lock or pull newer
toolchains from the upstream-discovery report.

## C26-R6: upstream format, architecture and driver-interface intake

Run explicitly when someone is reviewing supported formats:
```sh
python3 tools/upstream_inventory.py --refresh --baseline docs/upstream-inventory.json > /tmp/altra-upstream-review.json
```
Without --refresh no network is attempted. Only fixed public GitHub commit
and tree metadata endpoints for ggml-org/llama.cpp, KhronosGroup/OpenCL-Headers
and KhronosGroup/Vulkan-Headers are queried, each with bounded response size
and timeout; redirects, invalid hashes, truncated trees and missing scoped
records fail closed. The pinned llama.cpp b13368 reference is compared to
the current observed commit; the Khronos initial metadata inventory is a
starting baseline. The tool reads artifact-independent Git object hashes,
not source files or model weights, and never installs or executes external
code. A changed file hash marks an upstream contract review candidate even
when its filename remains unchanged.

The report is deterministic for the same exact repository revisions and
groups additions, removals and modifications by architecture, format and
architecture contract, backend implementation/contract and driver-interface
contract. Each candidate carries targeted triage: inspect new tensor roles
and reusable graph primitives against a real oracle, review parser changes
and numerical semantics, or examine update of backend and driver interfaces
with physical qualification before claiming support. Driver header changes
are **not** a deployed device/driver compatibility claim. The owner/operator
reviews the resulting diff and decides whether to update the committed
baseline. The refresh never changes compatibility status, executes upstream
code, downloads model weights, changes source, or applies automatic upgrades.
