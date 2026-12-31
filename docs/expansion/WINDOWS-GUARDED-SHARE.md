# Explicit Windows retained file-share guard (C01-R5 partial)

The Windows-only `windows-guarded-run` opts into a second, noninherited
kernel handle opened for read with only FILE_SHARE_READ. It never writes,
creates, truncates or deletes the selected artifact. OPEN_EXISTING and
FILE_FLAG_OPEN_REPARSE_POINT, disk-file type, normalized local fixed-drive
DOS path, non-reparse regular file attributes and bounded exact size are
required. A live incompatible write/delete handle or writable mapping
blocks guard acquisition by Windows sharing semantics.

The ordinary ALTRA read-only mapping is retained unchanged. Before reading
any model payload, the pinned BLOOD `std.os.with_win32_handle` API pins its
actual kernel handle and checks the full FILE_ID_INFO volume and 128-bit
file ID, and exact size, against the guard. Exact official Tiny SHA and
native graph roles are then checked, and identity/digest are rechecked
before final output. The guard lasts through mapping teardown; no global
file or process policy changes. The explicit hold 0..5000 ms is only for
bounded external verification; normal invocation chooses zero.

The independent hosted Windows x64 test checks real cross-process incompatible
write/truncate opens (including alternate hardlink), deletion/rename/replacement,
compatible reader and pre-existing writer refusal, exact native IDs, and
post-close recovery of real file operations. It touches only disposable
copies. It retains the exact native artifact and model identities, not file
paths or a fabricated OS claim.

Sources: [CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew),
[FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info),
[GetFileInformationByHandleEx](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfileinformationbyhandleex),
[GetFileType](https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-getfiletype).
This is temporary deny-write/delete sharing, not a kernel-sealed snapshot,
persistent immutability, raw-device/privileged kernel defense, general network
filesystem or cross-platform claim. Actual Windows qualification is held
until the exact hosted run passes. Default mapping, larger model families,
and macOS remain separate limitations.
