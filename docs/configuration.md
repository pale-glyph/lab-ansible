# Configuration

## Changes and review

Use playbooks/site.yml only on disposable Debian 12 VMs without Docker. Enable K3s only for a fresh installation or a matching reviewed repeat run.
Use playbooks/upgrade.yml separately for reviewed K3s upgrades.
Configuration implements a conservative Linux baseline; it requires
`lab_configuration_confirmed=true` for each run. It supports local execution
on the intended host only; SSH-based configuration is unsupported. SSH
hardening is opt-in. Firewall changes are unavailable until actual host and
provider policy has been inspected and a policy-specific implementation has
been tested on a disposable host.

## Baseline role scope

The `preflight` role gathers minimum facts and rejects unsupported platforms
and non-root effective privileges before configuration. In a protected private
vars file, set `preflight_expected_machine_id` to the independently verified
32-character lowercase hexadecimal value from the intended host's
`/etc/machine-id`. The default is empty and blocks configuration, including
check mode. The comparison is redacted; do not commit, print or share the
value, use verbose/debug logging, or pass it on the command line. The file
must be readable and regular. A machine ID can be cloned or changed: it only
helps detect accidental target selection, not authenticate a host. Verify
the target independently, and resolve missing or mismatched identity manually;
never regenerate it to pass preflight. Extra vars can override all role inputs.
Preflight also rejects any Ansible connection other than `local` before it
gathers host facts. The canonical `localhost` inventory fixture is for
controller-side validation; set up a protected local inventory and verify
`--list-hosts` before running on the intended host. The machine ID is a
mis-targeting check, not an authentication mechanism.

Site requires Debian 12 with systemd. Preflight inspects installed services and
runtime paths before writes. When K3s is enabled, its profile audit handles
cluster state. Otherwise preflight rejects existing cluster footprints.
Verify recovery, network policy and capacity independently. Discovery,
backup and upgrade have separate prerequisites.

It installs `sudo` and can add named non-root accounts with operator-supplied
SSH public keys. Added keys are non-exclusive; the role does not remove users,
keys, packages, services, or existing sudo configuration. Accounts are placed
in the `sudo` group by default. Sudo continues to use the distribution's
normal policy; provide any required become password through Ansible's normal
interactive or approved secret mechanism, never inventory.

Time synchronization is disabled by default to avoid replacing an existing
provider: after discovery, set `common_time_sync_enabled: true`,
`common_time_sync_service` to the intended service, and set
`common_time_sync_package` only if that package should be installed.
Installing a different provider such as chrony may displace
systemd-timesyncd. Security updates are opt-in
(`common_security_updates_enabled: true`); when
enabled, unattended-upgrades is restricted to the distribution's security
origins and does not automatically reboot. Turning the variable off later
does not remove the policy files or package; removal is a separately reviewed
change.

`roles/ssh` manages SSH only and leaves it untouched by
default. Before setting `ssh_manage: true`, an operator
must independently test a new SSH login from a suitable client and test
console recovery, then set
`ssh_access_tested_from_client: true` and
`ssh_console_recovery_tested: true`. These are operator
attestations, not checks performed by Ansible. A local connection reset or
ping is not evidence of SSH access, so the role does not perform either.
OpenSSH settings are validated before reload; if validation fails, the role
attempts to restore the prior drop-in. A lost session or failed restoration
can require manual console recovery; there is no automated recovery if the
host becomes unreachable. Root login remains unchanged unless requested. To
disable root login, identify the already-tested non-root account in
`ssh_daemon_access_user`. The managed file is backed up when
replaced.

