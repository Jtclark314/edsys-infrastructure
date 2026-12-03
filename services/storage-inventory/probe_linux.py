#!/usr/bin/env python3
"""Collect storage observations on an existing Linux or Proxmox host."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys


def command(*args, timeout=6):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def json_command(*args, timeout=6, default=None):
    try:
        return json.loads(command(*args, timeout=timeout))
    except ValueError:
        return default


def measure(target):
    result = command("stat", "-f", "-c", "%S %b %f", "--", target, timeout=2)
    try:
        block, total, free = map(int, result.split())
        if block > 0 and total > 0 and 0 <= free <= total:
            return {"capacity_bytes": block * total, "used_bytes": block * (total - free)}
    except ValueError:
        pass
    return {}


def smart_health(device, transport):
    if not shutil.which("smartctl"):
        return "unknown", "SMART utility unavailable", None
    if re.search(r"/(?:mmcblk|zram)", device):
        return "unknown", "No SMART interface for this device", None
    prefix = [] if os.geteuid() == 0 else ["sudo", "-n", "--"]
    options = ["-n", "standby"] if not (device.startswith("/dev/nvme") or transport == "nvme") else []
    data = json_command(*prefix, shutil.which("smartctl"), "-j", "-a", *options, device, timeout=5, default={})
    messages = " ".join(msg.get("string", "") for msg in data.get("smartctl", {}).get("messages", []))
    temperature = data.get("temperature", {}).get("current")
    nvme = data.get("nvme_smart_health_information_log", {})
    passed = data.get("smart_status", {}).get("passed")
    if passed is False or nvme.get("critical_warning", 0):
        return "critical", "SMART reports a drive fault", temperature
    if any(term in messages.lower() for term in ("standby", "sleeping")) and passed is None:
        return "unknown", "Drive is sleeping", temperature
    attributes = data.get("ata_smart_attributes", {}).get("table", [])
    surface = {"Current_Pending_Sector", "Offline_Uncorrectable", "Reallocated_Sector_Ct"}
    if nvme.get("media_errors", 0) or any(
        a.get("name") in surface and (a.get("raw", {}).get("value") or 0) > 0 for a in attributes
    ):
        return "warning", "SMART reports media or sector errors", temperature
    if (nvme.get("percentage_used") or 0) >= 90:
        return "warning", "SMART reports high SSD wear", temperature
    if passed is True:
        return "good", "SMART passed", temperature
    return "unknown", "SMART health unavailable", temperature


def flatten_blocks(devices):
    blocks, parents = {}, {}

    def walk(rows, disk=None):
        for item in rows:
            path = item.get("path")
            if not path:
                continue
            root = path if item.get("type") == "disk" else disk
            blocks[path] = item
            if root:
                parents.setdefault(path, set()).add(root)
            walk(item.get("children", []), root)

    walk(devices)
    return blocks, parents


def linux_cards(role):
    devices = json_command("lsblk", "-bJ", "-o", "NAME,PATH,SIZE,TYPE,MODEL,TRAN,ROTA,FSTYPE",
                           default={}).get("blockdevices")
    if devices is None:
        raise RuntimeError("Block device inventory unavailable")
    blocks, parents = flatten_blocks(devices)
    mounts = json_command("findmnt", "--json", "--list", "-o", "TARGET,SOURCE,FSTYPE,FSROOT",
                          default={}).get("filesystems", [])
    supported = {"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "vfat", "exfat", "ntfs", "ntfs3",
                 "nfs", "nfs4", "cifs", "smb3", "fuse.mergerfs", "fuse.rclone", "fuse.sshfs",
                 "fuseblk", "fuse.unionfs", "ceph"}
    networks = {"nfs", "nfs4", "cifs", "smb3", "fuse.rclone", "fuse.sshfs", "ceph"}
    watched_binds = {"/EdSys-Share", "/Foothills-Inbox", "/home/jeremy/projects/foothills",
                     "/home/jeremy/stacks/_snapshots", "/srv/app-foundry/workspaces", "/srv/edsys-backup"}
    volumes = [m for m in mounts if m.get("fstype") in supported and m.get("target")
               and (m.get("fsroot") in (None, "/") or m["target"] in watched_binds or m["fstype"] == "btrfs")
               and not m["target"].startswith(("/var/lib/docker/", "/run/docker/", "/run/user/", "/snap/"))
               and m.get("target") != "/home/jeremy/.codex/.tmp/bundled-marketplaces/openai-bundled"]
    disks = [b for b in blocks.values() if b.get("type") == "disk" and b.get("size")
             and not re.search(r"(?:mmcblk\d+(?:boot[01]|rpmb)|ram\d+|zram\d+)$", b["path"])]
    with ThreadPoolExecutor(max_workers=6) as executor:
        measurements = list(executor.map(lambda m: measure(m["target"]), volumes))
        health = list(executor.map(
            lambda b: smart_health(b["path"], b.get("tran")) if role != "guest"
            else ("unknown", "Physical health is reported by the hypervisor", None), disks
        ))
    cards, device_allocations = [], {}
    for mount, size in zip(volumes, measurements):
        target, fs = mount["target"], mount["fstype"]
        source = mount.get("source") or ""
        block = source.split("[", 1)[0]
        kind = ("network" if fs in networks else
                "pool" if fs in {"fuse.mergerfs", "fuse.unionfs"} else
                "mount" if target in watched_binds else "volume")
        if kind == "volume" and size and block in parents:
            for drive in parents[block]:
                if len(parents[block]) == 1 and fs not in {"btrfs", "zfs"}:
                    device_allocations.setdefault(drive, {})[block] = size["used_bytes"]
        labels = {
            "/": "Root filesystem", "/boot/efi": "EFI system volume", "/mnt/media": "Media pool",
            "/mnt/ai-store": "AI Store", "/mnt/immich-library": "Immich library",
            "/mnt/data-500g": "500 GB data storage", "/srv/edsys-backup": "EdSys backup storage",
            "/EdSys-Share": "EdSys Share", "/Foothills-Inbox": "Foothills Inbox",
            "/home/jeremy/projects/foothills": "Foothills project files",
            "/srv/app-foundry/workspaces": "App Foundry workspaces",
            "/home/jeremy/stacks/_snapshots": "Stack snapshots",
        }
        cards.append({
            "id": f"mount:{target}", "label": labels.get(target, target.rsplit("/", 1)[-1] or target),
            "kind": kind, "detail": target, "health": "good" if size else "unknown",
            "health_text": "Capacity read" if size else "Capacity unavailable",
            "basis": "Shared filesystem" if kind in {"network", "mount"} else "Filesystem",
            **size,
        })
    disk_kind = "virtual" if role == "guest" else "physical"
    for disk, (status, reason, temperature) in zip(disks, health):
        path = disk["path"]
        used = device_allocations.get(path)
        data = {
            "id": f"disk:{path}", "kind": disk_kind, "label": (disk.get("model") or "").strip() or Path(path).name,
            "detail": path + (" · " + disk["tran"].upper() if disk.get("tran") else ""),
            "capacity_bytes": disk["size"], "basis": "Device capacity",
            "health": status, "health_text": reason, "temperature_c": temperature,
        }
        if used and sum(used.values()) <= disk["size"]:
            data.update(used_bytes=sum(used.values()), basis="Mounted filesystem use")
        cards.append(data)
    return cards


def proxmox_cards():
    node = socket.gethostname().split(".")[0]
    rows = json_command("pvesh", "get", f"/nodes/{node}/storage", "--output-format", "json", timeout=12)
    if rows is None:
        return [], "Proxmox storage pools unavailable"
    cards = []
    for row in rows:
        name = row["storage"]
        active = bool(row.get("active"))
        disabled = not bool(row.get("enabled", 1))
        item = {
            "id": f"storage:{name}", "label": name, "kind": "pool", "detail": row.get("type") or "Proxmox storage",
            "health": "unknown" if disabled else "good" if active else "critical",
            "health_text": "Disabled" if disabled else "Storage active" if active else "Storage inactive",
            "basis": "Storage pool",
        }
        if active and row.get("total"):
            item.update(capacity_bytes=row["total"], used_bytes=row.get("used"))
        cards.append(item)
    return cards, None


def guest_filesystems(vmid):
    node = socket.gethostname().split(".")[0]
    data = json_command("pvesh", "get", f"/nodes/{node}/qemu/{vmid}/agent/get-fsinfo",
                        "--output-format", "json", timeout=15, default={})
    cards = []
    for row in data.get("result", []):
        target, filesystem = row.get("mountpoint"), row.get("type")
        if not target or not row.get("disk") or filesystem in {"erofs", "squashfs", "iso9660", "udf"}:
            continue
        capacity, used = row.get("total-bytes"), row.get("used-bytes")
        if type(capacity) is not int or type(used) is not int or capacity <= 0 or not 0 <= used <= capacity:
            continue
        cards.append({
            "id": f"mount:{target}", "label": target, "kind": "volume",
            "detail": filesystem or "Filesystem", "basis": "Proxmox guest agent",
            "capacity_bytes": capacity, "used_bytes": used,
            "health": "good", "health_text": "Capacity read",
        })
    return cards


def parse_size(text):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGTPE]?)", text, flags=re.I)
    if not match:
        return None
    return round(float(match[1]) * 1024 ** (" KMGTPE".index(match[2].upper() or " ")))


def guest_disks():
    guests = json_command("pvesh", "get", "/cluster/resources", "--type", "vm", "--output-format", "json",
                          timeout=10)
    if guests is None:
        raise RuntimeError("Proxmox guest inventory unavailable")

    def load(guest):
        node, guest_type, vmid = guest["node"], guest["type"], guest["vmid"]
        config = json_command("pvesh", "get", f"/nodes/{node}/{guest_type}/{vmid}/config",
                              "--output-format", "json", timeout=8)
        entries = []
        for slot, raw in (config or {}).items():
            if not re.fullmatch(r"(?:(?:scsi|sata|virtio|ide|unused|mp)\d+|rootfs)", slot):
                continue
            if not isinstance(raw, str) or "media=cdrom" in raw or "cloudinit" in raw or raw == "none":
                continue
            size = next((parse_size(s[5:]) for s in raw.split(",") if s.startswith("size=")), None)
            label = f'{guest.get("name") or vmid} · {slot}'
            entries.append({
                "id": f"guest:{vmid}:{slot}", "kind": "virtual", "label": label,
                "detail": f'{node} · {guest_type.upper()} {vmid}', "capacity_bytes": size,
                "basis": "Provisioned virtual disk",
                "health": "unknown", "health_text": "Detached allocation" if slot.startswith("unused") else
                    "Usage is measured separately inside the guest",
            })
        if not entries and guest.get("maxdisk"):
            entries.append({
                "id": f"guest:{vmid}:primary", "kind": "virtual", "label": guest.get("name") or str(vmid),
                "detail": f'{node} · {guest_type.upper()} {vmid}', "capacity_bytes": guest["maxdisk"],
                "basis": "Guest disk limit", "health": "unknown", "health_text": "Per-disk configuration unavailable",
            })
        return entries

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [card for batch in pool.map(load, guests) for card in batch]


if __name__ == "__main__":
    role = sys.argv[1] if len(sys.argv) > 1 else "bare"
    if role == "guests":
        print(json.dumps({"cards": guest_disks()}))
    elif role == "guest-agent":
        print(json.dumps({"cards": guest_filesystems(int(sys.argv[2]))}))
    else:
        inventory = linux_cards(role)
        notice = None
        if role == "proxmox":
            pools, notice = proxmox_cards()
            inventory.extend(pools)
        print(json.dumps({"cards": inventory, "notice": notice}))
