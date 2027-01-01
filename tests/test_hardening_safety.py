import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class HardeningSafetyTest(unittest.TestCase):
    def run_role(self, role, variables=None):
        play = [{
            "hosts": "localhost",
            "gather_facts": False,
            "tasks": [{
                "ansible.builtin.include_role": {"name": role},
            }],
        }]
        with tempfile.TemporaryDirectory() as directory:
            playbook = Path(directory) / "role.yml"
            playbook.write_text(yaml.safe_dump(play))
            command = [
                "ansible-playbook", "-i", "localhost,", "-c", "local",
                str(playbook),
            ]
            if variables:
                command.extend(["-e", json.dumps(variables)])
            result = subprocess.run(
                command,
                cwd=ROOT,
                env={**os.environ, "ANSIBLE_NOCOLOR": "1"},
                text=True,
                capture_output=True,
                check=False,
            )
        return result, result.stdout + result.stderr

    def test_ssh_access_requires_external_test_and_console_recovery(self):
        result, output = self.run_role(
            "safe_host_hardening",
            {"safe_host_hardening_ssh_manage": True},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("independent client access test", output)
        self.assertRegex(output, r"changed=0\s+unreachable=0\s+failed=1")

    def test_firewall_role_is_a_safe_noop_by_default(self):
        result, output = self.run_role("firewall")
        self.assertEqual(result.returncode, 0, output)
        self.assertRegex(output, r"changed=0\s+unreachable=0\s+failed=0")

    def test_firewall_changes_fail_closed(self):
        result, output = self.run_role("firewall", {"firewall_manage": True})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Firewall management is intentionally unavailable", output)
        self.assertRegex(output, r"changed=0\s+unreachable=0\s+failed=1")

    def test_ssh_role_does_not_claim_transport_reconnection_as_access_test(self):
        tasks = yaml.safe_load(
            (ROOT / "roles/safe_host_hardening/tasks/main.yml").read_text()
        )
        validation = yaml.safe_load(
            (ROOT / "roles/safe_host_hardening/tasks/validate.yml").read_text()
        )
        serialized = yaml.safe_dump(tasks + validation)
        self.assertNotIn("wait_for_connection", serialized)
        self.assertNotIn("reset_connection", serialized)
        self.assertIn("safe_host_hardening_ssh_access_tested_from_client", serialized)
        self.assertIn("safe_host_hardening_ssh_console_recovery_tested", serialized)


if __name__ == "__main__":
    unittest.main()
