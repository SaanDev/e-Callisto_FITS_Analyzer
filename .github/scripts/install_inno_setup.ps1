# Make sure Inno Setup 6 (ISCC.exe) is on the GitHub Actions runner.
# Used by .github/workflows/windows-arm64.yml. The build scripts look for
# ISCC.exe on PATH and in the two standard install folders.
#
# Order: already installed → Chocolatey → the official installer from
# jrsoftware.org, silently. Inno Setup is an x86 program; Windows on ARM runs
# it under emulation, which is fine for building installers.

$ErrorActionPreference = "Stop"

function Find-Iscc {
    $fromPath = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($fromPath) { return $fromPath.Source }
    foreach ($p in @("C:\Program Files (x86)\Inno Setup 6\ISCC.exe", "C:\Program Files\Inno Setup 6\ISCC.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$iscc = Find-Iscc
if (-not $iscc -and (Get-Command choco.exe -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Inno Setup with Chocolatey"
    & choco.exe install innosetup --yes --no-progress
    if ($LASTEXITCODE -ne 0) { Write-Warning "choco install innosetup failed ($LASTEXITCODE); trying the official installer." }
    $iscc = Find-Iscc
}
if (-not $iscc) {
    Write-Host "Installing Inno Setup from jrsoftware.org"
    $setup = Join-Path $env:RUNNER_TEMP "innosetup.exe"
    Invoke-WebRequest -Uri "https://jrsoftware.org/download.php/is.exe" -OutFile $setup -UseBasicParsing
    $proc = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-" -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "The Inno Setup installer exited with code $($proc.ExitCode)." }
    $iscc = Find-Iscc
}
if (-not $iscc) { throw "Inno Setup is still missing after installing it." }

Write-Host "Inno Setup: $iscc"
