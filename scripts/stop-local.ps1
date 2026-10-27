$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$sessionFile = Join-Path $projectRoot '.local\processes.json'
if (Test-Path -LiteralPath $sessionFile) {
    $savedProcesses = Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
    foreach ($saved in $savedProcesses) {
        $running = Get-Process -Id $saved.id -ErrorAction SilentlyContinue
        if ($running -and $running.StartTime.ToUniversalTime().Ticks -eq $saved.started) {
            & "$env:SystemRoot\System32\taskkill.exe" /PID $running.Id /T /F *> $null
        }
    }
    '[]' | Set-Content -LiteralPath $sessionFile -Encoding utf8
}
$pgControl = Join-Path $projectRoot '.local\postgres\bin\pg_ctl.exe'
$pgData = Join-Path $projectRoot '.local\pgdata'
if ((Test-Path -LiteralPath $pgControl) -and (Test-Path -LiteralPath $pgData)) {
    & $pgControl -D $pgData status *> $null
    if ($LASTEXITCODE -eq 0) { & $pgControl -D $pgData stop -m fast }
}
Write-Output 'TicketFlow stopped. Database files and bookings are preserved.'
