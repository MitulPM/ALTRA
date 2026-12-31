# Private CPU OCI artifact qualification

This optional hosted lane builds a local CPU-reference image from the exact
reviewed executable and source/license manifests, using the same official pinned
Fedora 44 platform and image-config digests as the RPM qualification. No
package manager or model is added by ALTRA. No registry publish or owner
installation occurs. The exact source binary remains intact.

The resulting private image has an unprivileged UID/GID, direct native entrypoint,
and one payload layer. A locally exported Docker archive is independently
verified against the image config and every uncompressed layer diff ID; the
only new layer must contain exactly the expected binary and documentation
hashes with correct ownership/modes. No model or GPU runtime is copied.
The actual native doctor and eight Tiny IDs must pass in read-only network-none
containers with read-only model mount and no capabilities. The generated image
tag is then removed. Static preparation alone is not actual image qualification;
GPU/backend variants, release signing, image SBOM/advisory completeness and
physical device compatibility remain separate and unqualified.
