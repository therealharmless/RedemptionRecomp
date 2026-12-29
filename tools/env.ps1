# Put the portable RedemptionRecomp tools on PATH for this PowerShell session.
# Use: . .\RDR1Recomp\tools\env.ps1

$Tools = $PSScriptRoot
$env:PATH = "$(Join-Path $Tools 'llvm\bin');$(Join-Path $Tools 'ninja');$(Join-Path $Tools 'rexglue-sdk\win-amd64\bin');$env:PATH"
$env:CMAKE_PREFIX_PATH = "$(Join-Path $Tools 'rexglue-sdk\win-amd64');$env:CMAKE_PREFIX_PATH"
Write-Host "RedemptionRecomp tools are on PATH for this session."
