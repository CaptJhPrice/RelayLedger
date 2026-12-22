$ErrorActionPreference = 'Stop'
$cluster = Join-Path (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path '.private/postgres'
$data = Join-Path $cluster 'data'
$pgctl = Join-Path $cluster 'dist/pgsql/bin/pg_ctl.exe'
if (!(Test-Path -LiteralPath (Join-Path $data 'PG_VERSION')) -or !(Test-Path -LiteralPath $pgctl)) {
    throw 'Workspace native cluster has not been initialized.'
}
& $pgctl status -D $data
if ($LASTEXITCODE -eq 0) { return }
if ($LASTEXITCODE -ne 3) { throw 'Unable to establish workspace-owned database state.' }
if (Get-NetTCPConnection -LocalPort 55432 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 55432 is occupied. No unrelated database will be stopped.'
}
& $pgctl start -D $data -l (Join-Path $cluster 'postgres.log') -w -t 30
if ($LASTEXITCODE -ne 0) { throw 'Owned PostgreSQL start failed.' }
