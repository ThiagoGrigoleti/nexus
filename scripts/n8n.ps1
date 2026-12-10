[CmdletBinding()]
param(
    [ValidateSet('install', 'start', 'import', 'list', 'publish', 'unpublish', 'status', 'execute')]
    [string]$Action = 'start',
    [ValidateSet('health', 'report', 'muse')]
    [string]$Workflow
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$data = Join-Path $project 'data'
$toolsRoot = Join-Path $data 'n8n-tools'
$userFolder = Join-Path $data 'n8n'
$storage = Join-Path $userFolder '.n8n'
$sqlite = Join-Path $storage 'database.sqlite'
$nodePrefix = Join-Path $toolsRoot 'node'
$n8nPrefix = Join-Path $toolsRoot 'n8n'
$node = Join-Path $nodePrefix 'node_modules/node/bin/node.exe'
$n8n = Join-Path $n8nPrefix 'node_modules/n8n/bin/n8n'
$nodeVersion = '24.13.0'
$n8nVersion = '2.49.9'
$workflows = @{
    health = @{ Id = 'nexusHealthLocal'; File = 'nexus-health.json' }
    report = @{ Id = 'nexusOfficeLocal'; File = 'nexus-office-report.json' }
    muse = @{ Id = 'nexusMusePollLocal'; File = 'nexus-muse-poll.json' }
}

function Assert-LocalPath([string]$Candidate) {
    $Current = [IO.Path]::GetFullPath($Candidate)
    $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Current))
    if ($Current.StartsWith('\\') -or $Drive.DriveType -ne [IO.DriveType]::Fixed) {
        throw "Expected a fixed local drive: $Candidate"
    }
    while ($Current) {
        $Item = Get-Item -LiteralPath $Current -Force -ErrorAction SilentlyContinue
        if ($Item -and ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Reparse points are disabled in n8n paths: $Current"
        }
        $Current = [IO.Path]::GetDirectoryName($Current)
    }
}

function Invoke-Native([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command exited with code ${LASTEXITCODE}: $Command"
    }
}

Assert-LocalPath $sqlite
Assert-LocalPath $node
Assert-LocalPath $n8n

if ($Action -eq 'install') {
    $npm = (Get-Command npm.cmd).Source
    $npmCli = Join-Path (Split-Path -Parent $npm) 'node_modules/npm/bin/npm-cli.js'
    if (!(Test-Path -LiteralPath $npmCli -PathType Leaf)) {
        throw 'Expected npm.cmd and its npm CLI from a standard Node.js Windows installation.'
    }
    $previousPath = $env:Path
    $previousCache = $env:npm_config_cache
    try {
        $env:npm_config_cache = Join-Path $toolsRoot 'npm-cache'
        Invoke-Native $npm @('install', '--prefix', $nodePrefix, '--no-audit', '--no-fund', '--save-exact', "node@$nodeVersion")
        $env:Path = "$(Split-Path -Parent $node);$previousPath"
        Invoke-Native $node @($npmCli, 'install', '--prefix', $n8nPrefix, '--no-audit', '--no-fund', '--save-exact', "n8n@$n8nVersion")
    } finally {
        $env:Path = $previousPath
        $env:npm_config_cache = $previousCache
    }
    return
}

if (!(Test-Path -LiteralPath $node -PathType Leaf) -or !(Test-Path -LiteralPath $n8n -PathType Leaf)) {
    throw 'Node and n8n are missing. Run scripts/n8n.ps1 install.'
}

if (Test-Path -LiteralPath $sqlite) {
    # Check a read-only connection to the exact SQLite file before operating on it.
    $inspect = @'
const { DatabaseSync } = require('node:sqlite');
const path = require('node:path');
const db = new DatabaseSync(process.argv[1], {readOnly: true});
const databases = db.prepare('PRAGMA database_list').all();
db.close();
if (databases.length !== 1 || path.normalize(databases[0].file) !== path.normalize(process.argv[1])) process.exit(1);
'@
    Invoke-Native $node @('--disable-warning=ExperimentalWarning', '-e', $inspect, $sqlite)
}
Write-Host "SQLite local do n8n: $sqlite"

if ($Action -eq 'status') {
    if (!(Test-Path -LiteralPath $sqlite -PathType Leaf)) {
        throw 'Persistent SQLite file could not be confirmed.'
    }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort 5678 -ErrorAction SilentlyContinue)
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1') {
        throw 'Expected only a loopback listener on port 5678.'
    }
    $ready = Invoke-RestMethod -Uri 'http://127.0.0.1:5678/healthz/readiness' -TimeoutSec 5
    if ($ready.status -ne 'ok') {
        throw 'n8n readiness could not be confirmed.'
    }
    [pscustomobject]@{ Status = $ready.status; Address = '127.0.0.1:5678'; ProcessId = $listeners[0].OwningProcess }
    return
}

