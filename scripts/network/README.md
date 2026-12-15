# 9950x private Tailscale access

For Home Assistant, Paperless, Music Assistant, Overseerr and Grafana, see
[Private web apps](private-apps/README.md) for the fixed LAN destinations,
Tailscale HTTPS ports, systemd service, verification and rollback.

## Spending Dashboard

Metabase still listens at `http://192.168.50.50:3011/`. Tailscale Serve
provides `https://9950x.taile832fe.ts.net:3011/` through a root-only Unix
socket. The socket starts a dedicated systemd proxy on demand. It forwards
only to the existing Metabase listener. The existing login applies to both
addresses. The spending capture API, database, volumes and backups are unchanged.
The proxy has no persistent data. Keep its two unit files for recovery.

From this directory, verify the LAN health check and confirm the Serve port
is free or already assigned to this socket. On 9950x, install with

```bash
curl -fsS http://192.168.50.50:3011/api/health
tailscale serve status
sudo systemd-analyze verify systemd/spending-dashboard-origin.{socket,service}
sudo install -m 0644 systemd/spending-dashboard-origin.{socket,service} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now spending-dashboard-origin.socket
sudo tailscale serve --bg --https=3011 unix:/run/spending-dashboard-origin/http.sock
curl -fsS https://9950x.taile832fe.ts.net:3011/api/health
tailscale funnel status
```

Verify the Metabase sign-in form and an unauthenticated HTTP 401 from
`/api/dashboard` on both networks. Check both Launch Center and Master from
a second device. The Unix socket stays enabled while the idle proxy exits.
To roll back only this path, run `sudo tailscale serve --https=3011 off`
and `sudo systemctl disable --now spending-dashboard-origin.socket`.
Stop `spending-dashboard-origin.service` if still active. Leave the LAN
container, saved data and other Serve ports intact.

Left Field on 3187 has its own user service and Unix socket. Its recovery
steps live in `/home/jeremy/projects/workbench/left-field/README.md`.

## AI Tailnet socket proxy

The remote-capable AI services on `9950x` publish their Docker ports directly
only on loopback and `192.168.50.50`. Eight systemd socket instances expose the
same ports on the exact Tailnet address `100.87.137.47` and forward each
connection to its LAN-bound peer:

| TCP | Service |
| ---: | --- |
| 3002 | AnythingLLM |
| 6333 | Qdrant HTTP |
| 7997 | Infinity embeddings |
| 8015 | EdSys Glasses Gateway |
| 8020 | EdSys AI Gateway |
| 8099 | EdSys Control API |
| 11434 | Ollama |

`FreeBind=yes` lets the socket layer bind the exact Tailnet address before
`tailscale0` exists during boot. Docker therefore never depends on that dynamic
interface and cannot fail its `unless-stopped` recovery merely because
Tailscale is late or unavailable. A socket accepts traffic only on the exact
Tailnet IP; there is no wildcard listener. If the LAN-bound container is down,
the proxy cannot reach its target and fails closed without exposing another
interface.

The template is not an unrestricted forwarding primitive. A root-owned marker
must exist for the instance port, and the installer creates markers only for
the seven reviewed ports. Open WebUI `3000` is cold-stopped with its prior
proxy marker/socket disabled during observation. Piper `10200`, Whisper `10300`, and OpenWakeWord
`10400` remain Docker-published only on loopback and LAN and never receive
Tailnet proxy instances.

## Controlled deployment

Validate and install the units without starting listeners:

```bash
sudo scripts/network/install-9950x-ai-tailnet-proxy.sh --install-only
```

Then remove the direct `100.87.137.47` publication from each tracked Compose
service and recreate one service at a time with its already-approved image or
local build. Do not run a broad pull or rebuild. After the Docker listener for
each reviewed service is loopback/LAN-only, enable all proxies:

```bash
sudo scripts/network/install-9950x-ai-tailnet-proxy.sh --enable
sudo /usr/local/sbin/edsys-ai-tailnet-proxy-check
```

The checker requires exactly three host listeners for each remote-capable
port--loopback, LAN, and the systemd-owned Tailnet socket--and exactly two for
each voice port--loopback and LAN. It also proves that every socket is enabled,
active, configured with `FreeBind=yes`, and can reach its LAN target.

## Boot and client acceptance

After a full host reboot, run the checker before declaring boot recovery
accepted. Also verify local dependencies and service-specific health, then test
the Tailnet URLs from Nimo and Basecamp. A voice-port probe from a Tailnet-only
client must still fail. `systemctl status
edsys-ai-tailnet-proxy@3002.socket` is the model for inspecting one instance.

## Rollback

Every installer run writes root-private prior files and unit state under
`/var/backups/edsys-ai-tailnet-proxy/<UTC timestamp>/`. To remove the proxy
layer without deleting application data:

```bash
for port in 3002 6333 7997 8015 8020 8099 11434; do
  sudo systemctl disable --now "edsys-ai-tailnet-proxy@${port}.socket"
done
```

Restore prior unit files only from the intended private rollback directory,
run `systemctl daemon-reload`, and restore direct Tailnet Compose publications
only if the Tailnet address is already present and the cold-boot dependency is
explicitly accepted. Never delete Docker volumes or application state as part
of this network rollback.
