$ErrorActionPreference = 'Stop'
$cluster = Join-Path (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path '.private/postgres'
$data = Join-Path $cluster 'data'
$pgctl = Join-Path $cluster 'dist/pgsql/bin/pg_ctl.exe'
if (!(Test-Path -LiteralPath $data) -or !(Test-Path -LiteralPath $pgctl)) { return }
& $pgctl status -D $data
if ($LASTEXITCODE -eq 0) {
    & $pgctl stop -D $data -m fast -w -t 90
    if ($LASTEXITCODE -ne 0) {
        & $pgctl status -D $data
        if ($LASTEXITCODE -ne 3) { throw 'Workspace-owned PostgreSQL stop failed.' }
    }
} elseif ($LASTEXITCODE -ne 3) { throw 'Unable to establish workspace-owned database state.' }
