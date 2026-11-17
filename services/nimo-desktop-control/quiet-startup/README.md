# Quiet Nimo startup

Purpose: preserve the eight existing independent user startup jobs while
preventing their PowerShell/Syncthing consoles from appearing. This repairs
launch behavior for existing services; it adds no permanent task, web interface,
network listener, dependency installation, or replacement job script.

## Design

`QuietTask.cs` compiles with Nimo's existing .NET Framework compiler as a Windows
GUI application. Each existing Scheduled Task points to that launcher and its
own protected XML configuration, which retains the original executable,
arguments, and working directory. The child starts with `UseShellExecute=false`
and `CreateNoWindow=true`; it receives closed standard input and redirected
output/error. The launcher waits for the child and returns its exact exit code,
so running state, failure detection, task time limits and restart policy remain
useful. A Windows job object kills the child process tree if the launcher stops.

Each job has its own output log, with one previous log retained after rotation
at approximately 2 MiB. Runtime configuration, logs, hashes, task XML and recovery
material stay on Nimo outside Git, Obsidian and RAG. The installed root admits
only the existing task user, SYSTEM and Administrators. No credential is added
to any launch argument or repository.

Affected tasks:

- Ask Foothills Intake I Reconnect
- Basecamp Gmail Files B Reconnect
- Basecamp Shares Reconnect
- EdSys Share Q Reconnect
- Foothills Project R Reconnect
- TTC Native Excel Runner
- EdSys-Codex-Desktop-Control
- EdSys Syncthing

The SYSTEM network-route tasks, disabled watchdog, unrelated startup apps, and
all underlying job scripts remain independent and unchanged.

## Installation and recovery

Copy these source files together to a protected local Nimo staging directory.
Run the installer through elevated SSH, independent of the interactive worker:

```powershell
.\Install-QuietStartup.ps1
```

The installer validates all eight limited interactive tasks, saves exact original
XML with a hash-checked manifest, compiles the launcher, and changes only their
execution actions. It compares the complete XML outside `Actions` after every
update and restores changed definitions on an installation failure. It refuses
to wrap an already wrapped task or overwrite an existing launcher.

Default deployment: `C:\ProgramData\EdSys\QuietStartup`. Retain the exact
`BackupDirectory` returned by installation. Restart the existing Syncthing task
after graceful shutdown through its local API, and restart the desktop-control
task through independent SSH. Reconnect jobs may be tested one at a time; do
not run the Excel task as an idle probe if real jobs are queued.

To restore the pre-change launch definitions:

```powershell
& 'C:\ProgramData\EdSys\QuietStartup\Install-QuietStartup.ps1' `
  -Action Restore -BackupDirectory '<exact protected backup directory>'
```

Restore verifies the complete recovery set before writing. Then stop/restart
only the two long-running tasks through independent SSH. Retain the runtime root
until no task or process references it. A future reinstall of an individual
service may replace its task action; review that action and its recovery set
before reapplying quiet startup.

## Acceptance

Verify the GUI PE subsystem, script parse/compilation, captured stdout/stderr,
nonzero exit propagation, and whole-tree task stop before touching live tasks.
Then verify:

- All eight definitions differ from their backups only inside `Actions`.
- Six startup-only tasks finish with fresh success results.
- All nine mapped drive roots remain accessible in the interactive user session.
- Syncthing responds locally, retains its configuration, reconnects to its peer,
  and returns to idle with no needed files/bytes or folder errors.
- Desktop status, interactive PowerShell and UI window enumeration work after
  worker restart; no existing user document needs to be edited for this check.
- A visible-console monitor sees no console windows during live task starts.
- An owner-approved reboot repeats these checks after actual logon; temporary
  boot-observation tasks are removed afterward.

Natural boot results belong in the dated EdSys-Master operating record. Do not
infer a quiet reboot from task definitions or successful manual starts alone.
