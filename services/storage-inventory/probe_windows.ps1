param([switch]$SaveSnapshot, [switch]$IncludeShares, [string]$OutputDirectory = (Join-Path $env:LOCALAPPDATA 'EdSys\StorageInventory'))

$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$cards = [System.Collections.Generic.List[object]]::new()
$logical = @(Get-CimInstance Win32_LogicalDisk -OperationTimeoutSec 7)
$partitions = @(Get-Partition | Where-Object { $_.DriveLetter -match '^[A-Z]$' })
$drives = @{}
foreach ($row in $logical) {
    if ($row.DeviceID -match '^[A-Z]:$') { $drives[$row.DeviceID.ToUpperInvariant()] = $row }
}

$mapping = @{}
foreach ($entry in @(Get-SmbMapping)) {
    if ($entry.LocalPath -match '^[A-Z]:$') {
        $mapping[$entry.LocalPath.ToUpperInvariant()] = @{ status = [string]$entry.Status; root = $entry.RemotePath }
    }
}
foreach ($entry in @(Get-ChildItem HKCU:\Network)) {
    if ($entry.PSChildName -notmatch '^[A-Z]$') { continue }
    $id = $entry.PSChildName.ToUpperInvariant() + ':'
    if (!$mapping.ContainsKey($id)) {
        $mapping[$id] = @{ status = 'Remembered'; root = $entry.GetValue('RemotePath') }
    }
}
foreach ($row in @(Get-PSDrive -PSProvider FileSystem)) {
    if ($row.Name -notmatch '^[A-Z]$' -or !$row.DisplayRoot) { continue }
    $id = $row.Name.ToUpperInvariant() + ':'
    if (!$mapping.ContainsKey($id)) {
        $mapping[$id] = @{ status = 'Visible'; root = [string]$row.DisplayRoot }
    }
}
foreach ($line in @(subst.exe)) {
    if ($line -match '^([A-Z]):\\: =>') {
        $id = $Matches[1].ToUpperInvariant() + ':'
        $mapping[$id] = @{ status = 'Substituted'; root = $null }
    }
}

foreach ($disk in @(Get-Disk)) {
    if ($disk.Size -le 0) { continue }
    $health = 'unknown'
    $reason = 'Windows disk health unavailable'
    switch ([string]$disk.HealthStatus) {
        'Healthy'   { $health = 'good'; $reason = 'Windows reports healthy' }
        'Warning'   { $health = 'warning'; $reason = 'Windows reports a disk warning' }
        'Unhealthy' { $health = 'critical'; $reason = 'Windows reports a disk fault' }
    }
    if ($disk.IsOffline) { $health = 'critical'; $reason = 'Windows disk is offline' }
    $linked = @($partitions | Where-Object DiskNumber -eq $disk.Number |
        ForEach-Object { $drives[[string]$_.DriveLetter + ':'] } | Where-Object { $_.Size -gt 0 })
    $used = $null
    if ($linked.Count -gt 0) {
        $used = [long](($linked | ForEach-Object { [long]$_.Size - [long]$_.FreeSpace } | Measure-Object -Sum).Sum)
        if ($used -lt 0 -or $used -gt $disk.Size) { $used = $null }
    }
    $detail = 'Disk ' + $disk.Number
    if ($disk.BusType) { $detail += ' · ' + [string]$disk.BusType }
    $cards.Add([ordered]@{
        id = 'disk:' + $disk.Number; kind = 'physical'; label = [string]$disk.FriendlyName
        detail = $detail; capacity_bytes = [long]$disk.Size; used_bytes = $used
        basis = $(if ($null -ne $used) { 'Mounted filesystem use' } else { 'Device capacity' })
        health = $health; health_text = $reason
    })
}

foreach ($letter in @((@($drives.Keys) + @($mapping.Keys)) | Sort-Object -Unique)) {
    $row = $drives[$letter]
    if ($row -and ($row.DriveType -in @(2,5)) -and !$row.Size) { continue }
    $mapped = $mapping[$letter]
    $isPeer = $mapped -and $mapped.root -like '\\*'
    $isVirtual = $mapped -or ($row -and $row.DriveType -eq 4) -or
        ($row -and !($partitions | Where-Object { ([string]$_.DriveLetter + ':') -eq $letter }))
    $kind = if ($isVirtual) { 'network' } else { 'volume' }
    $basis = if ($isVirtual) { 'Mapped or virtual drive' } else { 'Filesystem' }
    $hasSize = $row -and [long]$row.Size -gt 0 -and $null -ne $row.FreeSpace
    $reason = if ($hasSize) { 'Capacity read' } else { 'Mapping discovered; capacity unavailable' }
    $health = if ($hasSize) { 'good' } else { 'unknown' }
    $label = if ($row.VolumeName) { $letter + ' ' + [string]$row.VolumeName } else { $letter }
    if ($isPeer) {
        $parts = ([string]$mapped.root).TrimStart('\').Split('\')
        if ($parts.Count -ge 2) { $label = $letter + ' ' + $parts[1] }
    }
    $cards.Add([ordered]@{
        id = 'letter:' + $letter; kind = $kind; label = $label
        detail = $basis; basis = $basis; health = $health; health_text = $reason
        capacity_bytes = $(if ($hasSize) { [long]$row.Size } else { $null })
        used_bytes = $(if ($hasSize) { [long]$row.Size - [long]$row.FreeSpace } else { $null })
    })
}
if ($IncludeShares) {
    foreach ($share in @(Get-SmbShare | Where-Object { !$_.Special -and $_.Path -match '^[A-Z]:\\' })) {
        $letter = $share.Path.Substring(0,2).ToUpperInvariant()
        $volume = $drives[$letter]
        $measured = $volume -and [long]$volume.Size -gt 0 -and $null -ne $volume.FreeSpace
        $cards.Add([ordered]@{
            id = 'share:' + $share.Name; kind = 'network'; label = [string]$share.Name
            detail = 'Basecamp SMB export · ' + $letter; basis = 'Backing filesystem'
            health = $(if ($measured) { 'good' } else { 'unknown' })
            health_text = $(if ($measured) { 'Backing volume read' } else { 'Backing capacity unavailable' })
            capacity_bytes = $(if ($measured) { [long]$volume.Size } else { $null })
            used_bytes = $(if ($measured) { [long]$volume.Size - [long]$volume.FreeSpace } else { $null })
        })
    }
}
$payload = [ordered]@{
    observed_at = [DateTimeOffset]::UtcNow.ToString('o')
    cards = $cards.ToArray()
}
$json = $payload | ConvertTo-Json -Depth 6 -Compress
if ($SaveSnapshot) {
    $folder = $OutputDirectory
    [void][System.IO.Directory]::CreateDirectory($folder)
    $path = Join-Path $folder 'snapshot.json'
    $temp = Join-Path $folder ('snapshot.' + $PID + '.tmp')
    $backup = Join-Path $folder ('snapshot.' + $PID + '.bak')
    $ErrorActionPreference = 'Stop'
    try {
        [System.IO.File]::WriteAllText($temp, $json, [System.Text.UTF8Encoding]::new($false))
        if ([System.IO.File]::Exists($path)) {
            [System.IO.File]::Replace($temp, $path, $backup)
        } else {
            [System.IO.File]::Move($temp, $path)
        }
    } finally {
        Remove-Item -LiteralPath $temp, $backup -ErrorAction SilentlyContinue
    }
} else { $json }
