$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$AppDir = Split-Path -Parent $PSScriptRoot
$VendorDir = Join-Path $AppDir "vendor"
$UserDir = Split-Path -Parent $AppDir
$Port = if ($env:ALTERED_PROXIES_PORT) { $env:ALTERED_PROXIES_PORT } else { "1111" }
$PythonVersion = if ($env:ALTERED_PROXIES_PYTHON) { $env:ALTERED_PROXIES_PYTHON } else { "3.13" }
$UvDir = Join-Path $AppDir ".uv-bin"
$UvExe = Join-Path $UvDir "uv.exe"

$AlteredDbUrl = "https://github.com/PolluxTroy0/Altered-TCG-Card-Database.git"
$AlteredDbBranch = "main"
$MpcAutofillUrl = "https://github.com/chilli-axe/mpc-autofill.git"
$MpcAutofillBranch = "master"

Set-Location $AppDir

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message"
}

function Stop-WithMessage {
    param([string]$Message)
    Write-Host ""
    Write-Host "Setup stopped: $Message" -ForegroundColor Red
    Write-Host "Press Enter to close this window."
    [void][System.Console]::ReadLine()
    exit 1
}

function Invoke-Download {
    param(
        [string]$Url,
        [string]$OutputPath
    )

    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $Url -OutFile $OutputPath -UseBasicParsing
}

function Ensure-Uv {
    $existing = Get-Command uv -ErrorAction SilentlyContinue
    if ($existing) {
        $script:UvExe = $existing.Source
        Write-Host "Using uv at $script:UvExe"
        return
    }

    if (Test-Path $script:UvExe) {
        Write-Host "Using local uv at $script:UvExe"
        return
    }

    Write-Step "Installing uv"
    New-Item -ItemType Directory -Force -Path $script:UvDir | Out-Null

    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $env:UV_UNMANAGED_INSTALL = $script:UvDir
    try {
        Invoke-Expression (Invoke-RestMethod -Uri "https://astral.sh/uv/install.ps1" -UseBasicParsing)
    }
    finally {
        Remove-Item Env:\UV_UNMANAGED_INSTALL -ErrorAction SilentlyContinue
    }

    if (-not (Test-Path $script:UvExe)) {
        Stop-WithMessage "uv was not installed at $script:UvExe."
    }
}

function Ensure-ExternalRepo {
    param(
        [string]$Directory,
        [string]$RepoUrl,
        [string]$Branch
    )

    $target = Join-Path $script:VendorDir $Directory
    $gitDir = Join-Path $target ".git"
    $git = Get-Command git -ErrorAction SilentlyContinue

    if (Test-Path $gitDir) {
        if (($env:ALTERED_PROXIES_UPDATE_REPOS -eq "1") -and $git) {
            Write-Step "Updating $Directory"
            & git -C $target pull --ff-only
        }
        else {
            Write-Step "$Directory already exists"
            Write-Host "Using the existing checkout."
        }
        return
    }

    if ((Test-Path $target) -and ((Get-ChildItem -LiteralPath $target -Force | Select-Object -First 1) -ne $null)) {
        Write-Step "$Directory already exists"
        Write-Host "Using the existing folder."
        return
    }

    if ($git) {
        Write-Step "Cloning $Directory"
        & git clone --depth 1 --branch $Branch $RepoUrl $target
        return
    }

    Write-Step "Downloading $Directory"
    $archiveUrl = $RepoUrl -replace "\.git$", ""
    $archiveUrl = "$archiveUrl/archive/refs/heads/$Branch.zip"
    $tmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

    try {
        $zipPath = Join-Path $tmpDir "repo.zip"
        Invoke-Download -Url $archiveUrl -OutputPath $zipPath
        Expand-Archive -Path $zipPath -DestinationPath $tmpDir -Force

        $extracted = Get-ChildItem -LiteralPath $tmpDir -Directory | Select-Object -First 1
        if ($null -eq $extracted) {
            Stop-WithMessage "Downloaded archive for $Directory did not contain a folder."
        }

        if (Test-Path $target) {
            Remove-Item -LiteralPath $target -Recurse -Force
        }
        Move-Item -LiteralPath $extracted.FullName -Destination $target
    }
    finally {
        Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Test-UrlReady {
    param([string]$Url)

    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return [int]$response.StatusCode -ge 200 -and [int]$response.StatusCode -lt 500
    }
    catch {
        return $false
    }
}

function Start-BrowserWhenReady {
    param(
        [string]$ReadyUrl,
        [string]$OpenUrl
    )

    Start-Job -ScriptBlock {
        param($ReadyUrl, $OpenUrl)

        for ($i = 0; $i -lt 60; $i++) {
            try {
                Invoke-WebRequest -Uri $ReadyUrl -UseBasicParsing -TimeoutSec 2 | Out-Null
                Start-Process $OpenUrl
                return
            }
            catch {
                Start-Sleep -Seconds 1
            }
        }

        Write-Host "The browser did not open automatically. Try $OpenUrl"
    } -ArgumentList $ReadyUrl, $OpenUrl
}

Write-Step "Preparing Altered Proxy Browser"
New-Item -ItemType Directory -Force -Path $VendorDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $UserDir "output\print") | Out-Null
Ensure-Uv
Ensure-ExternalRepo -Directory "Altered-TCG-Card-Database" -RepoUrl $AlteredDbUrl -Branch $AlteredDbBranch
Ensure-ExternalRepo -Directory "mpc-autofill" -RepoUrl $MpcAutofillUrl -Branch $MpcAutofillBranch

Write-Step "Installing Python and app dependencies"
& $UvExe sync --python $PythonVersion

$openUrl = "http://127.0.0.1:$Port/"
$readyUrl = "http://127.0.0.1:$Port/api/filters"

if (Test-UrlReady -Url $readyUrl) {
    Write-Step "Altered Proxy Browser is already running"
    Start-Process $openUrl
    exit 0
}

Write-Step "Starting Altered Proxy Browser"
Write-Host "When the browser opens, keep this window open while using the app."
Write-Host "Local address: $openUrl"

$browserJob = Start-BrowserWhenReady -ReadyUrl $readyUrl -OpenUrl $openUrl
Set-Location (Join-Path $AppDir "card-browser")
try {
    & $UvExe run --project $AppDir python -m uvicorn app:app --host 127.0.0.1 --port $Port
}
finally {
    if ($browserJob) {
        Stop-Job $browserJob -ErrorAction SilentlyContinue
        Remove-Job $browserJob -ErrorAction SilentlyContinue
    }
}
