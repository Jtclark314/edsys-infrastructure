# EdSys Fleet Autopilot v2

Fleet Autopilot is the durable operations control plane behind the Workhorse
AI Portal. It inventories every Codex host, detects approved-release drift,
executes explicit component transactions, proves rollback, runs capability
benchmarks, and preserves observable evidence without reducing Codex authority.

Codex remains configured for `danger-full-access`, network access, login
shells, remote control, approval Never, and `gpt-5.6-sol`. Interactive base
configurations do not force a reasoning level or service tier; those two
choices come from the prompt-window selectors. The stable `fast_mode` feature
stays enabled only so the Fast option remains available to select. Fleet
approvals protect owner intent and recovery integrity; they are not a sandbox
or a reduced-permission profile. The scheduled weekly Ultra benchmark remains
an explicit benchmark-only override and is not an interactive default.

## Architecture

```text
Workhorse AI Portal (loopback backend behind Tailscale Serve HTTPS)
  identity, plans, approvals, SSE replay, recovery browser, benchmark UI
                              |
                              v
/data/fleet/fleet-control.sqlite (WAL, FULL sync, migrations, busy timeout)
  transactions, jobs, hash-chained events, approvals, recovery points,
  adapter qualifications, benchmarks, agent enrollment/heartbeats
                              |
                              v
9950x user services
  edsys-fleet-worker       exclusive mutation locks and phase reconciliation
  edsys-codex-portal-gateway narrow authenticated bridge to managed app-server
  edsys-fleet-collect      five-minute inventory and offline-agent cleanup
  edsys-fleet-benchmark-*  deterministic daily / real Codex Ultra weekly
  edsys-fleet-backup       encrypted backup plus isolated restore test
                              |
        +---------------------+-----------------------+
        |                     |                       |
 local / key-only SSH   signed outbound agent   official pvesh over SSH
 9950x, Nimo,           employer-policy Dell    four-node Proxmox cluster
 Basecamp, edcore-ops   (no inbound port)       and VMID 390 canary
```

The Portal container never receives SSH keys, Proxmox credentials, the Docker
socket, the managed app-server socket, or host administration mounts. It sees
only the group-protected Codex gateway runtime directory containing a
boot-scoped capability token and proxy socket. Runtime databases, candidate bundles,
signing keys, benchmark artifacts, logs, and rollback material remain private
and outside Git.

## Durable transaction contract

The state machine is:

```text
planned -> preflight -> awaiting_approval -> approved -> checkpointing
        -> applying -> restarting -> verifying -> observing -> accepted

failed -> rollback_pending -> rolling_back -> rolled_back
                                  \-> manual_intervention_required
```

Every adapter implements `discover`, `resolve_candidate`, `preflight`,
`checkpoint`, `apply`, `restart_or_reboot`, `verify`, `accept`, `rollback`, and
`cleanup`. Generic adapters accept only an approved immutable manifest with
exact argv, candidate and rollback SHA-256 identities, and all ten phases.
Executable manifests reject credential-like fields and are stored exactly;
only bounded event evidence is sanitized and truncated.

An adapter is **not qualified** merely because its implementation exists. It
must perform a real rollback, verify the prior state, reapply the candidate,
and pass final verification. Normal transactions fail closed until that
host/component qualification is recorded. A worker restart replays only
idempotent phases; an interrupted mutation becomes manual intervention rather
than an unknown retry.

Read-only work may run concurrently. Mutations hold an exclusive per-host
lock, and reboot-class work also holds one global lock. Cancellation is
immediate before mutation; after mutation it waits for a phase boundary and
uses the already approved automatic component rollback.

## Policy and adapters

`config/fleet-policy.yml` is the operator policy and
`edsys_fleet/fleet-policy.yml` is the packaged copy. Tests require them to be
byte-identical. Policy v2 declares applicable hosts, discovery/candidate
method, desired release/channel, risk class, absence semantics, reboot and
observation requirements, and all lifecycle support for:

- Fleet Portal, Linux host agent, and Windows pull agent;
- Proxmox MCP and disposable guest lifecycle;
- Linux/Windows Codex, curated plugins, and individual MCP configuration;
- atomic Node/npm, npm global tools, Playwright MCP/Test;
- Chrome, Vivaldi, Firefox, launchers, and profiles;
- Docker Engine/Desktop, NVIDIA Container Toolkit, Ollama, and qualified
  digest-pinned Compose stacks;
- Linux packages/kernels, NVIDIA drivers, Nimo Windows Update, Proxmox
  packages/kernels, and controlled host reboot;
- Dell Windows Update as inventory-only unless employer policy authorizes it.

The optimized Vivaldi GPU/WebGPU launcher is outside automatic mutation and
must remain byte-for-byte unchanged unless the owner separately approves a
launcher edit.

## Capability benchmark

The versioned contract is `edsys_fleet/capability-contract.yml`.

- **Daily deterministic:** 05:00 Eastern, no model call.
- **Weekly Ultra:** Sunday 03:00 Eastern, real `gpt-5.6-sol`, Ultra, Priority,
  live web, approval Never, and danger-full-access.

The deterministic suite proves Chrome/Playwright upload-download/WebP/WebGPU,
all required MCP paths, NVIDIA/Vulkan/NVENC and NVIDIA containers, Docker,
remote hosts, document generation/rendering, Codex authority, and Proxmox
quorum plus VMID 390 snapshot rollback/cleanup. VMID 390 `fleet-canary` is an
unprivileged, networkless, no-production-data LXC on `pve-edcore`; it is also
tagged as a benchmark canary in NetBox.

The real-model suite additionally creates a challenge-bound artifact spec.
`edsys-fleet artifact-canary` turns that model-authored spec into editable
OpenXML XLSX/PPTX evidence, independently reopens the packages, renders every
sheet/slide through an isolated headless office profile, verifies formulas,
page counts, rendered challenge text, and file hashes, and retains the bounded
raw artifacts. This benchmark-only fallback keeps weekly document coverage
deterministic when the optional Codex workspace artifact runtime is not
available to an ephemeral CLI task; it does not replace the richer interactive
artifact skills.

Raw benchmark artifacts are retained 30 days, detailed results and audit
events two years, and compact trends/transaction summaries indefinitely. The
first critical failure uses the configured private EdSys notification path.
Benchmark failure blocks component acceptance and never reduces Codex
permissions.

## Dell outbound agent

`windows/dell-agent/` builds a signed Windows agent with:

- locally generated Ed25519 identity protected by DPAPI and Windows ACLs;
- signed nonce/timestamp/body-hash requests over Tailnet HTTPS;
- one-command ordered delivery, replay rejection, and approval expiry;
- no inbound listener or dependency on corporate-laptop SSH;
- signed bundle verification and exact-argv guarded component transactions;
- offline inventory/benchmark jobs and automatic rollback for approved
  mutations;
- a highest-permitted boot/logon Scheduled Task.

The Dell remains inventory-only until its employer policy, Windows support,
local administration, and `AllowMutations` setting are explicitly accepted.

Prepare its immutable outbound-agent bundle only from clean authoritative
`main`; the builder cross-compiles the Windows executable, hashes every
payload, signs the manifest with the existing private Fleet release identity,
verifies that signature, and writes the bundle plus deterministic ZIP only to
the private AI Store:

```bash
./tools/build-dell-agent-bundle.py
```

The displayed signer hash is the out-of-band installer trust pin. The bundle
defaults to inventory-only; `AllowMutations` is enabled on the Dell only after
the employer-policy inventory is accepted.

## Install, inspect, benchmark, and recover

```bash
cd /srv/edsys/edsys-infrastructure/services/fleet-autopilot
./install.sh

edsys-fleet db-check
edsys-fleet collect
edsys-fleet show
edsys-fleet components
edsys-fleet transactions
edsys-fleet gates
edsys-fleet benchmark --suite deterministic --host 9950x --triggered-by cli
edsys-fleet db-backup-restore-test
systemctl --user status edsys-fleet-worker.service edsys-fleet-collect.timer
```

