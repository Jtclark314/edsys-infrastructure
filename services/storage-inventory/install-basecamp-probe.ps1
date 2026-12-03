# Run with the existing Basecamp administration channel. The fixed task
# runs only in the existing signed-in desktop user's limited context.
$ErrorActionPreference = 'Stop'
if ($env:COMPUTERNAME -ne 'BASECAMP') { throw 'Wrong deployment target' }
$account = (Get-CimInstance Win32_ComputerSystem).UserName
if (!$account -or $account -notlike "$env:COMPUTERNAME\*") { throw 'A local Basecamp desktop session is required' }
$directory = Join-Path $env:ProgramData 'EdSys\StorageInventory'
$telemetry = Join-Path $directory 'telemetry'
$program = Join-Path $directory 'probe_windows.ps1'
$launcher = Join-Path $directory 'run-storage-probe.vbs'
$taskName = 'EdSys Storage Inventory'
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Actions.Arguments -notmatch [regex]::Escape($launcher)) {
    throw 'An unrelated task already has this name'
}
[void][System.IO.Directory]::CreateDirectory($directory)
[void][System.IO.Directory]::CreateDirectory($telemetry)
$sid = [System.Security.Principal.NTAccount]::new($account).Translate([System.Security.Principal.SecurityIdentifier]).Value
$readGrant = '*' + $sid + ':(OI)(CI)(RX)'
$dataGrant = '*' + $sid + ':(OI)(CI)(M)'
$admins = '*S-1-5-32-544:(OI)(CI)(F)'
$system = '*S-1-5-18:(OI)(CI)(F)'
& icacls.exe $directory /inheritance:r /grant:r $admins $system $readGrant | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not limit collector folder access' }
& icacls.exe $telemetry /inheritance:r /grant:r $admins $system $dataGrant | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not limit telemetry folder access' }
$source = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()))
[void][scriptblock]::Create($source)
[System.IO.File]::WriteAllText($program, $source, [System.Text.UTF8Encoding]::new($true))
$powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$command = '"' + $powerShell + '" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' + $program + '" -SaveSnapshot -OutputDirectory "' + $telemetry + '"'
$vbs = 'Set s = CreateObject("WScript.Shell")' + [Environment]::NewLine +
       'WScript.Quit s.Run("' + $command.Replace('"','""') + '", 0, True)'
[System.IO.File]::WriteAllText($launcher, $vbs, [System.Text.Encoding]::ASCII)
$action = New-ScheduledTaskAction -Execute (Join-Path $env:SystemRoot 'System32\wscript.exe') -Argument ('//B //NoLogo "' + $launcher + '"')
$principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
$periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 3)
$logon = New-ScheduledTaskTrigger -AtLogOn -User $account
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 60) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($periodic,$logon) -Principal $principal -Settings $settings -Description 'Refresh local disk and mapped-drive capacity metadata for the private EdSys Storage dashboard.' -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
[pscustomobject]@{Installed=$true;UserContext='Interactive, limited';Scope='Storage metadata'} | ConvertTo-Json -Compress
