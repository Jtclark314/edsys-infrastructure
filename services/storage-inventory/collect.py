#!/usr/bin/env python3
"""Publish the most recent storage observations as one atomic, read-only snapshot."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import argparse
import asyncio
import base64
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parent
BRIDGES = {
    "nimo": (".local/bin/edsys-nimo-mcp", "nimo_powershell"),
    "work_laptop": (".local/bin/edsys-work-laptop-mcp", "work_laptop_powershell"),
}
KINDS = {"physical", "volume", "mount", "pool", "network", "virtual"}
HEALTH = {"good", "warning", "critical", "unknown"}
SSH = ["ssh", "-T", "-a", "-x", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2"]


class Unavailable(RuntimeError):
    """A source did not return a usable observation."""


def time_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def observations(argv, *, stdin=None, timeout=35):
    try:
        p = subprocess.run(argv, input=stdin, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise Unavailable("Source timed out") from exc
    except OSError as exc:
        raise Unavailable("Collector unavailable") from exc
    if p.returncode:
        raise Unavailable("Source did not respond successfully")
    for line in reversed(p.stdout.splitlines()):
        try:
            result = json.loads(line)
        except ValueError:
            continue
        if isinstance(result, dict) and isinstance(result.get("cards"), list):
            return result
    raise Unavailable("No inventory response from source")


def powershell(host, script, arguments=""):
    wrapped = "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); & {\n" + script + "\n}" + arguments
    encoded = base64.b64encode(wrapped.encode("utf-16le")).decode()
    return observations([*SSH, host, "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand " + encoded])


async def interactive_bridge(name, script):
    path, tool = BRIDGES[name]
    process = await asyncio.create_subprocess_exec(
        str(Path.home() / path), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=1024 * 1024,
    )

    async def send(message):
        process.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
        await process.stdin.drain()

    async def response(identifier):
        while line := await process.stdout.readline():
            message = json.loads(line)
            if message.get("id") == identifier:
                if "result" not in message:
                    raise Unavailable("Interactive desktop returned an error")
                return message["result"]
        raise Unavailable("Interactive desktop is unavailable")

    try:
        await send({"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "edsys-storage-inventory", "version": "1"},
        }})
        await asyncio.wait_for(response(1), 6)
        await send({"method": "notifications/initialized"})
        await send({"id": 2, "method": "tools/call", "params": {
            "name": tool, "arguments": {"script": "& {\n" + script + "\n}"},
        }})
        result = await asyncio.wait_for(response(2), 28)
        if result.get("isError"):
            raise Unavailable("Interactive desktop is unavailable")
        for block in result.get("content", []):
            if block.get("type") != "text":
                continue
            payload = json.loads(block["text"])
            if payload.get("exit_code") == 0:
                return json.loads(payload["stdout"])
        raise Unavailable("Interactive drive data unavailable")
    finally:
        if process.returncode is None:
            process.terminate()
            await process.wait()


def read_bridge(name, script):
    try:
        result = asyncio.run(interactive_bridge(name, script))
        if not isinstance(result.get("cards"), list):
            raise Unavailable("Interactive drive data unavailable")
        return result
    except (OSError, asyncio.TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise Unavailable("Interactive drive data unavailable") from exc


def snapshot_is_current(payload, interval):
    try:
        observed = datetime.fromisoformat(payload["observed_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - observed).total_seconds()
        return -120 <= age <= interval * 3
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def windows(config, interval):
    script = (SOURCE / "probe_windows.ps1").read_text()
    ssh = config.get("ssh")
    bridge = config.get("bridge")
    interactive = None
    with ThreadPoolExecutor(max_workers=2) as pool:
        base_job = pool.submit(powershell, ssh, script, " -IncludeShares" if config.get("export_shares") else "") if ssh else None
        session_job = None
        if bridge:
            session_job = pool.submit(read_bridge, bridge, script)
        elif config.get("session_snapshot"):
            command = r'''$p=Join-Path $env:ProgramData 'EdSys\StorageInventory\telemetry\snapshot.json'
if ((Test-Path -LiteralPath $p) -and (Get-Item -LiteralPath $p).Length -lt 1000000) {
  Get-Content -LiteralPath $p -Raw
}'''
            session_job = pool.submit(powershell, ssh, command)
        try:
            base = base_job.result() if base_job else None
        except Unavailable:
            base = None
        try:
            interactive = session_job.result() if session_job else None
        except Unavailable:
            pass
    if interactive and not snapshot_is_current(interactive, interval):
        interactive = None
    if not base and not interactive:
        raise Unavailable("Windows host could not be queried")
    cards = {card["id"]: card for card in (base or {}).get("cards", [])}
    if interactive:
        for card in interactive["cards"]:
            old = cards.get(card["id"], {})
            if card["kind"] == "physical" and old.get("health") and card.get("health") == "unknown":
                continue
            cards[card["id"]] = card
    return {"cards": list(cards.values()), "notice": (
        "Interactive mapped-drive readings unavailable" if session_job and not interactive else None
    )}


def collect_host(host, config):
    adapter = host["adapter"]
    role = host.get("role", "bare")
    script = SOURCE / "probe_linux.py"
    if adapter == "pending":
        raise Unavailable(host.get("note", "No enrolled telemetry source"))
    if adapter == "local":
        return observations([sys.executable, str(script), role])
    if adapter == "linux":
        arguments = [role]
        if role == "guest-agent":
            arguments.append(str(host["vmid"]))
        return observations([*SSH, host["ssh"], "python3", "-", *arguments], stdin=script.read_text(),
                            timeout=65 if role == "guests" else 38)
    return windows(host, config["interval_seconds"])


def card_view(card, config):
    if not isinstance(card, dict):
        return None
    row = {k: str(card[k])[:180] for k in ("id", "label", "kind", "detail", "basis", "health", "health_text")
           if isinstance(card.get(k), str)}
    if row.get("kind") not in KINDS or not row.get("id") or row.get("health") not in HEALTH:
        return None
    row["label"] = row.get("label") or row["id"]
    cap, used = card.get("capacity_bytes"), card.get("used_bytes")
    row["capacity_bytes"] = cap if type(cap) is int and cap > 0 else None
    row["used_bytes"] = used if type(used) is int and row["capacity_bytes"] and 0 <= used <= cap else None
    temp = card.get("temperature_c")
    if type(temp) in (int, float) and -30 <= temp <= 150:
        row["temperature_c"] = temp
    row["space"] = "unknown"
    if row["used_bytes"] is not None:
        pct = row["used_bytes"] * 100 / cap
        row["space"] = ("critical" if pct >= config["capacity_critical_percent"] else
                        "warning" if pct >= config["capacity_warning_percent"] else "good")
    return row


def read_config(path):
    tree = json.loads(path.read_text())
    interval = tree["interval_seconds"]
    warn, critical = tree["capacity_warning_percent"], tree["capacity_critical_percent"]
    if type(interval) is not int or not 60 <= interval <= 3600 or not 0 < warn < critical <= 100:
        raise ValueError("Invalid collection interval or capacity thresholds")
    keys = set()
    for host in tree["hosts"]:
        host_id = host["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", host_id) or host_id in keys:
            raise ValueError(f"Invalid or duplicate host id: {host_id}")
        keys.add(host_id)
        if host["adapter"] not in {"local", "linux", "windows", "pending"}:
            raise ValueError(f"Invalid host adapter: {host_id}")
        role = host.get("role", "bare")
        if role not in {"bare", "guest", "guests", "guest-agent", "proxmox"}:
            raise ValueError(f"Invalid Linux host role: {host_id}")
        if role == "guest-agent":
            vmid = host.get("vmid")
            if host["adapter"] != "linux" or type(vmid) is not int or not 100 <= vmid <= 999999999:
                raise ValueError(f"Invalid Proxmox guest agent source: {host_id}")
        if (host["adapter"] in {"linux", "windows"} and
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]*", host.get("ssh", ""))):
            raise ValueError(f"Invalid SSH alias: {host_id}")
        if host.get("bridge") not in {*BRIDGES, None}:
            raise ValueError(f"Invalid Windows bridge: {host_id}")
    return tree


def use_backing_capacity(hosts, config):
    sources = {host["id"]: host for host in hosts}
    for rule in config.get("capacity_fallbacks", []):
        host, backing = (sources.get(rule[key]) for key in ("host", "backing_host"))
        if not host or not backing or host["status"] not in {"online", "partial"} or backing["status"] != "online":
            continue
        target = next((card for card in host["cards"] if card["id"] == rule["card"]
                       and card["label"] == rule["expected_label"]), None)
        reference = next((card for card in backing["cards"] if card["id"] == rule["backing_card"]), None)
        if target and reference and target["used_bytes"] is None and reference["used_bytes"] is not None:
            for key in ("capacity_bytes", "used_bytes", "space"):
                target[key] = reference[key]
            target["basis"] = "Backing shared filesystem"
            target["health_text"] = "Mapping capacity unavailable in this session"


def snapshot(config, previous):
    old = {h["id"]: h for h in previous.get("hosts", [])}

    def scan(host):
        row = {key: host[key] for key in ("id", "label", "group")}
        last = old.get(host["id"], {})
        try:
            data = collect_host(host, config)
            cards = [view for card in data["cards"] if (view := card_view(card, config)) is not None]
            if not cards:
                raise Unavailable("Source returned no storage observations")
            row.update(status="partial" if data.get("notice") else "online",
                       last_success_at=time_now(), cards=cards)
            if data.get("notice"):
                row["notice"] = data["notice"][:180]
        except Unavailable as exc:
            row.update(status="pending" if host["adapter"] == "pending" else "offline",
                       notice=str(exc), last_success_at=last.get("last_success_at"),
                       cards=last.get("cards", []))
        return row

    with ThreadPoolExecutor(max_workers=8) as executor:
        hosts = list(executor.map(scan, config["hosts"]))
    use_backing_capacity(hosts, config)
    return {"schema": 1, "generated_at": time_now(), "interval_seconds": config["interval_seconds"], "hosts": hosts}


def write_snapshot(output, result):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=output.parent, prefix=".storage-", delete=False) as out:
        path = Path(out.name)
        try:
            json.dump(result, out, ensure_ascii=False, separators=(",", ":"))
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
            os.chmod(path, 0o644)
            os.replace(path, output)
        finally:
            path.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config = read_config(args.config)
        previous = {}
        if args.output.is_file():
            previous = json.loads(args.output.read_text())
        result = snapshot(config, previous)
        write_snapshot(args.output, result)
        print(f'{len(result["hosts"])} hosts surveyed, '
              f'{sum(len(h["cards"]) for h in result["hosts"])} storage cards')


if __name__ == "__main__":
    main()