if ($Action -in 'import', 'publish', 'unpublish', 'execute' -and !$Workflow) {
    throw 'Specify -Workflow health, report or muse.'
}
if ($Action -in 'start', 'import', 'publish', 'unpublish', 'execute') {
    # A second server and offline writes must not share a running instance.
    $port = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 5678)
    $port.ExclusiveAddressUse = $true
    try { $port.Start() } catch { throw 'Port 5678 is in use. Stop the n8n instance before starting or changing workflows.' }
    finally { $port.Stop() }
}

$settings = @{
    DB_TYPE = 'sqlite'
    DB_SQLITE_DATABASE = 'database.sqlite'
    DB_SQLITE_POOL_SIZE = '2'
    N8N_USER_FOLDER = $userFolder
    N8N_HOST = '127.0.0.1'
    N8N_LISTEN_ADDRESS = '127.0.0.1'
    N8N_PORT = '5678'
    N8N_PROTOCOL = 'http'
    N8N_EDITOR_BASE_URL = 'http://127.0.0.1:5678/'
    WEBHOOK_URL = 'http://127.0.0.1:5678/'
    N8N_SECURE_COOKIE = 'false'
    N8N_DIAGNOSTICS_ENABLED = 'false'
    N8N_VERSION_NOTIFICATIONS_ENABLED = 'false'
    N8N_TEMPLATES_ENABLED = 'false'
    N8N_PERSONALIZATION_ENABLED = 'false'
    N8N_COMMUNITY_PACKAGES_ENABLED = 'false'
    N8N_PUBLIC_API_DISABLED = 'true'
    N8N_RUNNERS_ENABLED = 'false'
    N8N_LICENSE_AUTO_RENEW_ENABLED = 'false'
    N8N_SSRF_PROTECTION_ENABLED = 'true'
    N8N_SSRF_ALLOWED_IP_RANGES = '127.0.0.1/32'
    GENERIC_TIMEZONE = 'America/Sao_Paulo'
    TZ = 'America/Sao_Paulo'
    EXECUTIONS_MODE = 'regular'
    EXECUTIONS_DATA_PRUNE = 'true'
    EXECUTIONS_DATA_MAX_AGE = '168'
    EXECUTIONS_DATA_PRUNE_MAX_COUNT = '1000'
    NO_PROXY = '127.0.0.1,localhost'
}

# Isolate this instance from inherited database, service, proxy and n8n settings.
$inherited = Get-ChildItem Env: | Where-Object Name -Match '^(DB_|N8N_|EXECUTIONS_|QUEUE_|WEBHOOK_|OTEL_|NODE_CONFIG|NODE_ENV$|E2E_TESTS$|GENERIC_TIMEZONE$|TZ$|HTTPS?_PROXY$|ALL_PROXY$|NO_PROXY$|NODE_OPTIONS$|NODE_PATH$)'
$positioned = $false
$previous = @{}
foreach ($entry in $inherited) {
    $previous[$entry.Name] = $entry.Value
    [Environment]::SetEnvironmentVariable($entry.Name, $null, 'Process')
}
try {
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
    New-Item -ItemType Directory -Path $userFolder -Force | Out-Null
    if (Test-Path -LiteralPath (Join-Path $userFolder '.env')) {
        throw 'Remove the .env file from the isolated n8n working directory before continuing.'
    }
    Push-Location -LiteralPath $userFolder
    $positioned = $true
    switch ($Action) {
        'start' { Invoke-Native $node @($n8n, 'start') }
        'import' {
            $file = Join-Path (Join-Path $project 'workflows') $workflows[$Workflow].File
            Invoke-Native $node @($n8n, 'import:workflow', "--input=$file")
        }
        'list' { Invoke-Native $node @($n8n, 'list:workflow') }
        'execute' { Invoke-Native $node @($n8n, 'execute', "--id=$($workflows[$Workflow].Id)") }
        'publish' { Invoke-Native $node @($n8n, 'publish:workflow', "--id=$($workflows[$Workflow].Id)") }
        'unpublish' { Invoke-Native $node @($n8n, 'unpublish:workflow', "--id=$($workflows[$Workflow].Id)") }
    }
} finally {
    if ($positioned) { Pop-Location }
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
}
