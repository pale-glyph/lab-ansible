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
and upgrade playbooks intentionally fail until reviewed implementations exist.

## Local setup

Use Python 3.12 and Ansible from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
ansible-galaxy collection install -r requirements.yml
```

The committed inventory uses a documentation-only address and a placeholder
user. Keep real connection details in an ignored `inventories/lab/hosts.local.yml`
or a separate inventory outside the repository. For example:

```yaml
all:
  children:
    lab:
      hosts:
        vps:
          ansible_host: YOUR_HOST
          ansible_user: YOUR_SSH_USER
```

Pass `-i inventories/lab/hosts.local.yml` instead of the default inventory.
Use a local SSH key or agent (`ssh-add`); never put keys or credentials in
inventory. Verify the server's SSH host-key fingerprint through a trusted
out-of-band channel, then add the verified key to your local `known_hosts`.
Host-key checking stays enabled. Use a dedicated, minimally privileged SSH
account. Discovery does not escalate by default; only use `--become` if
needed and authorized, with narrowly scoped sudo permissions. Some firewall
information may be unavailable without escalation.

## Discover before adoption

Only the human operator may explicitly run discovery against the VPS, after
review and approval. Nothing in CI connects to it:

```sh
ansible-playbook -i inventories/lab/hosts.local.yml playbooks/discovery.yml
```

Discovery uses SSH and read-only commands rather than Ansible's remote Python
modules, which normally create remote temporary files. It reports OS/kernel,
selected package and binary versions, service states, presence (not contents)
of common Docker/K3s configuration files, firewall rule counts, and filesystem
and memory capacity. Missing or inaccessible information is not proof of
absence. It does not read kubeconfigs, tokens, environment files, Docker/K3s
configuration contents, firewall rule contents, or workload data. It does not
enumerate all packages or services. Results appear in your local terminal;
do not run with SSH/Ansible debug logging, public CI, or a public callback
plugin. Treat even this summary as sensitive, review it before sharing, and
never commit discovery output. An SSH login, shell startup, OS auditing, or
filesystem access-time updates may still have incidental effects outside
Ansible's control; review host policy before connecting.

## Changes and review

The separate entry points are `playbooks/bootstrap.yml`,
`playbooks/configure.yml`, and `playbooks/upgrade.yml`. They currently stop
without making changes. Future work must be reviewed in phases: discovery,
an adoption plan and backup/restore test, a small change on a disposable
representative host, then explicit approval for each production phase.
Record rollback steps, backup locations, recovery access, and a maintenance
window before any approved mutation. Never assume a rollback is automatic.

See [SOPS and K3s-to-AWS workload identity](docs/sops-and-k3s-aws-identity.md)
for the design-only local secret-handling conventions and proposed Flux
federation evaluation. It does not authorize changes to the existing issuer,
host, AWS resources, or workloads.

Once implementations exist, review changes locally first:

```sh
ansible-playbook -i inventories/lab/hosts.local.yml playbooks/configure.yml --check --diff
```

Check and diff mode are not a safety guarantee: modules can have incomplete
check-mode support, commands can have side effects, and diffs can expose
secrets. Review output privately. Discovery is not executed in check mode;
run it normally only after approval. Test actual behavior and recovery on
isolated disposable hosts before asking for approval to touch the VPS.

## Validation and PR trust

Run the same credential-free checks locally:

```sh
yamllint .
ansible-lint --offline
for playbook in playbooks/*.yml; do ansible-playbook --syntax-check "$playbook"; done
```

GitHub Actions runs these checks only, with read-only repository permissions,
no VPS access or credentials, no cloud identity, and no deployment. Configure
the `validate` job as a required status check in the default branch's ruleset
or branch protection, require review from the code owner, and restrict bypass.
These settings must be configured in GitHub; this repository cannot enforce
them by itself. A passing check is not approval or a security audit. PRs,
especially from forks, are untrusted: review workflow, dependency and playbook
changes before running them locally or granting secrets; never use
`pull_request_target` to run PR code with elevated trust.
