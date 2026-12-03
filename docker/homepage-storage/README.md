# Homepage Storage

Private Homepage instance for EdSys drive capacity, health, and connectivity.
Its dedicated listener uses TCP 3023 on 9950x's loopback, LAN and Tailnet
addresses. The image matches the existing Homepage deployment. The instance
joins the existing Homepage bridge and has no Docker socket or host-drive
access.

- Live configuration: `/srv/homepage-storage/config`, installed from the
  `storage/config/` directory in the Homepage configuration repository.
- Inventory data: `/var/lib/edsys-storage-inventory/public`, mounted read-only.
- Configuration for the collector: `/etc/edsys-storage-inventory/hosts.json`.

Install the scoped UI and compose files under `/srv/homepage-storage`. Copy
`.env.example` to the restricted live `.env` with the verified private
addresses. After the collector has populated the inventory, validate the
compose file and enable `edsys-homepage-storage.service`. It retries startup
after the host network is usable. Use the normal Homepage deployment workflow
to maintain the Launch Center and Master links.

Back up only the configuration and any custom host roster. To restore, put
these files back, run the collector, then start the Homepage service. Check
`http://127.0.0.1:3023/inventory/storage.json`, desktop and mobile rendering,
the LAN/Tailnet routes, and the two launcher cards.
