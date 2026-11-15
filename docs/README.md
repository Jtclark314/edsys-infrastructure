# EdSys Infrastructure Docs

Status: starting baseline.

This folder documents deployment standards for EdSys infrastructure. It should stay implementation-focused and should point high-level source-of-truth notes back to `EdSys-Master`.

## Index

- `DEPLOYMENT_MODEL.md`
- `SERVICE_DEFINITION_STANDARD.md`
- `DOCKER_COMPOSE_STANDARD.md`
- `CONFIG_TEMPLATE_STANDARD.md`
- `../docker/9950x-workhorse/README.md` - LAN/Tailnet-scoped 9950x workhorse stack for EdSys + AI services, observability, backup UI, notifications, and dependency-update templates.
- `../docker/9950x-ai/README.md` - shared Ollama, Qdrant, Infinity, and Wyoming AI/voice foundations with explicit host bindings.
- `../docker/anythingllm/README.md` - AnythingLLM deployment with private runtime env references and explicit host bindings.
- `../docker/edsys-glasses-gateway/README.md` - tracked host-binding wrapper for the private glasses-gateway source and runtime state.
- `../docker/homepage-workhorse/README.md` - second Homepage instance for the Workhorse/AI/Programming/Codex dashboard.
- `../docker/homepage-master/README.md` - private combined EdSys/Foothills Master Dashboard with generated navigation and the existing host-network deployment pattern.
- `../docker/edsys-ai-portal/README.md` - private LiteLLM-backed EdSys operator UI.
- `../docker/edsys-control-api/README.md` - read-only API and dashboard over the EdSys-Master source-of-truth YAML.
- `../docker/edsys-code-intelligence/README.md` - hardened, loopback-only committed-code search, CPU reranking, local review MCP, and guarded index timers for Codex.
- `../docker/ask-foothills/README.md` - planned read-only Ask Foothills service on 9950x; production activation remains authorization-gated.
- `../scripts/backup/README.md` - Google Drive offsite backup tooling using `9950x`, `restic`, and `rclone`.
- `../scripts/security/README.md` - fail-closed 9950x SSH source/interface guard and capability-preserving forwarding policy.
- `../scripts/network/README.md` - FreeBind systemd socket proxy for exact-address Tailnet AI access without Docker boot dependency on `tailscale0`.
- `../scripts/deploy/README.md` - deployment preparation helpers.
- `../scripts/ops/README.md` - operations/report helpers.
- `../services/kali-lab/README.md` - current pve-node3 isolated Kali and
  Metasploitable lab deployment, containment, verification, and recovery source.
- `../scripts/sdr/README.md` - historical retired EdCore SDR receiver source.
- `CONTAINER_RECOVERY.md` - ordered 9950x Docker recovery architecture and operations.
- `REBOOT_ACCEPTANCE.md` - one-shot full-host reboot recovery and acceptance gate.
- `EDCORE_CONTROL_PLANE.md` - current 9950x-to-pve-node3 Proxmox, HAOS, and isolated-lab control plane.
- `PROXMOX_FAMILY_SERVICES.md` - VM202's qualified 5 GiB allocation on node2, preserved virtual board, recovery evidence and snapshot-retention exception.
- `HOME_ASSISTANT_CONTROL.md` - Phil's existing privileged HA API route, bounded reads, explicit actions, disposable-helper verification, privacy and rollback.
- `HOME_ASSISTANT_DASHBOARDS.md` - accepted native dashboard design, UI/data verification boundaries, private checkpoints, and narrow rollback.
- `../services/home-assistant-master-bedroom/README.md` - dedicated native bedroom
  command dashboard, existing LG/Pi/Plex/voice controls, all HA lights/switches,
  create-only deployment and guarded dashboard-only recovery.
- `../services/home-assistant-family-hub/README.md` - local Family calendar,
  responsive Family Hub and explicitly selected AnyList lists; pinned connector,
  native authenticated cards, test boundaries and scoped recovery.
- `../services/home-assistant-household-health/README.md` - administrative
  read-only repair, availability, battery, backup and update reports.