`install.sh` delegates to `tools/fleet-self-update.py`. Promotion requires a
clean authoritative `origin/main`, signs and hashes the candidate, stages an
atomic release, arms an external systemd watchdog, validates policy/database/
worker state, restores the exact prior links and units, proves that old worker,
then reapplies v2 and validates again. Its private run directory remains a
usable component recovery point; `rollback --run-dir ...` can restore it even
after acceptance.

Encrypted database backups use a private age identity, retain 35 recent
artifacts, decrypt into an isolated temporary path, run SQLite integrity/schema
checks, and only then prune detail beyond the two-year policy. The last working
recovery point is never automatically deleted.

## Proxmox MCP

The installed `edsys-proxmox-mcp` exposes:

- `proxmox_cluster_status`
- `proxmox_list_guests`
- `proxmox_guest_details`
- `proxmox_guest_action`
- `proxmox_create_snapshot`
- `proxmox_rollback_snapshot`
- `proxmox_delete_snapshot`

It validates nodes, VMIDs, guest types, actions, and snapshot names, then uses
the official `pvesh` interface over the existing key-only administrative
route. No API token is stored in the repository or Portal.

## Embedded Codex gateway and Fleet control MCP

`edsys-codex-portal-gateway.service` is a user service between the Portal and
the already managed Codex app-server. It owns the app-server initialize
handshake, accepts only a boot-scoped token over a mode-`0660` Unix socket,
bounds every frame, and never logs prompts, tokens, or raw tool payloads. The
Portal reconnects and resumes tracked tasks after either side restarts. The
browser receives only sanitized API/SSE events and never sees the token,
socket path, or host attachment path.

The installed `edsys-fleet-control-mcp` gives native Codex focused Fleet tools:

- current status, component qualification, jobs, transactions, and benchmarks;
- queueing read-only inspections and capability benchmarks;
- creating frozen upgrade or explicit recovery-point rollback plans;
- safe-boundary transaction cancellation.

It intentionally has **no approval tool**. Codex can inspect and prepare the
highest-quality plan while the verified owner identity still approves the
immutable hash in Fleet. Approval protects intent and rollback integrity; it
does not reduce Codex filesystem, network, shell, browser, MCP, GPU, Docker, or
remote-host authority.

## Validation

```bash
uv run --with pytest --with pytest-asyncio pytest -q
uv run --with pytest --with PyYAML \
  pytest -q ../../scripts/netbox/tests/test_netbox_sync.py

cd windows/dell-agent
gofmt -w main.go dpapi_windows.go
GOOS=windows GOARCH=amd64 go build .
```

Do not claim a component qualified or a Fleet score of 10/10 from source tests
alone. Qualification, benchmark, identity, observation, Dell enrollment,
fault-injection, reboot, recovery, and documentation gates require live,
observable evidence.

### Windows installer compatibility (2026-09-23)

Agent 0.2.2 writes BOM-free configuration for Go under Windows PowerShell 5.1,
initializes its DPAPI identity before task startup, and verifies signed manifest
bytes with bounded native file redirection. Invalid signatures fail closed; a
timed-out verifier and its child process are terminated. Chrome inventory reads
file metadata, and npm/Codex use their Windows command shims. Read-only health
includes disk capacity, boot time, essential service state, Syncthing presence,
and pending reboot state. Mutations remain disabled unless explicitly enabled.

Native work-laptop validation covered an accepted signed fixture, a rejected
tampered fixture, BOM-free configuration, and stable repeated public enrollment.
The Windows AMD64 binary also cross-compiles on the hub.

The agent is built as a background Windows application, hides probe consoles,
and emits the existing Fleet CPU/memory/disk/OS/uptime fields. Health JSON is
parsed before any display truncation; detailed service state remains in the
signed heartbeat record. Enrollment alone is not a healthy-runtime claim.

