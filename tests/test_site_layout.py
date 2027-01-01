from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class SiteLayoutTest(unittest.TestCase):
    def load_yaml(self, relative_path):
        return yaml.safe_load((ROOT / relative_path).read_text())

    def test_canonical_inventory_targets_only_localhost(self):
        inventory = self.load_yaml("inventories/hosts.yml")
        hosts = inventory["all"]["children"]["lab"]["hosts"]
        self.assertEqual(list(hosts), ["localhost"])
        self.assertEqual(hosts["localhost"], {})
        self.assertEqual(
            self.load_yaml("inventories/host_vars/localhost.yml")[
                "ansible_connection"
            ],
            "local",
        )

    def test_site_operations_are_explicit_and_fail_closed(self):
        plays = self.load_yaml("playbooks/site.yml")
        validator = plays[0]
        operation_assertion = validator["tasks"][0]["ansible.builtin.assert"]
        self.assertIn("site_operation | default('')", operation_assertion["that"][0])

        dispatch = {
            entry["ansible.builtin.import_playbook"]: entry["when"]
            for entry in plays[1:]
        }
        self.assertEqual(
            dispatch,
            {
                "configure.yml": "site_operation | default('') == 'configure'",
                "discovery.yml": "site_operation | default('') == 'discover'",
                "adopt.yml": "site_operation | default('') == 'adopt'",
                "upgrade.yml": "site_operation | default('') == 'upgrade'",
                "k3s-backup.yml": "site_operation | default('') == 'backup'",
                "oidc-publish.yml": "site_operation | default('') == 'oidc_preview'",
            },
        )
        self.assertEqual(
            validator["tasks"][1]["when"], "site_operation == 'converge'"
        )
        self.assertEqual(
            validator["tasks"][2]["when"], "site_operation == 'oidc_publish'"
        )
        self.assertEqual(
            validator["tasks"][3]["when"], "site_operation == 'aws_publish'"
        )

    def test_adoption_and_upgrade_select_k3s_lifecycle_actions(self):
        self.assertEqual(
            self.load_yaml("playbooks/adopt.yml")[0]["vars"]["k3s_action"],
            "adopt",
        )
        self.assertEqual(
            self.load_yaml("playbooks/upgrade.yml")[0]["vars"]["k3s_action"],
            "upgrade",
        )

    def test_configure_runs_preflight_before_host_roles(self):
        configure = self.load_yaml("playbooks/configure.yml")[0]
        tasks = configure["pre_tasks"]
        preflight = next(
            task for task in tasks
            if task["name"] == "Validate the target before applying host roles"
        )
        self.assertEqual(preflight["ansible.builtin.include_role"]["name"], "preflight")
        ssh_gate = next(
            task for task in tasks
            if task["name"] == "Validate SSH hardening approvals before any host changes"
        )
        self.assertEqual(
            ssh_gate["ansible.builtin.include_role"],
            {"name": "safe_host_hardening", "tasks_from": "validate"},
        )
        firewall_gate = next(
            task for task in tasks
            if task["name"] == "Keep firewall changes blocked before any host changes"
        )
        self.assertEqual(
            firewall_gate["ansible.builtin.include_role"]["name"], "firewall"
        )
        self.assertLess(tasks.index(preflight), tasks.index(ssh_gate))
        self.assertLess(tasks.index(ssh_gate), tasks.index(firewall_gate))

        preflight_role = self.load_yaml("roles/preflight/tasks/main.yml")
        self.assertEqual(
            preflight_role[0]["ansible.builtin.include_tasks"],
            "validate_execution.yml",
        )
        self.assertEqual(
            preflight_role[1]["ansible.builtin.setup"]["gather_subset"], ["min"]
        )
        self.assertIn(
            "ansible_connection | default('') == 'local'",
            self.load_yaml("roles/preflight/tasks/validate_execution.yml")[0][
                "ansible.builtin.assert"
            ]["that"],
        )
        self.assertEqual(
            self.load_yaml("roles/preflight/vars/main.yml")[
                "preflight_debian_major_versions"
            ],
            ["12", "13"],
        )


if __name__ == "__main__":
    unittest.main()