- `../services/home-assistant-hacs/README.md` - qualified Spook, Auto-Entities
  and Calendar Card Pro versions, upstream artifact pins and recovery boundaries.
- `../services/home-assistant-google-maps/README.md` - isolated primary Google Map, saved Hybrid default, original native fallback, restricted key, $5 alerts and quota limits; primary/fallback browser-verified.
- `ARR_TRANSFER_ARBITER.md` - current concurrent SABnzbd/qBittorrent operation and retained, disabled mutual-exclusion controller.
- `NETDATA_COMPUTE.md` - authoritative nine-node Netdata Parent/Child deployment and recovery procedure.
- `../docker/netbox/README.md` - production NetBox platform, access, backup, restore, and upgrade boundary.
- `../scripts/netbox/README.md` - plan-gated discovery, reconciliation, validation, and sanitized export.
- `../services/fleet-autopilot/README.md` - cross-host inventory/drift collector, guarded Portal action worker, and private Proxmox stdio MCP.
- `../services/music-assistant/README.md` - read-only NFS source that lets the
  official HAOS Music Assistant app index the `9950x` music tree independently
  of Plex.
- `../services/wyze-bridge-idisposable/README.md` - digest-pinned Back Patio
  native-2K bridge with a fail-closed macvlan ingress guard and loopback-only
  Frigate/management ports.
- `../services/frigate-branding/README.md` - selected custom browser icon,
  startup persistence, asset verification and upstream-icon rollback.

- `../services/3d-printing/README.md` - 9950x mount-guarded portable CAD/modeling/slicer stack, isolated dependency locks, offline qualification and selective rollback.
- `../services/local-coder/README.md` - pinned CPU-only Qwen3.6 coding agent,
  OpenCode, isolated browser profile and separate desktop tools.

- `../services/visio-desktop/README.md` - official pinned Visio Desktop MCP
  evaluation on Nimo, native Codex handoff, source models and recovery boundaries.

- `../services/homeowner-companion/README.md` - independent non-AI homeowner
  app user service, exact LAN bind and private Tailscale HTTPS route.

- `../services/home-assistant-voice/README.md` - shared native-priority
  conversational voice, OpenAI chat/web search and bounded read-only EdSys
  knowledge; private native credentials, candidate acceptance and recovery.

## Rule

Use this repo for deployable definitions and repeatable commands. Do not store runtime data or secrets here.

- `../services/work-laptop-control/README.md` - signed Windows UI Automation,
  interactive desktop worker, and hub MCP/CLI over existing SSH.
- `../services/codex-operations/README.md` - bounded read-only HA history/state,
  Frigate/Plex metadata, Ollama inventory and local managed RAG retrieval MCP.
- `../services/media-cleanup/README.md` - dedicated Codex skill, CLI and stdio
  tools for checked movie/whole-series removal, managed exclusions and physical-space verification.
- `../services/foothills-tools/README.md` - existing Procore browser adapter and
  production Observation Tracker read-only stdio over trusted Basecamp SSH.
- `../services/huggingface-hub/README.md` - current official public Hub MCP
  discovery with an explicit read-tool allowlist.

- `../services/home-assistant-lg-remote/README.md` - native Master Bedroom LG
  keypad and Nimo focused keyboard window; bounded targets and narrow recovery.
- `../services/pi5-bedroom-display/README.md` - native Kodi/PM4K and butler
  presentation pilot; native media/manual cards and bounded Nimo animation metadata.
- `../services/home-assistant-pi-plex/README.md` - native Pi Plex dashboard,
  HA-only authenticated Kodi connection and narrow recovery.

- `../services/home-assistant-esphome/README.md` - official HA Device Builder,
  authenticated ingress, native device onboarding, Nimo USB flow and backup limits.
- `../services/esphome-workbench/README.md` - isolated pinned 9950x ESPHome,
  Device Builder, esptool and PlatformIO tools; no automatic device operations.

- `../services/home-assistant-weather/README.md` - pinned station observations,
  independent NWS forecast/alerts, NOAA radar, source freshness and narrow recovery.

- `../services/sketchup-mcp/README.md` - pinned Nimo SketchUp bridge, SSH stdio
  connection to 9950x Codex, native acceptance and narrow recovery.
