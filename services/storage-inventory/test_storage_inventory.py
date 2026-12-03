import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import collect
import probe_linux


def config():
    return dict(interval_seconds=180, capacity_warning_percent=80, capacity_critical_percent=92,
                hosts=[dict(id="test", label="Test host", group="Test", adapter="local")])


def card(used=40):
    return dict(id="disk:test", kind="physical", label="Test drive", capacity_bytes=100,
                used_bytes=used, health="good", health_text="SMART passed")


class StorageTests(unittest.TestCase):
    def test_capacity_and_hardware_statuses_are_independent(self):
        good = collect.card_view(card(), config())
        full = collect.card_view(card(96), config())
        self.assertEqual((good["space"], full["space"], full["health"]), ("good", "critical", "good"))

    def test_unknown_usage_is_not_zero(self):
        view = collect.card_view(card(None), config())
        self.assertIsNone(view["used_bytes"])
        self.assertEqual(view["space"], "unknown")

    def test_invalid_usage_is_unknown(self):
        view = collect.card_view(card(110), config())
        self.assertIsNone(view["used_bytes"])

    def test_offline_host_keeps_its_last_reading(self):
        previous = {"hosts": [{"id": "test", "last_success_at": "2026-01-01T17:00:00+00:00",
                               "cards": [collect.card_view(card(), config())]}]}
        with patch.object(collect, "collect_host", side_effect=collect.Unavailable("Source timed out")):
            result = collect.snapshot(config(), previous)["hosts"][0]
        self.assertEqual(result["status"], "offline")
        self.assertEqual(result["last_success_at"], previous["hosts"][0]["last_success_at"])
        self.assertEqual(result["cards"], previous["hosts"][0]["cards"])

    def test_atomic_snapshot_uses_the_supplied_schema(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "storage.json"
            collect.write_snapshot(output, {"schema": 1, "hosts": []})
            self.assertEqual(json.loads(output.read_text()), {"schema": 1, "hosts": []})

    def test_guest_agent_includes_only_measured_disk_filesystems(self):
        readings = {"result": [
            {"mountpoint": "/mnt/data", "type": "ext4", "disk": [{}],
             "total-bytes": 100, "used-bytes": 12},
            {"mountpoint": "/tmp", "type": "ext4", "disk": [],
             "total-bytes": 50, "used-bytes": 10},
            {"mountpoint": "/", "type": "erofs", "disk": [{}],
             "total-bytes": 25, "used-bytes": 25},
            {"mountpoint": "/bad", "type": "ext4", "disk": [{}],
             "total-bytes": 50, "used-bytes": 70},
        ]}
        with patch.object(probe_linux, "json_command", return_value=readings):
            cards = probe_linux.guest_filesystems(300)
        self.assertEqual([(c["id"], c["used_bytes"], c["basis"]) for c in cards],
                         [("mount:/mnt/data", 12, "Proxmox guest agent")])

    def test_virtual_disk_sizes_use_proxmox_binary_units(self):
        self.assertEqual(probe_linux.parse_size("32G"), 32 * 1024 ** 3)
        self.assertEqual(probe_linux.parse_size("512M"), 512 * 1024 ** 2)
        self.assertIsNone(probe_linux.parse_size("unknown"))

    def test_block_aliases_with_multiple_parents_are_recorded_once(self):
        disks = [{"path": "/dev/a", "type": "disk", "children": [{"path": "/dev/md0", "type": "raid1"}]},
                 {"path": "/dev/b", "type": "disk", "children": [{"path": "/dev/md0", "type": "raid1"}]}]
        blocks, parents = probe_linux.flatten_blocks(disks)
        self.assertEqual(len(blocks), 3)
        self.assertEqual(parents["/dev/md0"], {"/dev/a", "/dev/b"})

    def test_non_utf8_host_noise_does_not_abort_collection(self):
        result = collect.observations([
            collect.sys.executable, "-c",
            'import sys; sys.stdout.buffer.write(bytes([250]) + b"\\n{\\"cards\\": []}\\n")'
        ])
        self.assertEqual(result, {"cards": []})


if __name__ == "__main__":
    unittest.main()
