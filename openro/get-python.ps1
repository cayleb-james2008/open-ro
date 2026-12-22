# Gets Open-Ro its own copy of Python when this computer has none. Called by ro.cmd.
# Nothing is installed: it is one folder, checked against a known fingerprint, and deleting it removes everything.
param([Parameter(Mandatory)][string]$Private)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$version = '3.13.18'
$build = '20261215'
$chip = 'x86_64'
$sum = '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {
    $chip = 'aarch64'
    $sum = '5c4f730b340221d5513ca9f6490d85e987b7ea295287534bd03a5b4712e0b6db'
}
$temp = Join-Path $Private ('new-python-' + [guid]::NewGuid().ToString('N'))
try {
    [Console]::Error.WriteLine('Getting Open-Ro its own copy of Python. This happens once and takes about a minute.')
    New-Item -ItemType Directory -Force $temp | Out-Null
    $file = Join-Path $temp 'python.tar.gz'
    $name = "cpython-$version%2B$build-$chip-pc-windows-msvc-install_only_stripped.tar.gz"
    Invoke-WebRequest -UseBasicParsing -OutFile $file "https://github.com/astral-sh/python-build-standalone/releases/download/$build/$name"
    if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $sum) {
        throw 'The Python download does not match its known fingerprint, so it was thrown away.'
    }
    & "$env:SystemRoot\System32\tar.exe" -xzf $file -C $temp
    if ($LASTEXITCODE -ne 0) { throw 'The Python download could not be unpacked.' }
    $target = Join-Path $Private 'python'
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    Move-Item (Join-Path $temp 'python') $target
} catch {
    [Console]::Error.WriteLine("Python could not be fetched: $($_.Exception.Message)")
    exit 1
} finally {
    if (Test-Path $temp) { Remove-Item -Recurse -Force $temp }
}
