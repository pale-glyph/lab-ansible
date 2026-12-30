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
`playbooks/configure.yml`, and `playbooks/upgrade.yml`. Bootstrap and upgrade
remain fail-closed placeholders. Configuration implements a conservative
Linux baseline; it requires `lab_configuration_confirmed=true` and still
leaves SSH hardening and firewall management disabled unless their individual
gates and review variables are set.

## Baseline role scope

`roles/linux_baseline` supports **Debian 12/13** and **Ubuntu 22.04/24.04**.
It installs `sudo` and can add named non-root accounts with operator-supplied
SSH public keys. Added keys are non-exclusive; the role does not remove users,
keys, packages, services, or existing sudo configuration. Accounts are placed
in the `sudo` group by default. Sudo continues to use the distribution's
normal policy; provide any required become password through Ansible's normal
interactive or approved secret mechanism, never inventory.

Time synchronization is disabled by default to avoid replacing an existing
provider: after discovery, set `linux_baseline_time_sync_enabled: true`,
`linux_baseline_time_sync_service` to the intended service, and set
`linux_baseline_time_sync_package` only if that package should be installed.
Installing a different provider such as chrony may displace
systemd-timesyncd. Security updates are opt-in
(`linux_baseline_security_updates_enabled: true`); when
enabled, unattended-upgrades is restricted to the distribution's security
origins and does not automatically reboot. Turning the variable off later
does not remove the policy files or package; removal is a separately reviewed
change.

`roles/safe_host_hardening` leaves SSH and firewall untouched by default.
When enabled, SSH only adds a drop-in after checking that the include directory
is used, validating both the file and effective daemon configuration, and
checking a reset/new Ansible SSH connection after reload. This uses the
configured Ansible account and credentials; it does not prove a different
account works. OpenSSH uses the first value found, so earlier drop-ins such as
cloud-init's `50-cloud-init.conf` can prevent later settings from taking
effect; the role checks effective settings and attempts to restore its prior
drop-in if validation or reconnection fails. Password authentication and root
login remain unchanged unless their separate variables are enabled. The
managed file is backed up by Ansible when replaced.

Firewall management is limited to an already-running **firewalld** instance
and an already-active zone selected by the operator. It refuses to run with
active UFW or nftables services, does not install/start a firewall manager,
and does not delete existing rules. After the operator supplies the current
SSH port and all required service/K3s ports and confirms review/recovery, it
adds those permits before setting that zone's target to `DROP` (or explicitly
`%%REJECT%%`). Firewalld's existing service and port permits remain. Docker
and K3s may install their own packet-filter rules; this role does not inspect,
rewrite, or guarantee control over those rules. Do not opt in until the
operator has verified the selected zone, Docker behavior, K3s server/agent
topology and flannel/backend requirements, and existing intended services.
The selected active zone must carry the operator's management traffic. Ports
are zone-wide; this role does not infer source restrictions. If the
post-change connection test fails, the firewall changes are not automatically
reverted; restore the recorded zone target/rules from console access.

The role defaults and supported release checks are the contract; do not copy
sample K3s ports without matching them to the host's actual configuration.
For example, declare service/K3s port entries in the private local variables
file as
`safe_host_hardening_firewall_k3s_ports: [{port: 6443, protocol: tcp}]`
only if that port is required and intended for exposure.
`safe_host_hardening_firewall_ssh_port` defaults to the Ansible connection
port (or 22); set it explicitly if that is not the daemon's actual operator
port. Empty service/K3s lists are intentional defaults, not a statement that
a running workload needs no network access.

## Existing-host adoption and clean-host bootstrap

Do not treat the first successful play as permission to make every change.
For the existing VPS, use small reviewed stages:

1. Follow the discovery procedure above and privately record OS/release,
   actual SSH daemon port and access method, admin account/key recovery,
   active firewall manager and zone, existing service allowances, Docker
   networking, and K3s roles/network backend/required ports. Discovery is
   incomplete when permissions prevent inspection; resolve gaps manually.