Firewall management is split into the `firewall` role and is deliberately
unavailable (`firewall_manage: true` fails before changes). The effective
host and provider firewall policy is unknown, including IPv4/IPv6 behavior
and interaction with Docker/K3s packet-filter chains. Do not select or enable
a firewall manager, add rules, flush chains, or set a default-deny policy
until those policies and required traffic have been inspected and a staged
allow/rollback plan has been reviewed. In particular, do not expose the K3s
API publicly. Test allowed and denied access, failed connectivity, console
recovery, and rollback on a disposable host before implementing or authorizing
live changes. This remains blocked pending policy discovery coordinated with
[issue #11](https://github.com/pale-glyph/lab-ansible/issues/11) and disposable
integration testing. A firewall or provider policy change can cut off access;
agents and CI do not perform these checks or live changes.

## K3s configuration

### Access and preflight

An RFC1918 address is not itself a firewall. Before any run, independently
verify that the address belongs to the intended interface and is reachable
only by the host and explicitly authorized administrators, including over
IPv6, provider networking/NAT, and Docker/K3s packet-filter chains. Deny
untrusted access to TCP 6443 and other control-plane ports using a reviewed
host/provider firewall or private network; this role neither configures nor
tests that firewall. Confirm pod-to-API connectivity and all actual Flannel,
DNS, workload and management traffic on a representative disposable host.
Ensure the pinned pod/service networks do not overlap with Docker, host or
other routed networks; verify Flannel's selected interface and routing.
If the VPS lacks a suitable private address or isolation, do not use this
profile. AWS federation is not a reason to expose the API. Use a protected
VPN or SSH access and run `sudo k3s kubectl` on the host; do not publish or
commit the administrative kubeconfig, tokens or certificates.

Inventory the existing service unit, drop-ins, environment, config fragments,
datastore, node count, binary origin and version, network, Secrets and
workloads **privately**. Confirm there is only one server and no agents,
external datastore, embedded etcd or unreviewed alternate installation.
Discovery in this repository does not establish these facts. Confirm console
recovery, disk/memory capacity, registry and image availability, the backup
and [restore procedure](backup.md), workload owners, version compatibility and a
maintenance window. Coordinate with host hardening, backups and workload
identity; do not run this before their dependencies are reviewed.

In an ignored local vars file, set `k3s_node_name` to the existing node name
and `k3s_node_ip` to its actual private IPv4 address. Set
`k3s_review_confirmed`, `k3s_network_review_confirmed`, and
`k3s_backup_restore_confirmed` to true only after that review. The role
rejects check mode: it cannot safely preview its live state checks or service
changes. Test the exact procedure and idempotency on an isolated disposable
host first; never put host-specific values in this public repository.

* **Adopt**: run `playbooks/discovery.yml` with `k3s_audit_enabled: true`, set `k3s_existing_state_reviewed:
  true` after reviewing local manifests, generated and custom runtime state,
  systemd manager environment, network, workloads and all other overrides,
  and, only after verifying that all
  existing Secrets have been migrated, `k3s_existing_secrets_migrated: true`.
  This is a read-only compatibility audit, not a conversion. It requires the
  pinned verified binary, the exact role service unit and equivalent config,
  active Secret encryption, a single matching node and SQLite. It refuses
  config fragments, registry overrides, systemd drop-ins and other layouts.
  A normal installer-created unit may not match. Stop and plan a separate,
  approved migration rather than editing the live unit to force adoption.
* **Fresh host only**: use `playbooks/site.yml` with `k3s_enabled: true` and
  `k3s_fresh_host_confirmed: true` after independently confirming *all*
  prior K3s installations, data and services are absent. Path checks are not
  exhaustive. The role creates its config/unit, installs the verified
  binary, starts K3s and verifies API readiness and encryption. Repeating the
  action validates the existing installation first; set the Secret migration
  confirmation after checking the new cluster. A partial failed installation
  requires manual investigation; do not delete data to make a retry pass.
* **Upgrade**: run `playbooks/upgrade.yml`, set
  `k3s_existing_state_reviewed: true` after the same review, provide the independently
  verified SHA-256 of the current binary in `k3s_previous_binary_sha256`, and
  set `k3s_existing_secrets_migrated: true`. Only an older 1.36 or 1.37
  binary may advance to the pinned 1.37 release; the role refuses downgrades,
  skipped minors and unknown profiles. The role replaces the binary and
  restarts K3s, then checks API readiness and encryption. Review the exact
  upstream release notes and every intervening minor first. It does not drain,
  back up, or automatically roll back.

For a reviewed fresh installation only, run locally with the private vars file.

```sh
ansible-playbook playbooks/site.yml -e @/secure/private-vars.yml -e lab_configuration_confirmed=true
```

### Existing Secrets and key recovery

The role will **not** turn on encryption for an existing cluster or infer
that old records were rewritten. Follow the
[K3s encryption migration procedure](https://docs.k3s.io/cli/secrets-encrypt#enable-secrets-encryption-on-an-existing-cluster)
for the *installed* release after backup and explicit approval. For versions
supporting the current single-server procedure: check `k3s secrets-encrypt
status`, run `enable`, add `secrets-encryption` to the existing server config
and restart, confirm the disabled/start stage, run `rotate-keys`, restart and
verify enabled/`reencrypt_finished` and matching hashes. On this role's
private-address profile, append `--server https://<private-node-ip>:6443`
to each `k3s secrets-encrypt` subcommand. Older versions require their
version-specific documented procedure; do not improvise or skip stages.
Confirm old Secrets were rewritten, the API can read them and workloads still
work without printing secret values. Status `Enabled` alone only proves new
writes are encrypted. For future key rotation follow the upstream
[single-server rotation procedure](https://docs.k3s.io/cli/secrets-encrypt#encryption-key-rotation),
wait for `reencrypt_finished`, verify application reads and capture a new
recoverable backup before retiring old material. Failed/interrupted rotation
needs investigation, not forced key deletion.
