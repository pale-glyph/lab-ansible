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

The default inventory targets localhost using Ansible's local connection.
Run playbooks directly on the intended machine as a minimally privileged user.
Discovery runs without escalation by default. Use `--become` only when
authorized and needed for restricted information such as firewall details.

## Inventory and overrides

The `lab` group in [hosts.yml](inventories/lab/hosts.yml) contains only
`localhost`. Verify the target with `ansible-inventory --graph` before running
a play. Several plays use sudo locally. Keep role defaults reusable.
For persistent machine settings create `inventories/lab/host_vars/localhost.local.yml`
(ignored by Git and automatically loaded). For one operation pass
`-e @inventories/lab/host-config.local.yml` explicitly. Extra vars override
host settings and play vars. Keep credentials outside Git and protect local
files with mode 0600. [SOPS integration](docs/sops-and-k3s-aws-identity.md)
is design work.

## Choose an operation

The baseline accepts Debian 12/13 and Ubuntu 22.04/24.04. The [K3s profile](docs/architecture.md)
requires a single systemd server, SQLite and private IPv4. Verify the existing
host independently before assuming compatibility. Rehearse changes and recovery
on a disposable host first. Production operations require explicit human approval.

| Playbook under `playbooks/` | Scope and procedure |
| --- | --- |
| `discovery.yml` | Start with [read-only discovery and staged adoption](docs/adoption.md). Keep findings private. |
| `configure.yml` | [Linux baseline and optional hardening](docs/configuration.md). Review access and firewall rollback in the adoption guide first. |
| `k3s.yml` | Disabled by default. Review [configuration and Secrets migration](docs/configuration.md#access-and-preflight) and [upgrade and rollback](docs/upgrade.md). |
| `k3s-backup.yml` | [Local backup and manual recovery drills](docs/backup.md). Off-host recovery requires separate operator work. |
| `oidc-publish.yml` | [Metadata preview](docs/sops-and-k3s-aws-identity.md#oidc-metadata-preview) requires prior issuer migration. Migration and publication are unimplemented. |
| `bootstrap.yml`, `upgrade.yml` | Both stop with an error. [Flux bootstrap](docs/flux.md) is also pending. |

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
