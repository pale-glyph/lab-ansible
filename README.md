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
operation. The previous `inventories/lab/hosts.yml` remains available for
existing commands.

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

## Choose an operation

Debian 12 is the initial disposable-test target; this change adds no disposable
host integration evidence. The baseline retains support for Debian 13 and
Ubuntu 22.04/24.04; the [K3s profile](docs/architecture.md)
requires a single systemd server, SQLite and private IPv4. Verify the existing
host independently before assuming compatibility. Rehearse changes and recovery
on a disposable host first. Production operations require explicit human approval.

`playbooks/site.yml` is the operation selector. Always provide exactly one
`site_operation`; it does not select an operation by default:

| `site_operation` | Behavior |
| --- | --- |
| `configure` | Existing [Linux baseline and optional hardening](docs/configuration.md); requires explicit `lab_configuration_confirmed=true`. |
| `discover` | [Read-only discovery and staged adoption](docs/adoption.md). Keep findings private. |
| `adopt` | Read-only compatibility audit of an existing K3s installation; see [K3s configuration](docs/configuration.md#access-and-preflight). |
| `upgrade` | Reviewed K3s upgrade only; see [upgrade and recovery](docs/upgrade.md). |
| `backup` | [Local backup and manual recovery drills](docs/backup.md). Off-host recovery requires separate operator work. |
| `oidc_preview` | [Trusted local metadata preview](docs/sops-and-k3s-aws-identity.md#oidc-metadata-preview), not publication. |
| `converge` | Intentionally fails before changes: firewall changes remain blocked pending host/provider policy discovery and testing, and the required Flux integration is not implemented. |
| `oidc_publish`, `aws_publish` | Intentionally fail before changes. OIDC publication is unimplemented; AWS publication is independently authorized and is not a host operation. |

For example, after review and with an explicit target:

```sh
ansible-playbook -i inventories/hosts.yml playbooks/site.yml \
  -e site_operation=discover --list-hosts
ansible-playbook -i inventories/hosts.yml playbooks/site.yml \
  -e site_operation=configure -e @inventories/lab/host-config.local.yml \
  -e lab_configuration_confirmed=true
```

For configuration, the protected private vars file must include the
independently verified `preflight_expected_machine_id`; see
[configuration preflight](docs/configuration.md#baseline-role-scope).
The direct playbooks remain as a migration path; `bootstrap.yml` remains
intentionally fail-closed because fresh-host provisioning is not implemented.
See the [migration notes](docs/architecture.md#migration-and-implementation-dependencies).
Flux bootstrap is pending; see [Flux](docs/flux.md).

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
