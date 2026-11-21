# Run in an Administrator PowerShell window with the camera connected directly.
$ErrorActionPreference = 'Stop'
$adapter = 'Ethernet'
$ranges = @('192.168.1', '192.168.2', '192.168.10', '192.168.100')
$results = @()
$changed = $false
$currentAddress = $null

try {
    $iface = Get-NetIPInterface -InterfaceAlias $adapter -AddressFamily IPv4
    if ($iface.Dhcp -ne 'Enabled') {
        throw 'Ethernet is not using DHCP. No settings were changed.'
    }
    foreach ($range in $ranges) {
        Write-Host "Testing $range.0/24 on Ethernet..."
        New-NetIPAddress -InterfaceAlias $adapter -IPAddress "$range.254" -PrefixLength 24 -ErrorAction Stop | Out-Null
        $changed = $true
        $currentAddress = "$range.254"
        Start-Sleep -Seconds 3
        $pending = 1..253 | ForEach-Object {
            $ping = [System.Net.NetworkInformation.Ping]::new()
            [pscustomobject]@{ Address = "$range.$_"; Client = $ping; Task = $ping.SendPingAsync("$range.$_", 1000) }
        }
        foreach ($entry in $pending) {
            try {
                if ($entry.Task.GetAwaiter().GetResult().Status -eq 'Success') {
                    $results += $entry.Address
                }
            } finally { $entry.Client.Dispose() }
        }
        $neighbors = Get-NetNeighbor -InterfaceAlias $adapter -AddressFamily IPv4 | Where-Object {
            $_.IPAddress -like "$range.*" -and $_.LinkLayerAddress -notin @('00-00-00-00-00-00', 'FF-FF-FF-FF-FF-FF') -and $_.State -in @('Reachable','Stale','Delay','Probe')
        }
        foreach ($neighbor in $neighbors) { $results += $neighbor.IPAddress }
        Get-NetIPAddress -InterfaceAlias $adapter -IPAddress "$range.254" -ErrorAction Stop | Remove-NetIPAddress -Confirm:$false -ErrorAction Stop
        $currentAddress = $null
    }
    if ($results.Count) { Write-Host "Possible camera addresses: $(($results | Sort-Object -Unique) -join ', ')" }
    else { Write-Host 'No camera address found in the tested ranges.' }
} catch {
    Write-Host "Test stopped: $($_.Exception.Message)"
} finally {
    if ($changed) {
        if ($currentAddress) {
            Get-NetIPAddress -InterfaceAlias $adapter -IPAddress $currentAddress -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction Continue
        }
        try {
            Set-NetIPInterface -InterfaceAlias $adapter -AddressFamily IPv4 -Dhcp Enabled -ErrorAction Stop
            Write-Host 'Ethernet restored to automatic IPv4 (DHCP).'
        } catch { Write-Host "Could not restore DHCP automatically: $($_.Exception.Message)" }
    }
}
Write-Host 'Press Enter to close.'
Read-Host | Out-Null
