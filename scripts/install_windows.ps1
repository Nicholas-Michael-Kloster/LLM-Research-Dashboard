$ErrorActionPreference = "Stop"

$Repo = "Nicholas-Michael-Kloster/LLM-Research-Dashboard"
$InstallerName = "GEM-Setup-Windows-x64.exe"
$SumsName = "SHA384SUMS.release.txt"
$BaseUrl = "https://github.com/$Repo/releases/latest/download"

$TmpDir = Join-Path $env:TEMP ("gem_win_install_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $TmpDir -Force | Out-Null

try {
    $ExePath = Join-Path $TmpDir $InstallerName
    $SumsPath = Join-Path $TmpDir $SumsName

    Write-Host "[GEM Windows Installer] Downloading $InstallerName and $SumsName..."
    Invoke-WebRequest -Uri "$BaseUrl/$InstallerName" -OutFile $ExePath
    Invoke-WebRequest -Uri "$BaseUrl/$SumsName" -OutFile $SumsPath

    Write-Host "[GEM Windows Installer] Verifying SHA-384 checksum..."
    $ExpectedLine = Select-String -Path $SumsPath -Pattern "  $InstallerName$" | Select-Object -First 1
    if (-not $ExpectedLine) {
        throw "Could not find $InstallerName in $SumsName"
    }
    $Expected = ($ExpectedLine.Line -split "\s+")[0].ToLowerInvariant()
    $Actual = (Get-FileHash -Path $ExePath -Algorithm SHA384).Hash.ToLowerInvariant()
    if ($Expected -ne $Actual) {
        throw "SHA-384 mismatch for $InstallerName (expected=$Expected actual=$Actual)"
    }
    Write-Host "[GEM Windows Installer] SHA-384 OK ($($Actual.Substring(0, 24))...)"

    Unblock-File -Path $ExePath -ErrorAction SilentlyContinue
    Write-Host "[GEM Windows Installer] Running per-user installer..."
    Start-Process -FilePath $ExePath -ArgumentList "/VERYSILENT", "/NORESTART" -Wait

    $InstalledExe = Join-Path $env:LOCALAPPDATA "Programs\GEM-LLM-Research-Dashboard\GEM.exe"
    if (Test-Path $InstalledExe) {
        Write-Host "[GEM Windows Installer] Running native self-test..."
        & $InstalledExe --self-test
        Write-Host ""
        Write-Host "Installed native GEM to $InstalledExe"
        Write-Host "Launch from Start Menu ('GEM LLM Research Dashboard') or run: $InstalledExe"
    } else {
        Write-Host "Installed GEM successfully. Launch from Start Menu ('GEM LLM Research Dashboard')."
    }
} finally {
    Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
}
