import base64
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "roles" / "preflight" / "tasks"
EXPECTED = "0123456789abcdef0123456789abcdef"
OTHER = "abcdef0123456789abcdef0123456789"


class PreflightTest(unittest.TestCase):
    def run_preflight(
        self, uid=0, expected=EXPECTED, observed=EXPECTED, execution_connection="local"
    ):
        play = [{
            "hosts": "localhost",
            "gather_facts": False,
            "tasks": [
                {"ansible.builtin.set_fact": {
                    "ansible_facts": {"effective_user_id": uid},
                    "ansible_connection": execution_connection,
                    "preflight_expected_machine_id": expected,
                    "preflight_machine_id_file": {
                        "content": base64.b64encode(observed.encode()).decode()
                    },
                }, "no_log": True},
                {"ansible.builtin.include_tasks": str(TASKS / "validate_execution.yml")},
                {"ansible.builtin.include_tasks": str(TASKS / "validate_host.yml")},
                {"ansible.builtin.include_tasks": str(TASKS / "validate_identity.yml")},
            ],
        }]
        return self.run_play(play)

    def run_play(self, play):
        with tempfile.TemporaryDirectory() as directory:
            playbook = Path(directory) / "preflight.yml"
            playbook.write_text(yaml.safe_dump(play))
            result = subprocess.run(
                ["ansible-playbook", "-i", "localhost,", "-c", "local", str(playbook)],
                cwd=ROOT,
                env={**os.environ, "ANSIBLE_NOCOLOR": "1"},
                text=True,
                capture_output=True,
                check=False,
            )
        output = result.stdout + result.stderr
        self.assertNotIn(EXPECTED, output)
        self.assertNotIn(OTHER, output)
        return result, output

    def test_unmanaged_services_and_paths_stop_before_changes(self):
        defaults = yaml.safe_load((TASKS.parent / "vars/main.yml").read_text())
        checks = yaml.safe_load((TASKS / "main.yml").read_text())
        gate = next(task for task in checks
                    if task["name"] == "Stop for discovery when the host needs adoption")
        for enabled, service, present, allowed in [
            (False, "k3s.service", False, False),
            (True, "docker.service", False, False),
            (True, "k3s.service", True, False),
            (True, "k3s.service", False, True),
        ]:
            with self.subTest(enabled=enabled, service=service, present=present):
                result, output = self.run_play([{
                    "hosts": "localhost",
                    "gather_facts": False,
                    "vars": {
                        **defaults,
                        "k3s_enabled": enabled,
                        "preflight_paths": {"results": [{"stat": {"exists": present}}]},
                    },
                    "tasks": [
                        {"ansible.builtin.set_fact": {"ansible_facts": {"services": {service: {}}}}},
                        gate,
                    ],
                }])
                self.assertEqual(result.returncode == 0, allowed, output)
                self.assertIn("changed=0", output)
                if not allowed:
                    self.assertIn("Existing runtime or cluster detected", output)

    def test_root_and_matching_identity_are_repeatable_and_unchanged(self):
        for _ in range(2):
            result, output = self.run_preflight()
            self.assertEqual(result.returncode, 0, output)
            self.assertRegex(output, r"changed=0\s+unreachable=0\s+failed=0")

    def test_non_root_is_rejected(self):
        result, output = self.run_preflight(uid=1000)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires effective root privileges", output)

    def test_remote_execution_is_rejected(self):
        result, output = self.run_preflight(execution_connection="ssh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("supports local execution", output)

    def test_wrong_identity_is_rejected(self):
        result, output = self.run_preflight(observed=OTHER)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match", output)

    def test_missing_and_invalid_expected_identity_are_rejected(self):
        for expected in ("", "not-a-machine-id", "0" * 32, 123):
            with self.subTest(expected=expected):
                result, output = self.run_preflight(expected=expected)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Set preflight_expected_machine_id", output)


if __name__ == "__main__":
    unittest.main()
