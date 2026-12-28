$ErrorActionPreference = "Stop"

py -3.11 -m venv .build-venv
if ($LASTEXITCODE -ne 0) { throw "Failed to create build environment." }
$python = Resolve-Path ".build-venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
& $python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Failed to install build dependencies." }

$vendor = Join-Path (Get-Location) "vendor"
New-Item -ItemType Directory -Force -Path $vendor | Out-Null
$archive = Join-Path $env:TEMP "deno-windows.zip"
$checksumFile = Join-Path $env:TEMP "deno-windows.zip.sha256sum"
$denoUrl = "https://github.com/denoland/deno/releases/download/v2.9.10/deno-x86_64-pc-windows-msvc.zip"
Invoke-WebRequest -Uri $denoUrl -OutFile $archive
$checksumUrl = "$denoUrl.sha256sum"
Invoke-WebRequest -Uri $checksumUrl -OutFile $checksumFile
$expectedHash = (Get-Content $checksumFile).Split()[0].ToLowerInvariant()
$actualHash = (Get-FileHash $archive -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $expectedHash) {
    throw "Deno archive checksum verification failed."
}
Expand-Archive -Path $archive -DestinationPath $vendor -Force
Remove-Item -Path $archive -Force
Remove-Item -Path $checksumFile -Force

& $python -m PyInstaller --clean desktop.spec
if ($LASTEXITCODE -ne 0) { throw "Failed to build the app." }
$iscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 not found: $iscc" }
& $iscc "installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Failed to build the installer." }
