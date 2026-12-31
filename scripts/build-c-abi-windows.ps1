# Experimental native Windows x64 DLL. No network or privileged installation.
param([Parameter(Mandatory=$true)][string]$OutputDirectory,
      [string]$Blood="blood.exe")
$ErrorActionPreference = "Stop"
if ($env:PROCESSOR_ARCHITECTURE -ne "AMD64") { throw "Native x64 required" }
$version = & $Blood --version
if ($LASTEXITCODE -ne 0 -or $version -ne 'blood 0.0.28 (#905363dd, store vintage #b6a0044a)') { throw "Pinned Windows BLOOD required" }
if (Test-Path -LiteralPath $OutputDirectory) { throw "Output directory must not exist" }
$root = Split-Path -Parent $PSScriptRoot
$out = (New-Item -Path $OutputDirectory -ItemType Directory).FullName
foreach ($dir in @("include","lib","licenses")) { New-Item -Path (Join-Path $out $dir) -ItemType Directory | Out-Null }
$env:BLOOD_OFFLINE="1"
Push-Location $root
try {
  $header=Join-Path $out "include/altra_abi.h"
  $dll=Join-Path $out "lib/altra.dll"
  # Keep compiler-produced DLL/import archive out of the distributable tree.
  # v0.0.28 COFF emits unwanted runtime aliases despite --rt-prefix. Normalize
  # only the exact known trailing alias layout before generating any checksums.
  $staging=(New-Item -Path (Join-Path $out ".compiler-work") -ItemType Directory).FullName
  try {
    $rawDll=Join-Path $staging "altra.dll"
    & $Blood build --emit cdylib --rt-prefix altra_v1 --emit-header $header -o $rawDll
    if ($LASTEXITCODE -ne 0) { throw "DLL build failed" }
    if ((Get-FileHash $header).Hash -ne (Get-FileHash "include/altra_abi.h").Hash) { throw "ABI header drift" }
    $receipt = & python scripts/normalize-windows-abi.py $rawDll $dll
    if ($LASTEXITCODE -ne 0) { throw "Strict Windows DLL export normalization failed" }
    $receipt | Set-Content -LiteralPath (Join-Path $out "EXPORT-RECEIPT.json") -Encoding utf8
    Write-Output $receipt
  } finally {
    Remove-Item -LiteralPath $staging -Recurse -Force
  }
  Copy-Item LICENSE,NOTICE,docs/C-ABI.md -Destination $out
  foreach ($name in @("llama.cpp-MIT.txt","BLOOD-MIT.txt","BLOOD-THIRD-PARTY-NOTICES.md","BLOOD-UNICODE-LICENSE.txt","Arm-Optimized-Routines-LICENSE.txt")) {
    Copy-Item (Join-Path "docs/licenses" $name) -Destination (Join-Path $out "licenses")
  }
  @("format=altra-c-abi-v1","target=windows-x64","mode=shared","toolchain=$version","model_weights_bundled=false") |
    Set-Content -LiteralPath (Join-Path $out "BUILD-METADATA") -Encoding utf8
  $manifest=Get-ChildItem -LiteralPath $out -Recurse -File | Sort-Object FullName | ForEach-Object {
    $relative=[IO.Path]::GetRelativePath($out,$_.FullName).Replace('\','/')
    "$( (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() )  $relative"
  }
  $manifest | Set-Content -LiteralPath (Join-Path $out "SHA256SUMS") -Encoding utf8
} finally {
  Pop-Location
}
