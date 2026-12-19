[CmdletBinding()]
param([switch]$ConfigureGoogle)

$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $workspace '.runtime'
$clientFile = Join-Path $runtime 'google-dev-client-id.txt'
$clientPattern = '^[A-Za-z0-9_-]+\.apps\.googleusercontent\.com$'

if ($ConfigureGoogle) {
    $clientId = (Read-Host 'Google development Web client ID').Trim()
    if ($clientId -cnotmatch $clientPattern) { throw 'Enter a Google Web client ID.' }
    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    Set-Content -LiteralPath $clientFile -Value $clientId -Encoding ascii
    Write-Output 'Saved the development client ID under ignored .runtime configuration.'
    return
}

$listener = netstat.exe -ano -p tcp | Select-String '^\s*TCP\s+\S+:8004\s+\S+\s+LISTENING\s+\d+\s*$'
if ($listener) { throw 'Port 8004 is occupied. Verify the running listener before starting another SportSync Django instance.' }

$clientId = $env:SPORTSYNC_GOOGLE_DEV_CLIENT_ID
if (-not $clientId -and (Test-Path -LiteralPath $clientFile -PathType Leaf)) {
    $clientId = (Get-Content -LiteralPath $clientFile -Raw).Trim()
}
if ($clientId -and $clientId -cnotmatch $clientPattern) { throw 'The configured Google Web client ID is invalid.' }

$python = Join-Path $workspace '.venv/Scripts/python.exe'
$helper = Join-Path $PSScriptRoot 'local_mysql.py'
& $python $helper verify
if ($LASTEXITCODE -ne 0) { throw 'The isolated SportSync MySQL profiles could not be verified.' }
$previousClient = $env:SPORTSYNC_GOOGLE_DEV_CLIENT_ID
try {
    $env:SPORTSYNC_GOOGLE_DEV_CLIENT_ID = $clientId
    & $python $helper manage runtime runserver 127.0.0.1:8004 --noreload
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    $env:SPORTSYNC_GOOGLE_DEV_CLIENT_ID = $previousClient
}
