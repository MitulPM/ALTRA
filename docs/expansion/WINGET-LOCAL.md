# WinGet local development package qualification

WinGet local YAML manifests are not enabled by default. Microsoft explicitly requires administrator approval for the `LocalManifestFiles` administrative setting. The hosted qualifier never enables this setting, changes group policy, installs or repairs App Installer, changes a source, accepts external source agreements, or uses an installer-hash, malware-scan or certificate-trust override. The existing Windows native package workflow reuses its verified binary and model; it retains a **held** receipt if the preinstalled manager or authorized settings are unavailable.

The conditional lane first reads WinGet's admin settings. Only when the local-manifest setting is already enabled by the external environment, all required safety bits are explicitly disabled, and the built-in Microsoft App Installer provenance is observed, may it attempt a private installation. It verifies the exact locally built publisher ZIP, checksum sidecar, metadata and all member digests, uses a unique package identifier and user scope with elevation prohibited, and asks WinGet to validate the manifest. The archive is served only on literal loopback over a temporary one-file HTTP endpoint, permitted by the documented manifest URL syntax. The installer SHA is mandatory; the test requires the actual official hash-mismatch code for a wrong digest before the positive install. No public URL or certificate pinning change is used. If WinGet refuses this local transport or any other operation, the result remains held; there is no fallback.

The positive lane requires actual WinGet installation, exact full payload and executable, native doctor identity and eight real TinyStories IDs, actual manager uninstall of the exact owned package, original registry inventory/environment and trust policy restoration, and unchanged source/model/sentinel. A successful manifest validation, workflow, or ZIP extraction alone does not establish package-manager acceptance. Public source publication remains out of scope.

Primary references:

- [Microsoft local manifest administrator requirement](https://learn.microsoft.com/windows/package-manager/winget/install#local-install)
- [Microsoft administrative settings defaults](https://github.com/microsoft/winget-cli/blob/master/src/PowerShell/Help/Microsoft.WinGet.Client/Disable-WinGetSetting.md)
- [Official installer manifest schema v1.6.0](https://github.com/microsoft/winget-cli/blob/master/schemas/JSON/manifests/v1.6.0/manifest.installer.1.6.0.json)
- [Microsoft WinGet return codes](https://github.com/microsoft/winget-cli/blob/master/doc/windows/package-manager/winget/returnCodes.md)
- [Microsoft uninstall command](https://learn.microsoft.com/windows/package-manager/winget/uninstall)

No actual WinGet install is claimed until the exact hosted qualification has passed all gates.
