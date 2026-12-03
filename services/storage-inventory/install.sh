#!/bin/bash
set -euo pipefail
repo_service=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
test "$(hostname -s)" = 9950x
test "$(id -u)" = 0
install -d -m 0755 /opt/edsys-storage-inventory /etc/edsys-storage-inventory
install -d -o jeremy -g jeremy -m 0755 /var/lib/edsys-storage-inventory/public
install -m 0644 "$repo_service"/{collect.py,probe_linux.py,probe_windows.ps1} /opt/edsys-storage-inventory/
if [[ ! -e /etc/edsys-storage-inventory/hosts.json ]]; then
  install -m 0644 "$repo_service/hosts.example.json" /etc/edsys-storage-inventory/hosts.json
fi
install -m 0644 "$repo_service"/systemd/edsys-storage-inventory.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl start edsys-storage-inventory.service
systemctl enable --now edsys-storage-inventory.timer