### Controller readiness and lifecycle (2026-09-23)

The active endpoint set is 9950x, Nimo, Basecamp, and the work laptop. EdCore Ops
(VM 321) was retired on August 29 and is retained only as a historical policy
record. Its hardware is now pve-node3. The original disposable Proxmox canary was
also retired: its benchmark is explicitly unavailable until a replacement is
commissioned; this is not a passing infrastructure qualification.

The work laptop has a separate `baseline` in the synchronized policy files.
Its Node 24 LTS baseline is 24.21.0 with bundled npm 11.19.0, verified against the
official Node release index. Codex CLI and Desktop are separate inventory entries.
Office and Bluebeam remain employer-managed; developer-only Playwright packages
are not required. Component descriptions expose host-specific candidates so a
controller upgrade plan cannot silently select an older global baseline.

Windows agent 0.3.0 includes a signed, limited-token `EdSys-Fleet-User-Readiness`
task. At logon and every five minutes it checks the eight expected drive mappings
against Explorer visibility and bounded read-only root probes, then checks the
local Syncthing API. Its private atomic report contains versions and aggregate
health only, never API keys or synchronized filenames. A ten-minute expiry,
noninteractive session, elevated token, or missing check produces unknown status.
No configured Syncthing folders means not applicable, not a synchronization pass.
The protected agent directory and existing enrollment identity are preserved.

The Windows user-readiness task uses the shared `QuietTask.cs` launcher from
`services/nimo-desktop-control/quiet-startup/`. The signed Dell bundle carries
the launcher source and `New-UserReadinessTaskAction.ps1`. The installer compiles
a Windows GUI executable in the protected Fleet agent directory. It starts one
Windows PowerShell 5.1 process without a console window and returns its exit
code to Task Scheduler. The script checks SMB roots in that one PowerShell
process with a four-second wait per root. The limited interactive account is
required to see the signed-in user's mapped drives.

The 2026-12-11 work-laptop repair changed only the existing readiness task's
launch action. The original signed bundle and exact pre-change task XML are
retained on the laptop. Restore the backed-up task XML from the protected
repair directory if the launch action needs to be rolled back. Verify task
exit status and the timestamp of the private readiness report after a run.

The signed heartbeat adds service health, Sunshine control/RTSP listener checks
on the Tailscale address, and system disk capacity. Listener checks do not verify
video resolution or end-to-end streaming. Disk warnings occur below 10% or 20 GiB
free, and critical warnings below 5% or 10 GiB. Informational version differences
remain visible but do not cause an amber host or reduce the operational score.
Real readiness failures and missing observations remain visible. No firewall
change, reboot, automatic cleanup, or employer application update is performed.

Deploy with the existing signed agent bundle and watched Fleet self-update
transaction. Retain the previous agent directory and enrollment identity, stop
only the exact managed agent process before replacing files, then verify signed
heartbeats and the limited readiness task. Rollback restores the retained agent
and stops/removes the readiness task if returning to an agent without this feature.

### MCP dependency maintenance (2026-11-03)

Fleet/Proxmox retain MCP SDK 1.29.0: SDK 2.3.0 removes the imported
`mcp.server.fastmcp.FastMCP` API and requires a separately qualified source
migration. Do not replace the SDK as a dependency-only update. The CA bundle
is explicitly pinned to `certifi==2026.10.23` in `pyproject.toml`/`uv.lock`.
A CA-only maintenance patch can retain every other installed package and the
active Fleet release: first retain hash-checked old/new certifi wheels plus
private package metadata, qualify bundle loading, verified HTTPS and fresh
read-only Fleet/Proxmox stdio, then install only the selected wheel with
`--require-hashes --no-deps`. Restore the retained old wheel for rollback;
no Fleet worker, gateway, database, shared Codex backend or guest restart is
required. Keep the private receipt with that release's recovery material.
