[CmdletBinding()]
param(
    [string]$Root = 'C:\ProgramData\EdSys\QuietStartup',
    [ValidateSet('Install', 'Restore')][string]$Action = 'Install',
    [string]$BackupDirectory
)
$ErrorActionPreference = 'Stop'
$taskNames = @(
    'Ask Foothills Intake I Reconnect',
    'Basecamp Gmail Files B Reconnect',
    'Basecamp Shares Reconnect',
    'EdSys Share Q Reconnect',
    'Foothills Project R Reconnect',
    'TTC Native Excel Runner',
    'EdSys-Codex-Desktop-Control',
    'EdSys Syncthing'
)
$scheduler = New-Object -ComObject Schedule.Service
$scheduler.Connect()
$folder = $scheduler.GetFolder('\')
$launcher = Join-Path $Root 'QuietTask.exe'

function Get-OutsideActions([string]$Xml) {
    $doc = [xml]$Xml
    $ns = New-Object Xml.XmlNamespaceManager($doc.NameTable)
    $ns.AddNamespace('t', $doc.DocumentElement.NamespaceURI)
    $actions = $doc.SelectSingleNode('/t:Task/t:Actions', $ns)
    [void]$actions.ParentNode.RemoveChild($actions)
    return $doc.OuterXml
}

if ($Action -eq 'Restore') {
    if (-not $BackupDirectory -or -not (Test-Path -LiteralPath $BackupDirectory -PathType Container)) { throw 'Provide the exact protected backup directory.' }
    $entries = @(Import-Clixml -LiteralPath (Join-Path $BackupDirectory 'manifest.clixml'))
    if ($entries.Count -ne $taskNames.Count) { throw 'Incomplete recovery manifest.' }
    if ((@($entries.Name | Sort-Object) -join '|') -cne (@($taskNames | Sort-Object) -join '|')) { throw 'Recovery manifest does not contain the exact task set.' }
    $restoreRows = @()
    foreach ($entry in $entries) {
        if ($entry.Name -notin $taskNames) { throw 'Unexpected recovery task.' }
        $xml = [IO.File]::ReadAllText((Join-Path $BackupDirectory $entry.BackupFile))
        if ((Get-FileHash -LiteralPath (Join-Path $BackupDirectory $entry.BackupFile) -Algorithm SHA256).Hash -ne $entry.BackupHash) { throw 'Recovery XML hash mismatch.' }
        $restoreRows += [pscustomobject]@{ Name = $entry.Name; Xml = $xml }
    }
    foreach ($entry in $restoreRows) {
        $definition = $scheduler.NewTask(0)
        $definition.XmlText = $entry.Xml
        [void]$folder.RegisterTaskDefinition($entry.Name, $definition, 4, $definition.Principal.UserId, $null, 3, $null)
    }
    [pscustomobject]@{ Restored = $entries.Count; BackupDirectory = $BackupDirectory; RestartRequired = $true }
    return
}

# Validate every existing task before writing any definitions.
$entries = @(foreach ($name in $taskNames) {
    $task = $folder.GetTask($name)
    $definition = $task.Definition
    if ($definition.Actions.Count -ne 1 -or $definition.Actions.Item(1).Type -ne 0) { throw "Expected one executable action: $name" }
    if ($definition.Principal.LogonType -ne 3 -or $definition.Principal.RunLevel -ne 0) { throw "Expected the existing limited interactive principal: $name" }
    $exec = $definition.Actions.Item(1)
    if ($exec.Path -ieq $launcher) { throw "Task is already wrapped; retain its existing recovery set: $name" }
    if ([IO.Path]::GetFileName($exec.Path) -notin @('powershell.exe', 'syncthing.exe')) { throw "Unexpected executable: $name" }
    if (-not (Test-Path -LiteralPath $exec.Path -PathType Leaf)) { throw "Missing executable: $name" }
    $slug = $name.ToLowerInvariant() -replace '[^a-z0-9]+', '-'
    [pscustomobject]@{ Name = $name; Slug = $slug; OriginalXml = $task.Xml; UserId = $definition.Principal.UserId; Executable = $exec.Path; Arguments = $exec.Arguments; WorkingDirectory = $exec.WorkingDirectory; BackupFile = "$slug.xml" }
})
if (@($entries.UserId | Select-Object -Unique).Count -ne 1) { throw 'The jobs must retain one existing user identity.' }
if (Test-Path -LiteralPath $launcher) { throw 'An installed launcher already exists; review before replacing it.' }

[void](New-Item -ItemType Directory -Path $Root -Force)
$sid = if ($entries[0].UserId -like 'S-1-*') {
    New-Object Security.Principal.SecurityIdentifier($entries[0].UserId)
} else {
    (New-Object Security.Principal.NTAccount($entries[0].UserId)).Translate([Security.Principal.SecurityIdentifier])
}
$acl = New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
foreach ($identity in @($sid, (New-Object Security.Principal.SecurityIdentifier('S-1-5-18')), (New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))) {
    $rule = New-Object Security.AccessControl.FileSystemAccessRule($identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $Root -AclObject $acl
$BackupDirectory = Join-Path $Root ('backups\' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
[void](New-Item -ItemType Directory -Path $BackupDirectory -Force)
[void](New-Item -ItemType Directory -Path (Join-Path $Root 'jobs') -Force)
foreach ($entry in $entries) {
    $path = Join-Path $BackupDirectory $entry.BackupFile
    [IO.File]::WriteAllText($path, $entry.OriginalXml, [Text.Encoding]::Unicode)
    $entry | Add-Member BackupHash (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}
$entries | Export-Clixml -LiteralPath (Join-Path $BackupDirectory 'manifest.clixml') -Depth 4
Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $Root 'Install-QuietStartup.ps1')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'QuietTask.cs') -Destination (Join-Path $Root 'QuietTask.cs')
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /optimize+ /warnaserror+ "/out:$launcher" (Join-Path $Root 'QuietTask.cs')
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $launcher)) { throw 'Windowless launcher compilation failed; task definitions are untouched.' }

foreach ($entry in $entries) {
    $config = New-Object Xml.XmlDocument
    $job = $config.CreateElement('QuietTask')
    [void]$config.AppendChild($job)
    foreach ($field in @('Executable', 'Arguments', 'WorkingDirectory')) {
        $node = $config.CreateElement($field)
        $node.InnerText = [string]$entry.$field
        [void]$job.AppendChild($node)
    }
    $config.Save((Join-Path $Root "jobs\$($entry.Slug).xml"))
}

$changed = @()
try {
    foreach ($entry in $entries) {
        $definition = $scheduler.NewTask(0)
        $definition.XmlText = $entry.OriginalXml
        $exec = $definition.Actions.Item(1)
        $exec.Path = $launcher
        $exec.Arguments = '"' + (Join-Path $Root "jobs\$($entry.Slug).xml") + '"'
        $exec.WorkingDirectory = $Root
        [void]$folder.RegisterTaskDefinition($entry.Name, $definition, 4, $definition.Principal.UserId, $null, 3, $null)
        $changed += $entry
        $installed = $folder.GetTask($entry.Name)
        if ((Get-OutsideActions $installed.Xml) -cne (Get-OutsideActions $entry.OriginalXml)) { throw "A setting outside the launch action changed: $($entry.Name)" }
        if ($installed.Definition.Actions.Item(1).Path -cne $launcher) { throw "Launch action readback failed: $($entry.Name)" }
    }
}
catch {
    foreach ($entry in $changed) {
        $definition = $scheduler.NewTask(0)
        $definition.XmlText = $entry.OriginalXml
        [void]$folder.RegisterTaskDefinition($entry.Name, $definition, 4, $definition.Principal.UserId, $null, 3, $null)
    }
    throw
}
[pscustomobject]@{ Updated = $changed.Count; BackupDirectory = $BackupDirectory; Launcher = $launcher; LauncherSHA256 = (Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash; RestartRequired = @('EdSys-Codex-Desktop-Control', 'EdSys Syncthing') }
