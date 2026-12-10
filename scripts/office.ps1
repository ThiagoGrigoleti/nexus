param([ValidateSet('Start','Status','Stop','CopyOperatorToken')] [string]$Action = 'Status')
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dataDir = Join-Path $project 'data\office'
$python = Join-Path $project '.venv\Scripts\python.exe'
$stateFile = Join-Path $dataDir 'office-processes.json'
$keyDir = Join-Path $env:LOCALAPPDATA 'NexusOffice'
$keyFile = Join-Path $keyDir 'operator.dpapi'
$endpoint = 'http://127.0.0.1:8765/api/health'
function Read-OperatorToken {
    if (!(Test-Path -LiteralPath $keyFile)) {
        [void][IO.Directory]::CreateDirectory($keyDir)
        $bytes = New-Object byte[] 32
        $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
        $secret = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
        ConvertFrom-SecureString $secret | Set-Content -LiteralPath $keyFile
    }
    $secure = Get-Content -LiteralPath $keyFile | ConvertTo-SecureString
    return [System.Net.NetworkCredential]::new('', $secure).Password
}
if ($Action -eq 'CopyOperatorToken') {
    Set-Clipboard -Value (Read-OperatorToken)
    Write-Output 'Token local copiado para colar no painel Escritório.'
    return
}
function Owned-Process($entry) {
    $p = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
    if ($p -and $p.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.started -and $p.Path -eq $python) { return $p }
}
$lock = [Threading.Mutex]::new($false, 'Local\NexusOfficeServiceControl')
if (!$lock.WaitOne(5000)) { throw 'Outra operação de serviço em andamento' }
try {
    [void][IO.Directory]::CreateDirectory($dataDir)
    $entries = @(if (Test-Path -LiteralPath $stateFile) { Get-Content -Raw -LiteralPath $stateFile | ConvertFrom-Json })
    if ($Action -eq 'Status') {
        foreach ($entry in $entries) {
            [pscustomobject]@{service=$entry.service; pid=$entry.pid; running=[bool](Owned-Process $entry)}
        }
        try { Invoke-RestMethod $endpoint -TimeoutSec 3 } catch { Write-Output 'API indisponível' }
        return
    }
    if ($Action -eq 'Stop') {
        foreach ($entry in $entries) {
            $p = Owned-Process $entry
            if ($p) {
                Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" |
                    Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match ('-m nexus ' + $entry.service + '\b') } |
                    ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
                if (!$p.HasExited) { $p.Kill() }
                $p.WaitForExit(5000) | Out-Null
            }
        }
        '[]' | Set-Content -LiteralPath $stateFile
        return
    }
    $env:NEXUS_DATA = $dataDir
    $env:NEXUS_MONTHLY_USD = '0'
    $env:NEXUS_AV_MONTHLY_USD = '0'
    $env:NEXUS_AV_VIDEO_USD = '0'
    $env:NEXUS_REMOTE_MODELS = '0'
    $env:NEXUS_ENABLE_PAID_VIDEO = '0'
    $env:NEXUS_PUBLISH_MODE = 'dry_run'
    $env:NEXUS_YOUTUBE_ENABLED = '0'
    $env:NEXUS_TRUSTED_HOSTS = '127.0.0.1,localhost'
    $env:NEXUS_FEDERATION_OPERATOR_TOKEN = Read-OperatorToken
    Push-Location $project
    try { & $python -m nexus init } finally { Pop-Location }
    if ($LASTEXITCODE) { throw 'Falha ao confirmar SQLite local' }
    foreach ($service in 'api','worker') {
        $existing = $entries | Where-Object { $_.service -eq $service }
        if ($existing -and (Owned-Process $existing)) { continue }
        if ($service -eq 'api' -and (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue)) {
            throw 'Porta 8765 ocupada por uma instância não gerenciada'
        }
        $p = Start-Process -FilePath $python -ArgumentList '-m','nexus',$service -WorkingDirectory $project -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $dataDir "$service.out") -RedirectStandardError (Join-Path $dataDir "$service.err")
        $entries = @($entries | Where-Object { $_.service -ne $service }) + @([pscustomobject]@{
            pid=$p.Id; started=$p.StartTime.ToUniversalTime().Ticks.ToString(); service=$service })
        ConvertTo-Json -InputObject $entries | Set-Content -LiteralPath $stateFile
    }
    for ($i = 0; $i -lt 15; $i++) {
        try { $health = Invoke-RestMethod $endpoint -TimeoutSec 2; break } catch { Start-Sleep -Milliseconds 500 }
    }
    if (!$health -or ($entries | Where-Object { !(Owned-Process $_) })) { throw 'Verifique os logs em data/office.' }
    $health
} finally {
    $lock.ReleaseMutex()
    $lock.Dispose()
}
