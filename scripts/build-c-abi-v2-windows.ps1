# Experimental x64 shared-only native v2 DLL; no static/import archive claim.
param([Parameter(Mandatory=$true)][string]$OutputDirectory,[string]$Blood="blood.exe")
$ErrorActionPreference="Stop"
if ($env:PROCESSOR_ARCHITECTURE -ne "AMD64") { throw "Native x64 required" }
$version=& $Blood --version
if ($LASTEXITCODE -ne 0 -or $version -ne 'blood 0.0.28 (#905363dd, store vintage #b6a0044a)') { throw "Pinned Windows BLOOD required" }
if (Test-Path -LiteralPath $OutputDirectory) { throw "Output directory must not exist" }
$root=Split-Path -Parent $PSScriptRoot
$out=(New-Item -Path $OutputDirectory -ItemType Directory).FullName
foreach ($dir in @("include","lib","licenses")) { New-Item -Path (Join-Path $out $dir) -ItemType Directory | Out-Null }
$env:BLOOD_OFFLINE="1"
$work=(New-Item -Path (Join-Path $out ".compiler-work") -ItemType Directory).FullName
try {
  $stage=(New-Item -Path (Join-Path $work "source") -ItemType Directory).FullName
  & python (Join-Path $root "scripts/stage-c-abi-v2.py") $root $stage
  if ($LASTEXITCODE -ne 0) { throw "ABI staging failed" }
  $header=Join-Path $out "include/altra_abi_v2.h"
  $dll=Join-Path $out "lib/altra_v2.dll"
  $raw=Join-Path $work "altra_v2.dll"
  Push-Location $stage
  try {
    & $Blood build --emit cdylib --rt-prefix altra_v2 --emit-header $header -o $raw
    if ($LASTEXITCODE -ne 0) { throw "DLL build failed" }
  } finally { Pop-Location }
  if ((Get-FileHash $header).Hash -ne (Get-FileHash (Join-Path $root "include/altra_abi_v2.h")).Hash) { throw "ABI header drift" }
  $receipt=& python (Join-Path $root "scripts/normalize-windows-abi.py") $raw $dll --abi v2
  if ($LASTEXITCODE -ne 0) { throw "Strict Windows DLL export normalization failed" }
  $receipt | Set-Content -LiteralPath (Join-Path $out "EXPORT-RECEIPT.json") -Encoding utf8
  Write-Output $receipt
} finally { Remove-Item -LiteralPath $work -Recurse -Force }
foreach ($file in @("LICENSE","NOTICE","docs/C-ABI-V2.md")) { Copy-Item (Join-Path $root $file) -Destination $out }
foreach ($name in @("llama.cpp-MIT.txt","BLOOD-MIT.txt","BLOOD-THIRD-PARTY-NOTICES.md","BLOOD-UNICODE-LICENSE.txt","Arm-Optimized-Routines-LICENSE.txt")) {
  Copy-Item (Join-Path $root "docs/licenses/$name") -Destination (Join-Path $out "licenses")
}
$manifest=Get-ChildItem -LiteralPath $out -Recurse -File | Sort-Object FullName | ForEach-Object {
  $relative=[IO.Path]::GetRelativePath($out,$_.FullName).Replace('\','/')
  "$( (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() )  $relative"
}
$manifest | Set-Content -LiteralPath (Join-Path $out "SHA256SUMS") -Encoding utf8
