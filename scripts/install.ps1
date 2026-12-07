# Install OpenRO on Windows. In PowerShell:
#   irm https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.ps1 | iex
# Puts OpenRO in %LOCALAPPDATA%\OpenRO and adds a Start menu shortcut. Checks the download first.
$ErrorActionPreference = 'Stop'
$target = 'x86_64-pc-windows-msvc'
$asset = "openro-rs-$target.exe"
$base = 'https://github.com/cayleb-james2008/open-ro/releases/latest/download'
$dir = Join-Path $env:LOCALAPPDATA 'OpenRO'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("openro-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force $tmp, $dir | Out-Null
try {
    Write-Host 'Downloading OpenRO ...'
    $ProgressPreference = 'SilentlyContinue'
    try {
        Invoke-WebRequest "$base/$asset" -OutFile "$tmp\openro.exe"
        Invoke-WebRequest "$base/SHA256SUMS" -OutFile "$tmp\SHA256SUMS"
    } catch {
        throw 'Download failed. Check your internet connection and try again.'
    }
    $want = (Get-Content "$tmp\SHA256SUMS" | Where-Object { $_ -match "\s$([regex]::Escape($asset))$" } | ForEach-Object { ($_ -split '\s+')[0] })
    $got = (Get-FileHash "$tmp\openro.exe" -Algorithm SHA256).Hash.ToLower()
    if (-not $want -or $got -ne $want.ToLower()) { throw 'The download did not match its checksum, so it was not installed.' }
    Get-Process openro -ErrorAction SilentlyContinue | Stop-Process -Force
    Move-Item -Force "$tmp\openro.exe" "$dir\openro.exe"
    $lnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'OpenRO.lnk'
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $s.TargetPath = "$dir\openro.exe"; $s.WorkingDirectory = $dir; $s.Save()
    Write-Host "Installed to $dir. Open OpenRO from the Start menu."
    Start-Process "$dir\openro.exe" -WorkingDirectory $dir
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
