# lab-ansible

Human-operated Ansible for adopting an existing OVH VPS running Docker and K3s,
with a long-term goal of a reproducible single-node K3s host. Nothing here
rebuilds the VPS or automatically deploys on merge.

## Boundaries

- **lab-terraform** manages AWS infrastructure, not this host.
- **lab-ansible** manages the host and K3s, after an explicit adoption review.
- **lab-kubernetes** will manage Flux and workloads.

Existing-host adoption means first understanding and preserving what is
already running. Fresh-host provisioning is a separate, future workflow:
do not apply fresh-host assumptions to this VPS. The bootstrap, configuration,
and upgrade entry points do not provision or replace the existing host.

## Local setup

Use Python 3.12 and Ansible from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
ansible-galaxy collection install -r requirements.yml
```

The default inventory is a localhost fixture using Ansible's local connection.
Configuration supports only local execution directly on the intended machine;
remote SSH configuration is rejected and is not implemented. Run playbooks
directly on the intended machine as a minimally privileged user.
Discovery runs without escalation by default. Use `--become` only when
authorized and needed for restricted information such as firewall details.

## Inventory and overrides

The canonical inventory is [inventories/hosts.yml](inventories/hosts.yml);
`lab` contains only the safe `localhost` fixture. Desired group settings live
in `inventories/group_vars/lab.yml`, and the fixture's local connection is in
`inventories/host_vars/localhost.yml`. Verify the selected target with
`ansible-inventory --graph` and `ansible-playbook ... --list-hosts` before any
operation.

Role defaults yield to group settings, then host settings, then extra vars.
For private host selection, create an ignored `inventories/hosts.local.yml`
and pass it with `-i`; keep persistent host settings in ignored files such as
`inventories/host_vars/<host>.local.yml` or
`inventories/group_vars/lab.local.yml`. One-off variables can be provided with
`-e @/secure/private-vars.yml`. These files are ignored by Git; verify their
permissions and protect credentials with an approved secret mechanism (for
example SOPS), never plain public inventory. This repository does not automate
SOPS decryption; see [SOPS and K3s-to-AWS workload identity](docs/sops-and-k3s-aws-identity.md)
before relying on encrypted inventory. Extra vars override inventory.
Operation approvals are not persistent host settings: provide them explicitly
for each reviewed run.

## Converge a disposable Debian 12 systemd VM

Run locally inside a fresh VM with sudo, working APT sources and console recovery.
Verify its machine ID independently and set preflight_expected_machine_id in
a protected /secure/private-vars.yml. Snapshot before applying. Restore the
snapshot if interrupted or if access or service checks fail.

```sh
ansible-playbook playbooks/site.yml --list-hosts
ansible-playbook playbooks/site.yml -e @/secure/private-vars.yml -e lab_configuration_confirmed=true --check
ansible-playbook playbooks/site.yml -e @/secure/private-vars.yml -e lab_configuration_confirmed=true
```

Repeat the apply and inspect changed tasks and systemctl --failed.
| Playbook | Responsibility |
| --- | --- |
| `discovery.yml` | [Inspect privately](docs/adoption.md). Enable an existing-profile audit with `k3s_audit_enabled: true` or [local metadata preview](docs/sops-and-k3s-aws-identity.md) with `oidc_enabled: true`. |
| `site.yml` | [Baseline, optional SSH and pinned K3s](docs/configuration.md). Set `k3s_enabled: true` only after reviewing the fresh-host requirements. Existing K3s must pass the exact profile audit before baseline writes. |
| `backup.yml` | [Configure reviewed backups](docs/backup.md). |
| `upgrade.yml` | [Disruptive maintenance](docs/upgrade.md). Only this play can replace an existing K3s binary. |

Firewall enforcement, cluster adoption writes, issuer migration, independent
publication and [Flux bootstrap](docs/flux.md) remain open under #29.
Disposable integration evidence is pending #23.

## Migrating private inputs

Replace linux_baseline_ with common_, safe_host_hardening_ssh with ssh
(map the old sshd_ suffix to ssh_daemon_), and oidc_publish_ with oidc_. Review the new
defaults before applying. Site rejects legacy baseline and hardening inputs. Use firewall_manage
for the separate firewall gate. Playbooks select their own K3s actions. Remove k3s_action from private inputs.

## Validation and PR trust

Run credential-free checks locally. Limit YAML lint to tracked files when the virtual environment lives inside the checkout. CI runs yamllint over the clean checkout.

```sh
yamllint $(git ls-files "*.yml" "*.yaml")
ansible-lint --offline
for playbook in playbooks/*.yml; do ansible-playbook --syntax-check "$playbook"; done
```

The isolated backup and OIDC fixture tests run in CI and can also be run locally with
`python3 -m unittest discover -s tests -v`. They use isolated inputs and
do not replace a disposable-host restore drill.

GitHub Actions runs these checks only, with read-only repository permissions,
no VPS access or credentials, no cloud identity, and no deployment. Configure
the `validate` job as a required status check in the default branch's ruleset
or branch protection, require review from the code owner, and restrict bypass.
These settings must be configured in GitHub; this repository cannot enforce
them by itself. A passing check is not approval or a security audit. PRs,
especially from forks, are untrusted: review workflow, dependency and playbook
changes before running them locally or granting secrets; never use
`pull_request_target` to run PR code with elevated trust.
