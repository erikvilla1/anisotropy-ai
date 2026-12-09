<#
The agents' trace viewer on this Windows machine, in one command (ADR-0191 amendment 12). From the repository:

    scripts\agent-dashboard              # start the viewer if it is not running, send the latest 20 requests, open the page
    scripts\agent-dashboard -Latest 50   # more requests
    scripts\agent-dashboard -Setup       # once: make the login that can only read traces and store its address for this Windows user
    scripts\agent-dashboard -Stop        # stop the viewer

The viewer is Arize Phoenix, run on this machine alone (`uvx arize-phoenix serve`, http://localhost:6006); what it shows rests in
%LOCALAPPDATA%\Anisotropy\phoenix and goes nowhere else. It runs with no window (a click in a console window pauses the program in
it, and the viewer then answers nothing); its lines go to %LOCALAPPDATA%\Anisotropy\phoenix.log. The requests are read from the hosted database with a login that can call
one function and read no table (scripts/create-trace-reader.py): names, states, times, token counts and cost, never a sentence, an
email, a prompt or an answer. Its address is stored encrypted for this Windows user (DPAPI) in %LOCALAPPDATA%\Anisotropy, outside the
repository, and is never printed.

-Setup needs the owner's address for this one run: DATABASE_URL_UNPOOLED in this window, else the Neon CLI signed in
(`neon connection-string production`). Run it again to replace the login's password.
#>
param([int]$Latest = 20, [switch]$Setup, [switch]$Stop, [switch]$NoBrowser)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$home_ = Join-Path $env:LOCALAPPDATA "Anisotropy"
$stored = Join-Path $home_ "trace-reader.dat"
$page = "http://127.0.0.1:6006"  # not localhost: the viewer listens on 127.0.0.1 alone, and each localhost connection first tries ::1 (about 2 s on Windows)
New-Item -ItemType Directory -Force -Path $home_ | Out-Null

function Stop-With([string]$words) { Write-Host $words -ForegroundColor Red; exit 1 }

if ($Stop) {
    $owners = @(Get-NetTCPConnection -LocalPort 6006 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique)
    if (-not $owners) { Write-Host "The viewer is not running."; exit 0 }
    foreach ($owner in $owners) { Stop-Process -Id $owner -Force }
    Write-Host "The viewer is stopped. What it held stays in $home_\phoenix."
    exit 0
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Stop-With "uv is not installed: https://docs.astral.sh/uv/" }

if ($Setup) {
    $had = $env:DATABASE_URL_UNPOOLED
    try {
        if (-not $env:DATABASE_URL_UNPOOLED) {
            if (-not (Get-Command neon -ErrorAction SilentlyContinue)) {
                Stop-With "Set DATABASE_URL_UNPOOLED to the owner's address in this window, or sign in to the Neon CLI (neon auth), then run -Setup again."
            }
            $env:DATABASE_URL_UNPOOLED = (& neon connection-string production | Select-Object -Last 1)
        }
        $address = (& uv run --project (Join-Path $repo "api") python (Join-Path $repo "scripts\create-trace-reader.py") --address-only | Select-Object -Last 1)
        if ($LASTEXITCODE -ne 0 -or -not $address) { Stop-With "The login was not made. Read the lines above." }
        ConvertTo-SecureString $address -AsPlainText -Force | ConvertFrom-SecureString | Set-Content -Path $stored -Encoding ascii
        $address = $null
    } finally { $env:DATABASE_URL_UNPOOLED = $had }
    Write-Host "The login that reads traces is made, and its address is stored for this Windows user. Now run: scripts\agent-dashboard"
    exit 0
}

if (-not (Test-Path $stored)) { Stop-With "No stored login yet. Run once: scripts\agent-dashboard -Setup" }

function Test-Viewer {
    try { Invoke-WebRequest -Uri $page -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

if (-not (Test-Viewer)) {
    Write-Host "Starting the viewer (the first start downloads it, a few minutes) ..."
    $env:PHOENIX_WORKING_DIR = Join-Path $home_ "phoenix"
    $log = Join-Path $home_ "phoenix.log"
    Start-Process -FilePath "uvx" -ArgumentList "arize-phoenix", "serve" -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $until = (Get-Date).AddMinutes(10)
    while (-not (Test-Viewer)) {
        if ((Get-Date) -gt $until) { Stop-With "The viewer did not start in 10 minutes. Read $home_\phoenix.log.err for why." }
        Start-Sleep -Seconds 3
    }
}

try {
    $secure = Get-Content -Path $stored | ConvertTo-SecureString
    $env:TRACE_READER_DATABASE_URL = [System.Net.NetworkCredential]::new("", $secure).Password
    $env:NO_PROXY = "localhost,127.0.0.1"
    & uv run --project (Join-Path $repo "api") --with opentelemetry-sdk --with opentelemetry-exporter-otlp-proto-http `
        python (Join-Path $repo "scripts\trace-export.py") --latest $Latest --endpoint "$page/v1/traces"
    if ($LASTEXITCODE -ne 0) { Stop-With "The requests were not sent. Read the lines above. If the login is refused, run: scripts\agent-dashboard -Setup" }
} finally { Remove-Item Env:TRACE_READER_DATABASE_URL -ErrorAction SilentlyContinue }

if (-not $NoBrowser) { Start-Process "$page/projects" }
Write-Host "The viewer is at $page. It keeps running with no window; to stop it: scripts\agent-dashboard -Stop"
