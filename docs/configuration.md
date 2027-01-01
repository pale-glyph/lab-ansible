# Configuration

## Changes and review

`playbooks/site.yml` selects a reviewed operation with `site_operation`.
`site_operation=configure` delegates to `playbooks/configure.yml`; full
`site_operation=converge` remains blocked until its required components are
implemented. `playbooks/bootstrap.yml` remains fail-closed because fresh-host
provisioning is not implemented. `playbooks/upgrade.yml` now invokes the
reviewed K3s upgrade path; it does not upgrade the operating system.
Configuration implements a conservative Linux baseline; it requires
`lab_configuration_confirmed=true` for each run and leaves SSH hardening and
firewall management disabled unless their individual gates and review
variables are set.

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

This check applies only to configuration, not discovery or K3s lifecycle and
backup entry points. It does not verify networking, service state, capacity,
or recovery readiness; review those independently. Debian 12 is the initial disposable-test target;
Debian 13 and Ubuntu 22.04/24.04 remain supported profiles. No disposable-host
integration run is claimed for this orchestration change.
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
checking the Ansible connection after reload. Local execution cannot verify SSH access. Keep an independent SSH session and test a new login before proceeding. The connection check uses the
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

* **Adopt**: choose `k3s_action: adopt`, set `k3s_existing_state_reviewed:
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
* **Fresh host only**: choose `k3s_action: install` and
  `k3s_fresh_host_confirmed: true` after independently confirming *all*
  prior K3s installations, data and services are absent. Path checks are not
  exhaustive. The role creates its config/unit, installs the verified
  binary, starts K3s and verifies API readiness and encryption. Repeating the
  action validates the existing installation first; set the Secret migration
  confirmation after checking the new cluster. A partial failed installation
  requires manual investigation; do not delete data to make a retry pass.
* **Upgrade**: choose `k3s_action: upgrade`, set
  `k3s_existing_state_reviewed: true` after the same review, provide the independently
  verified SHA-256 of the current binary in `k3s_previous_binary_sha256`, and
  set `k3s_existing_secrets_migrated: true`. Only an older 1.36 or 1.37
  binary may advance to the pinned 1.37 release; the role refuses downgrades,
  skipped minors and unknown profiles. The role replaces the binary and
  restarts K3s, then checks API readiness and encryption. Review the exact
  upstream release notes and every intervening minor first. It does not drain,
  back up, or automatically roll back.

After review, the operator runs locally with the chosen private vars file:

```sh
ansible-playbook playbooks/k3s.yml -e @inventories/lab/host-config.local.yml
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
