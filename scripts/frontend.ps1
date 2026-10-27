param(
    [ValidateSet('dev', 'build', 'test', 'format')]
    [string]$Command = 'build'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$nodeDirectory = Join-Path $projectRoot '.local\node'
$nodeExecutable = Join-Path $nodeDirectory 'node.exe'
$pnpmScript = Join-Path $nodeDirectory 'pnpm\bin\pnpm.mjs'
$originalPath = $env:PATH
try {
    $env:PATH = $nodeDirectory + ';' + $env:PATH
    & $nodeExecutable $pnpmScript --dir (Join-Path $projectRoot 'frontend') run $Command
    if ($LASTEXITCODE -ne 0) { throw "Frontend $Command failed." }
} finally {
    $env:PATH = $originalPath
}
