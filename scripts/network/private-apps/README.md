# Private web apps on the 9950x

These five Tailscale Serve endpoints use separate Unix sockets in a private
systemd runtime directory. The relay opens no TCP port. Each socket has one
allowed HTTPS authority and one fixed LAN application. Application sign-in
still applies. No Funnel, public DNS route, public listener or forwarding
change is required.

| Application | Private HTTPS port | Socket name | Existing LAN origin |
|---|---|---|---|
| Home Assistant | 8459 | home-assistant | http://192.168.50.75 |
| Paperless | 8460 | paperless | http://192.168.50.78:8010 |
| Music Assistant | 8461 | music-assistant | http://192.168.50.75:8095 |
| Overseerr | 8462 | overseerr | http://192.168.50.201:5055 |
| Grafana | 8463 | grafana | http://192.168.50.76:3000 |

The HTTPS hostname is `9950x.taile832fe.ts.net`. Serve terminates TLS on
the hub. The original private LAN hops use HTTP. The relay preserves paths,
queries, uploads and WebSocket upgrades. It checks browser origins before
translating them for the LAN server, strips network identity headers and
filters cookies for each destination. Browser cookies share a host across
ports. Review cookie names and login behavior when upgrading these apps.
The relay stores no app data, login details or request logs.

## Recovery

Use the existing Go toolchain from this directory. Check Serve first. Each
port must be unused or assigned to the matching socket. Preserve other
routes. Back up any installed unit and binary privately before replacement.

```bash
set -e
export PATH=/usr/local/go/bin:$PATH
go test ./...
go vet ./...
build_dir=$(mktemp -d)
CGO_ENABLED=0 go build -trimpath -buildvcs=false -o "$build_dir/bridge" .
sudo install -D -m 0755 "$build_dir/bridge" /usr/local/libexec/edsys-private-apps
sudo install -m 0644 edsys-private-apps.service /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/edsys-private-apps.service
sudo systemctl daemon-reload
sudo systemctl enable edsys-private-apps.service
sudo systemctl restart edsys-private-apps.service
tailscale serve status
```

Restore only missing endpoints after inspecting the output.

```bash
sudo tailscale serve --bg --https=8459 unix:/run/edsys-private-apps/home-assistant.sock
sudo tailscale serve --bg --https=8460 unix:/run/edsys-private-apps/paperless.sock
sudo tailscale serve --bg --https=8461 unix:/run/edsys-private-apps/music-assistant.sock
sudo tailscale serve --bg --https=8462 unix:/run/edsys-private-apps/overseerr.sock
sudo tailscale serve --bg --https=8463 unix:/run/edsys-private-apps/grafana.sock
tailscale serve status
tailscale funnel status
```

Check every entry page and its sign-in destination in a browser over both
networks. Verify the Home Assistant WebSocket reports the authentication
challenge, Music Assistant exchanges messages over WSS, and no remote link
falls back to LAN. Use a second Tailscale device. Dashboard deployment and
the Plex hostname helper are documented in `homepage-config/master/README.md`.
NetBox and Plex use separate existing services and have no relay endpoints.

## Rollback

First restore the previous dashboard routing and check the LAN destinations.
For each affected port in the table, verify ownership and run
`sudo tailscale serve --https=PORT off` with its actual number. Never use
a global Serve reset. If all five are retired, stop and disable only
`edsys-private-apps.service`. Leave the original applications and their
storage, NetBox, Plex and every unrelated Serve route in place.