2. Test the exact role variables and recovery steps on a disposable host with
   the same supported OS release and representative Docker/K3s networking.
   Keep an independent console/provider recovery session available.
3. Keep private host-specific values in the ignored
   `inventories/lab/hosts.local.yml` or a separate ignored
   `inventories/lab/host-config.local.yml`, not in tracked inventory. For
   example, the vars file can include:

   ```yaml
   linux_baseline_admin_users:
     - name: operator
       ssh_public_key: "ssh-ed25519 ..."
   ```

   Use a real public key locally and never commit host details. Review all
   variables privately.
4. Apply only the baseline first, after recording backups and a maintenance
   window:

   ```sh
   ansible-playbook -i inventories/lab/hosts.local.yml playbooks/configure.yml \
     -e @inventories/lab/host-config.local.yml \
     -e lab_configuration_confirmed=true --check --diff
   ansible-playbook -i inventories/lab/hosts.local.yml playbooks/configure.yml \
     -e @inventories/lab/host-config.local.yml \
     -e lab_configuration_confirmed=true
   ```

   Check mode is only a preview; it cannot prove the behavior of service,
   package, SSH, or firewall changes. The administrator authorized-key task is
   skipped in check mode so a not-yet-created account does not cause a false
   failure; the proposed key is therefore not previewed. SSH check mode cannot
   validate the not-yet-written proposed drop-in; the role skips reload and
   connection verification in check mode. `lab_configuration_confirmed=true`
   is a deliberate mutation gate, not a substitute for review.
5. To stage SSH separately, first verify key-based access as the current
   non-root operator. In the private vars set
   `safe_host_hardening_ssh_manage: true` and
   `safe_host_hardening_ssh_access_verified: true`; only set
   `safe_host_hardening_sshd_disable_password_authentication` or
   `safe_host_hardening_sshd_disable_root_login` after independently
   confirming replacement access. Run in a maintenance window with console
   access. The role tests the current Ansible connection after reload but
   cannot verify a different account or out-of-band recovery path.
6. Only stage firewall management after reviewing every existing allowance
   and confirming Docker/K3s requirements. In private vars, set
   `safe_host_hardening_firewall_manage: true`, each of
   `safe_host_hardening_firewall_manager_audit_confirmed`,
   `safe_host_hardening_firewall_existing_rules_reviewed`,
   `safe_host_hardening_firewall_docker_k3s_reviewed`, and
   `safe_host_hardening_firewall_recovery_access_confirmed` to true; set
   `safe_host_hardening_firewall_zone` to an already active zone and enumerate
   all required ports in `safe_host_hardening_firewall_service_ports` and
   `safe_host_hardening_firewall_k3s_ports`.
   Include the actual operator SSH port. Re-run check mode, then apply in a
   maintenance window while keeping console/provider access available.

For a **clean host**, first provision a supported OS and establish a verified
non-root SSH account/key, Python/Ansible connectivity, console recovery, and
any required firewall manager by a separately reviewed human bootstrap
procedure. This repository's `playbooks/bootstrap.yml` remains intentionally
unimplemented: the baseline role does not provision a host, install a
firewall manager, or make assumptions about cloud-init, networking, or K3s.
Run discovery and use the same staged configuration process only after that
foundation is verified.

Before any approved mutation, record rollback steps, backup locations,
recovery access, and a maintenance window. For SSH, use the console to restore
the previous `sshd_config.d` file from the backup created by the template task
(or remove only the newly created role-owned drop-in if none existed), run
`sshd -t`, and reload SSH. For firewalld, use the console to restore the
recorded zone target and any changed intended permits; do not flush the
ruleset. Package/service changes require their own reviewed rollback and are
not automatically undone. Never assume rollback is automatic.

See [SOPS and K3s-to-AWS workload identity](docs/sops-and-k3s-aws-identity.md)
for the design-only local secret-handling conventions and proposed Flux
federation evaluation. It does not authorize changes to the existing issuer,
host, AWS resources, or workloads.

Review configuration changes locally first:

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
