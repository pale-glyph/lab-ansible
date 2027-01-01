import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from jinja2 import Template


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "backups"
        self.root.mkdir()
        self.server = base / "server"
        self.server.mkdir()
        for name in ("db", "cred", "tls"):
            (self.server / name).mkdir()
        with sqlite3.connect(self.server / "db/state.db") as db:
            db.execute("CREATE TABLE example (value TEXT)")
            db.execute("INSERT INTO example VALUES ('fixture')")
        for name in ("token", "cred/key", "tls/cert"):
            (self.server / name).write_text("fixture")
        (self.server / "token").chmod(0o600)
        self.paths = [base / name for name in ("config", "unit", "binary")]
        for path in self.paths:
            path.write_text("fixture")

        template = Path(__file__).resolve().parents[1] / "roles/k3s_backup/templates/k3s-backup.py.j2"
        stat = {"checksum": "0" * 64}
        results = [{"stat": stat}, {"stat": stat}, {}, {}, {"stat": stat}]
        code = Template(template.read_text()).render(k3s_paths={"results": results})
        self.program = {"__name__": "backup_test"}
        exec(compile(code, str(template), "exec"), self.program)
        self.program.update(
            ROOT=self.root, SERVER=self.server,
            CONFIG=self.paths[0], UNIT=self.paths[1], BINARY=self.paths[2],
            REQUIRED_OWNER=os.geteuid(),
            EXPECTED={path: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.paths},
            systemctl=self.systemctl,
        )
        # Resolve absolute profile probes inside the fixture, including broken links.
        def fixture_path(value):
            path = Path(value)
            if path.is_absolute() and not path.is_relative_to(base):
                return base / path.relative_to("/")
            return path

        self.program["Path"] = fixture_path
        self.calls = []

    def test_override_blocks_backup_before_stop(self):
        override = self.tmp.name + "/etc/systemd/system/k3s.service.d"
        Path(override).mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, "unsupported profile"):
            self.program["main"]()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.snapshots(), [])

    def systemctl(self, *args):
        self.calls.append(args)
        if "--property=FragmentPath" in args:
            return str(self.paths[1])
        if "--property=NeedDaemonReload" in args:
            return "no"
        if "--property=LoadState" in args:
            return "not-found"
        return ""

    def snapshots(self):
        return sorted(path for path in self.root.iterdir() if path.is_dir())

    def test_backup_permissions_and_retention(self):
        for _ in range(9):
            self.program["main"]()
        snapshots = self.snapshots()
        self.assertEqual(len(snapshots), 7)
        self.assertEqual(sum(call[0] == "stop" for call in self.calls), 9)
        self.assertEqual(sum(call[0] == "start" for call in self.calls), 9)
        self.assertTrue((snapshots[-1] / "SHA256SUMS").is_file())
        self.assertTrue(all(path.stat().st_mode & 0o077 == 0 for path in snapshots[-1].rglob("*")))

    def test_corrupt_database_restarts_without_publishing(self):
        (self.server / "db/state.db").write_bytes(b"corrupt")
        with self.assertRaises(sqlite3.DatabaseError):
            self.program["main"]()
        self.assertEqual(self.calls[-1], ("start", "k3s.service"))
        self.assertEqual(self.snapshots(), [])

    def test_changed_profile_is_refused_before_stopping(self):
        self.paths[0].write_text("changed")
        with self.assertRaises(RuntimeError):
            self.program["main"]()
        self.assertEqual(self.calls, [])

    def test_symlinked_source_is_refused_and_service_restarted(self):
        (self.server / "cred/key").unlink()
        (self.server / "cred/key").symlink_to(self.paths[0])
        with self.assertRaises(RuntimeError):
            self.program["main"]()
        self.assertEqual(self.calls[-1], ("start", "k3s.service"))
        self.assertEqual(self.snapshots(), [])

    def test_restart_failure_keeps_only_an_unpublished_staging_set(self):
        original = self.program["systemctl"]

        def fail_start(*args):
            if args[0] == "start":
                raise RuntimeError("start failed")
            return original(*args)

        self.program["systemctl"] = fail_start
        with self.assertRaises(RuntimeError):
            self.program["main"]()
        self.assertEqual(len(self.snapshots()), 1)
        self.assertTrue(self.snapshots()[0].name.startswith(".pending-"))

    def test_symlinked_token_is_refused(self):
        (self.server / "token").unlink()
        (self.server / "token").symlink_to(self.paths[0])
        with self.assertRaises(RuntimeError):
            self.program["main"]()
        self.assertEqual(self.calls[-1], ("start", "k3s.service"))
        self.assertEqual(self.snapshots(), [])


if __name__ == "__main__":
    unittest.main()
