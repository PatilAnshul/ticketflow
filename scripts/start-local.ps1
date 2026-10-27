$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $projectRoot '.venv\Scripts\python.exe'
$pgControl = Join-Path $projectRoot '.local\postgres\bin\pg_ctl.exe'
$pgData = Join-Path $projectRoot '.local\pgdata'
$sessionFile = Join-Path $projectRoot '.local\processes.json'
$viteScript = Join-Path $projectRoot 'frontend\node_modules\vite\bin\vite.js'
$nodeCommand = Get-Command node -ErrorAction SilentlyContinue
$nodeExecutable = if ($nodeCommand) { $nodeCommand.Source } else {
    Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
}

foreach ($requiredPath in @($pythonExecutable, $pgControl, $pgData, $nodeExecutable, $viteScript)) {
    if (-not (Test-Path -LiteralPath $requiredPath)) {
        throw "Local runtime missing: $requiredPath. Use the portable setup in README.md."
    }
}
if (Test-Path -LiteralPath $sessionFile) {
    $savedProcesses = Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
    foreach ($saved in $savedProcesses) {
        $running = Get-Process -Id $saved.id -ErrorAction SilentlyContinue
        if ($running -and $running.StartTime.ToUniversalTime().Ticks -eq $saved.started) {
            throw 'TicketFlow is already running. Open http://127.0.0.1:5173 or run stop-local.ps1 first.'
        }
    }
}

& $pgControl -D $pgData status *> $null
if ($LASTEXITCODE -ne 0) {
    & $pgControl -D $pgData -l (Join-Path $projectRoot '.local\postgres.log') -o '-h 127.0.0.1 -p 55433 -c timezone=UTC' start
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL could not start. Check .local\postgres.log.' }
}

$processRecords = @()
try {
    $apiProcess = Start-Process -FilePath $pythonExecutable -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory (Join-Path $projectRoot 'backend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot '.local\api.log') -RedirectStandardError (Join-Path $projectRoot '.local\api-error.log')
    $processRecords += @{ id = $apiProcess.Id; started = $apiProcess.StartTime.ToUniversalTime().Ticks; executable = $apiProcess.Path }
    $webProcess = Start-Process -FilePath $nodeExecutable -ArgumentList @(('"' + $viteScript + '"'), '--host', '127.0.0.1', '--port', '5173', '--strictPort') -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot '.local\web.log') -RedirectStandardError (Join-Path $projectRoot '.local\web-error.log')
    $processRecords += @{ id = $webProcess.Id; started = $webProcess.StartTime.ToUniversalTime().Ticks; executable = $webProcess.Path }
    $cleanupProcess = Start-Process -FilePath $pythonExecutable -ArgumentList @('-m', 'app.jobs.expire_holds') -WorkingDirectory (Join-Path $projectRoot 'backend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot '.local\cleanup.log') -RedirectStandardError (Join-Path $projectRoot '.local\cleanup-error.log')
    $processRecords += @{ id = $cleanupProcess.Id; started = $cleanupProcess.StartTime.ToUniversalTime().Ticks; executable = $cleanupProcess.Path }
    $processRecords | ConvertTo-Json | Set-Content -LiteralPath $sessionFile -Encoding utf8

    $ready = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ($apiProcess.HasExited -or $webProcess.HasExited -or $cleanupProcess.HasExited) { break }
        try {
            $apiReady = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
            $webReady = Invoke-WebRequest -Uri 'http://127.0.0.1:5173' -TimeoutSec 2 -UseBasicParsing
            if ($apiReady.status -eq 'ok' -and $webReady.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw 'Startup failed. Check the logs in .local and run stop-local.ps1 before retrying.' }
    Write-Output 'TicketFlow: http://127.0.0.1:5173'
    Write-Output 'API docs:   http://127.0.0.1:8000/docs'
    Write-Output 'Stop with:  .\scripts\stop-local.ps1'
} catch {
    foreach ($saved in $processRecords) {
        $running = Get-Process -Id $saved.id -ErrorAction SilentlyContinue
        if ($running -and $running.StartTime.ToUniversalTime().Ticks -eq $saved.started) {
            & "$env:SystemRoot\System32\taskkill.exe" /PID $running.Id /T /F *> $null
        }
    }
    throw
}
