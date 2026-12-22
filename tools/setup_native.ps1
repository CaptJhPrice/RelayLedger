param(
    [Parameter(Mandatory = $true)][string]$PostgresArchive,
    [switch]$SkipBrowser
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed with exit code $LASTEXITCODE" }
}

$archive = (Resolve-Path -LiteralPath $PostgresArchive).Path
$expectedHash = 'C9BF7CEC5FC3943BD89A3212DB22D23394B1B14FA021432395BD1CBD05E77347'
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expectedHash) {
    throw 'PostgreSQL archive does not match the reviewed 18.7 Windows release.'
}
Push-Location (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$started = $false
$previousPipCache = $env:PIP_NO_CACHE_DIR
$previousNpmCache = $env:npm_config_cache
try {
    if (Test-Path -LiteralPath '.private') { throw 'Fresh setup requires a checkout without .private. Existing data was preserved.' }
    if (Get-NetTCPConnection -LocalPort 55432 -State Listen -ErrorAction SilentlyContinue) {
        throw 'Port 55432 is occupied. Stop only the workspace-owned cluster before fresh setup.'
    }
    $private = (New-Item -ItemType Directory -Path '.private').FullName
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    Invoke-Checked 'icacls.exe' @($private, '/inheritance:r', '/grant:r', "*${sid}:(OI)(CI)F", '*S-1-5-18:(OI)(CI)F')
    $cluster = (New-Item -ItemType Directory -Path '.private/postgres').FullName
    $dist = Join-Path $cluster 'dist'
    Expand-Archive -LiteralPath $archive -DestinationPath $dist
    $bin = Join-Path $dist 'pgsql/bin'
    $data = Join-Path $cluster 'data'
    $pwfile = Join-Path $cluster 'bootstrap.pw'
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $bytes = New-Object byte[] 48
        $random.GetBytes($bytes)
        [IO.File]::WriteAllText($pwfile, [Convert]::ToBase64String($bytes), [Text.Encoding]::ASCII)
    } finally { $random.Dispose() }
    Invoke-Checked (Join-Path $bin 'initdb.exe') @('-D', $data, '-U', 'rl_bootstrap', '-A', 'scram-sha-256', '--pwfile', $pwfile, '--encoding=UTF8', '--locale=C')
    Add-Content -LiteralPath (Join-Path $data 'postgresql.conf') -Value @("listen_addresses = '127.0.0.1'", 'port = 55432') -Encoding ASCII
    Invoke-Checked (Join-Path $bin 'pg_ctl.exe') @('start', '-D', $data, '-l', (Join-Path $cluster 'postgres.log'), '-w', '-t', '30')
    $started = $true
    $env:PIP_NO_CACHE_DIR = '1'
    $env:npm_config_cache = Join-Path $private 'npm-cache'
    Invoke-Checked 'py.exe' @('-3.13', '-m', 'venv', '.venv')
    $python = (Resolve-Path '.venv/Scripts/python.exe').Path
    Invoke-Checked $python @('-m', 'pip', 'install', '-r', 'requirements.lock')
    Invoke-Checked $python @('-m', 'pip', 'install', '--no-deps', '--no-build-isolation', '-e', '.')
    Invoke-Checked 'npm.cmd' @('--prefix', 'web', 'ci')
    if (-not $SkipBrowser) {
        $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $private 'playwright'
        Invoke-Checked (Resolve-Path 'web/node_modules/.bin/playwright.cmd').Path @('install', 'chromium')
    }
    foreach ($profile in @('demo', 'test', 'baseline', 'candidate', 'migration', 'queue', 'lab', 'release')) {
        Invoke-Checked $python @('-m', 'tools.db.bootstrap', '--profile', $profile)
        Invoke-Checked $python @('-m', 'tools.db.migrate', 'upgrade', '--profile', $profile)
        if ($profile -ne 'migration') { Invoke-Checked $python @('-m', 'tools.seed', '--profile', $profile) }
    }
    if ($env:GITHUB_OUTPUT) { Add-Content -LiteralPath $env:GITHUB_OUTPUT -Value 'cluster_started=true' -Encoding UTF8 }
    Write-Output 'Native setup succeeded. Use the workspace-local Playwright path for browser tests.'
} catch {
    if ($started) { & (Join-Path $PSScriptRoot 'stop_native_db.ps1') }
    throw
} finally {
    $env:PIP_NO_CACHE_DIR = $previousPipCache
    $env:npm_config_cache = $previousNpmCache
    Pop-Location
}
