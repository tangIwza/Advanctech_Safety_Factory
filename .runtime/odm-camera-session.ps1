param([switch]$ResolveOnly)
$ErrorActionPreference='Stop'
$odmDir='C:\Program Files (x86)\Synesis\ODM'
function Stop-Lookup([int]$code, [string]$reason) {
    if ($code -in 20,21,22) {
        $adapter = Get-NetAdapter -Name 'Ethernet' -ErrorAction SilentlyContinue
        if ($adapter.Status -eq 'Disconnected') {
            [Console]::Error.WriteLine('Windows reports that the Ethernet cable is disconnected.')
            exit 23
        }
    }
    [Console]::Error.WriteLine($reason)
    exit $code
}
try {
    [Reflection.Assembly]::LoadFrom((Join-Path $odmDir 'onvif.session.dll')) | Out-Null
    [Reflection.Assembly]::LoadFrom((Join-Path $odmDir 'FSharp.Core.dll')) | Out-Null
} catch { Stop-Lookup 10 'Unable to load ONVIF Device Manager libraries.' }
function Run-Operation($operation) {
    $runner = [Microsoft.FSharp.Control.FSharpAsync].GetMethods() | Where-Object Name -eq 'RunSynchronously'
    $method=$runner.MakeGenericMethod($operation.GetType().GetGenericArguments())
    $timeout=[Microsoft.FSharp.Core.FSharpOption[int]]::Some(16000)
    $method.Invoke($null,@($operation,$timeout,$null))
}
try {
    $factory=[odm.core.NvtSessionFactory]::new($null)
    $session=$factory.CreateSession([uri]'http://192.168.1.234:16161/onvif/device_service')
    $media=[odm.onvif.IMediaAsync]
    $profiles=@(Run-Operation ($media.GetMethod('GetProfiles').Invoke($session,@())))
} catch { Stop-Lookup 20 'ONVIF profile lookup failed.' }
if (-not $profiles) { Stop-Lookup 21 'ONVIF returned no media profiles.' }
$foundStream=$false
foreach ($profile in $profiles) {
    $setup=[onvif.services.StreamSetup]::new()
    $setup.transport=[onvif.services.Transport]::new()
    $setup.transport.protocol=[onvif.services.TransportProtocol]::RTSP
    try {
        $result=Run-Operation ($media.GetMethod('GetStreamUri').Invoke($session,@($setup,$profile.token)))
    } catch { continue }
    $uri=$null
    if (-not [uri]::TryCreate([string]$result.uri, [UriKind]::Absolute, [ref]$uri)) { continue }
    if ($uri.Scheme -ne 'rtsp' -or $uri.Host -ne '192.168.1.234') { continue }
    $foundStream=$true
    if ($ResolveOnly) {
        Write-Output $uri.AbsoluteUri
        continue
    }
    $payload=@{kind='camera';address=$uri.AbsoluteUri} | ConvertTo-Json -Compress
    try {
        $headers=@{}
        if ($env:PPE_API_TOKEN) { $headers.Authorization='Bearer ' + $env:PPE_API_TOKEN }
        $start=Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/stream/start' -Headers $headers -ContentType 'application/json' -Body $payload -TimeoutSec 35
        Write-Output 'AiCS accepted the stream'
        return
    } catch { Write-Output "AiCS could not open the profile: $($_.Exception.Message)" }
}
if (-not $foundStream) { Stop-Lookup 22 'The media profiles did not provide a usable local RTSP URL.' }
if (-not $ResolveOnly) { throw 'Unable to start an NWP camera profile in AiCS.' }
