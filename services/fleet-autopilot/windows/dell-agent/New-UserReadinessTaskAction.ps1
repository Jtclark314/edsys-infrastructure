[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$LaunchRoot,
    [Parameter(Mandatory)][string]$ObserverPath
)

$ErrorActionPreference = 'Stop'
$observer = (Get-Item -LiteralPath $ObserverPath).FullName
$source = Join-Path $PSScriptRoot 'QuietTask.cs'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$directory = New-Item -ItemType Directory -Path $LaunchRoot
$launcher = Join-Path $directory.FullName 'QuietTask.exe'
$output = & $compiler /nologo /target:winexe /optimize+ /warnaserror+ "/out:$launcher" $source
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    throw "Windowless readiness launcher failed to compile. $output"
}

$job = [xml]'<QuietTask><Executable /><Arguments /><WorkingDirectory /></QuietTask>'
$job.DocumentElement.SelectSingleNode('Executable').InnerText = $powershell
$job.DocumentElement.SelectSingleNode('Arguments').InnerText = (
    '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' + $observer + '"'
)
$job.DocumentElement.SelectSingleNode('WorkingDirectory').InnerText = Split-Path -Parent $observer
$jobPath = Join-Path $directory.FullName 'readiness.xml'
$job.Save($jobPath)

New-ScheduledTaskAction -Execute $launcher -Argument ('"' + $jobPath + '"') -WorkingDirectory $directory.FullName
