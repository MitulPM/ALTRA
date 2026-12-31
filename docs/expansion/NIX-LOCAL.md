# Disposable local Nix development package

The optional qualification uses the Nix project's official Linux/amd64 OCI image
2.36.1, with registry platform manifest and config digests pinned independently,
and the upstream 0.19.2 static PatchELF archive and executable hashes pinned.
No nixpkgs fetch/evaluation, channels, flakes, host store or public cache is used.
The original native executable and all source/license files remain byte-identical
in the immutable payload. The installed executable is explicitly ELF-relocated
to the image's admitted glibc loader and library directory; it has a different
SHA256. Independent .text and .rodata hashes must remain identical. Native doctor
must report the relocated executable digest and original model digest; native
Tiny generation must match eight exact reference IDs without root privilege.

The derivation builds from exact registered store inputs and the pinned image's
existing bash/coreutils/glibc closure. Nix sandbox is disabled only inside the
fresh network-none disposable container, which has no writable host bind. Nix
actually installs into an explicit temporary profile, verifies its store path,
 removes the package and old profile generations, and deletes the exact output
without global garbage collection, then discards the container. No release,
cache upload, signed binary, physical NixOS laptop, older ISA or broader
cross-platform package acceptance is implied. Static preparation alone does
not establish actual Nix build/install/uninstall acceptance.
