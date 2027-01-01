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

    def test_site_checks_access_and_cluster_before_writes(self):
        site, = self.load_yaml("playbooks/site.yml")
        self.assertEqual(site["hosts"], "lab")
        self.assertNotIn("pre_tasks", site)
        self.assertNotIn("tasks", site)
        self.assertEqual(site["roles"], [
            "preflight",
            "firewall",
            "common",
            {"role": "ssh", "when": "ssh_manage | bool"},
            {"role": "k3s", "when": "k3s_enabled"},
        ])
        checks = self.load_yaml("roles/preflight/tasks/main.yml")
        self.assertIn({"name": "ssh", "tasks_from": "validate"},
                      [task.get("ansible.builtin.import_role") for task in checks])
        self.assertIn({"name": "k3s", "tasks_from": "inspect"},
                      [task.get("ansible.builtin.include_role") for task in checks])

    def test_only_upgrade_can_replace_an_existing_binary(self):
        self.assertEqual({p.name for p in (ROOT / "playbooks").glob("*.yml")},
                         {"site.yml", "discovery.yml", "backup.yml", "upgrade.yml"})
        for entry in ("discovery", "backup"):
            self.assertNotIn("tasks_from: apply", (ROOT / f"playbooks/{entry}.yml").read_text())
        approval = self.load_yaml("roles/preflight/tasks/main.yml")[0]
        self.assertIn("k3s_action == 'install'", approval["ansible.builtin.assert"]["that"])
        apply, = self.load_yaml("roles/k3s/tasks/main.yml")
        self.assertIn("not k3s_existing", apply["when"])
        upgrade, = self.load_yaml("playbooks/upgrade.yml")
        self.assertEqual(upgrade["tasks"][0]["ansible.builtin.include_role"]["tasks_from"], "apply")
