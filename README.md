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

## Discover before adoption

Only the human operator may explicitly run discovery against the VPS, after
review and approval. Nothing in CI connects to it:

```sh
ansible-playbook playbooks/discovery.yml
```

Discovery runs read-only shell commands locally. It reports OS/kernel,
selected package and binary versions, service states, presence (not contents)
of common Docker/K3s configuration files, firewall rule counts, and filesystem
and memory capacity. Missing or inaccessible information is not proof of
absence. It does not read kubeconfigs, tokens, environment files, Docker/K3s
configuration contents, firewall rule contents, or workload data. It does not
enumerate all packages or services. Results appear in your local terminal;
do not run with Ansible debug logging, public CI, or a public callback
plugin. Treat even this summary as sensitive, review it before sharing, and
never commit discovery output. Shell startup, OS auditing, or
filesystem access-time updates may still have incidental effects outside
Ansible's control; review host policy before running discovery.

## Changes and review

The separate entry points are `playbooks/bootstrap.yml`,
`playbooks/configure.yml`, and `playbooks/upgrade.yml`. Bootstrap and upgrade
remain fail-closed placeholders. Configuration implements a conservative
Linux baseline; it requires `lab_configuration_confirmed=true` and still
leaves SSH hardening and firewall management disabled unless their individual
gates and review variables are set.

## K3s lifecycle and operating procedure

`playbooks/k3s.yml` is separate from the baseline and does nothing by default.
It is **not** approval to change the existing VPS. Its narrow supported profile
is one Linux systemd server, a local SQLite datastore, and a private IPv4 node
address. It does not configure Docker, Flux, Traefik, Authentik, OpenBao or
applications. Fresh installs retain K3s defaults for Flannel/VXLAN, CoreDNS,
local-path storage, metrics-server, ServiceLB, Traefik and network policy.
Those bundled components may create listeners and firewall rules, including
ports 80/443; review them and the eventual lab-kubernetes ownership boundary
before enabling the role. This role does not install a second ingress
controller or disable existing bundled components.

The pinned K3s release and SHA-256 digests for x86_64 and aarch64 are in
`roles/k3s/vars/main.yml`, sourced from the corresponding
[K3s release](https://github.com/k3s-io/k3s/releases/tag/v1.37.4%2Bk3s1).
The role downloads the binary directly over HTTPS and verifies the pinned
digest; it does not execute the installer script. Re-review release support,
upstream digest, Kubernetes skew, and this role's supported upgrade range
when updating the pin. The config fixes node name/IP, binds and advertises the
private address, uses SQLite, Flannel VXLAN, pod CIDR `10.42.0.0/16` and
service CIDR `10.43.0.0/16`, enables AES-CBC
Secret encryption and writes the root-owned kubeconfig with mode 0600. It
does not pass datastore-reset, join, cluster-init, external datastore or
uninstall flags. Changing the profile of an existing cluster is deliberately
not automated.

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
and restore procedure below, workload owners, version compatibility and a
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

### Backup, upgrade and restore

The detailed [backup and recovery procedure](#k3s-backup-and-host-recovery)
below is a separate, opt-in operation. It is not enabled by the K3s role and
does not establish that the current VPS uses SQLite.

Before an approved change, quiesce application writes as needed and stop K3s
in the maintenance window to obtain a consistent SQLite backup, including
the entire `/var/lib/rancher/k3s/server/db/` directory and WAL files. Securely
back up the matching `/var/lib/rancher/k3s/server/token`, server credentials
including `server/cred/encryption-config.json`, certificates, config, systemd
unit and the verified old binary; also back up workload volumes and external
data using application-consistent methods. Token, encryption keys and
kubeconfig are highly sensitive: encrypt backups, restrict access, test
retention/recovery, and never commit or print them. The server token is
required to decrypt bootstrap data. Restart K3s and validate API, Secrets,
nodes, Docker and applications after backup. Restore-test the entire set on an
isolated disposable host before proceeding.

For upgrade, schedule downtime for the single control plane; workloads can
continue running but API and reconciliation are unavailable, and a restart
or drain can disrupt traffic. Decide with workload owners whether to cordon
and drain, and ensure adequate capacity; do not assume pods can reschedule on
a single node. Record current versions, component health and recovery
checkpoints, run the explicitly selected upgrade, check logs, API readiness,
node/pod health, encrypted Secret reads, networking and workloads, then
uncordon if applicable. Stop on any failure.

There is no general in-place downgrade guarantee. If recovery is required,
isolate the failed host/cluster from clients and external writers, stop K3s,
and restore the *matching pre-upgrade* SQLite directory, token, credentials,
configuration, unit, compatible verified binary and workload data together
using the tested backup procedure. Avoid split brain and reconcile data
written since the backup with workload owners. Start only after verifying
permissions and compatibility, then verify the same health checks. A restore
can lose data since the snapshot and is a separate approved operation; never
use cluster-reset, uninstall or delete the datastore as a shortcut.

## K3s backup and host recovery

**Status:** the real datastore and storage layout have not been verified.
The maintainer must inspect them privately; neither CI nor agents may connect
to the VPS. This procedure is for an explicitly reviewed single-server
SQLite installation matching the K3s role's adoption profile, not a generic
backup for an existing installation. No off-host copy is configured here.
Until an encrypted off-host copy and an isolated restore have succeeded, the
host is **not** replaceable using this automation alone.

### Inventory and select a datastore method

On the approved host, privately review the effective K3s service, systemd
manager environment, config and config fragments, command-line flags, custom
data directory and all overrides. These can contain credentials: never paste
their contents, command output or discovery files into Git, CI or tickets.
Examine the datastore endpoint and cluster-init flags as well as the actual
data directory; a `state.db` file alone does not establish which datastore is
active. Check the installed version and upstream documentation for its
effective configuration. Record the classification and recovery owner in a
private inventory:

| Scope | Recovery source and responsibility |
| --- | --- |
| SQLite | Local `server/db` including WAL; the automation below stops K3s and copies the whole directory. |
| Embedded etcd | Use the installed K3s version's [etcd snapshot and restore procedure](https://docs.k3s.io/datastore/backup-restore); this automation refuses etcd. Save the matching server token. |
| External datastore | Its owner must arrange engine-native, consistent backups, credentials, endpoint and a tested restore independently; this automation refuses external configurations. |
| K3s recovery material | Matching server token, `server/cred`, `server/tls`, config, service, binary/version and network/node identity. The token decrypts datastore bootstrap data, including Secret-encryption material; retain matching encryption keys and KMS/SOPS recovery separately as applicable. Never print them. |
| Application state | Inventory every PV, local-path directory, database, external service and Docker volume with its owner, storage location, consistency method and restore order. A K3s datastore snapshot does **not** back up PV contents. |
| Desired state | Git-managed Ansible, Terraform and lab-kubernetes/Flux resources are reproducible definitions, not backups of cluster-generated state, uncommitted changes, Secrets or persistent data. Record revisions and dependencies privately. |

Unknown, mixed, custom or ambiguous layouts require a separately reviewed
procedure. Do not force them through the SQLite profile or change the live
installation to satisfy preflight. Coordinate application-volume and
database-native backups, retention, integrity checks, consistency, restore
ordering and drills with workload owners in **lab-kubernetes**; that repository
must document and implement those independent responsibilities. This repository
does not modify lab-kubernetes or back up workload data.

### Opt-in local automation

Review the lifecycle adoption preflight above, complete Secret migration,
independently verify SQLite and all paths, and test on a disposable host.
Schedule and obtain explicit approval for a **daily control-plane outage**:
the timer runs at 03:00 host local time. K3s stops while files are copied;
workloads may continue writing, so this is not an application-consistent
checkpoint. Coordinate application quiescence and upgrades separately. Ensure
adequate disk space for at least eight full sets and SQLite's integrity check.

In the ignored private vars file used for K3s adoption set
`k3s_action: adopt`, the lifecycle review variables, `k3s_backup_enabled: true`
and `k3s_backup_review_confirmed: true`. Run locally:

```sh
ansible-playbook playbooks/k3s-backup.yml -e @inventories/lab/host-config.local.yml
```

Default execution does nothing; check mode is rejected when enabled. The
playbook first performs the existing read-only adoption preflight, then installs
a root-only program, a systemd service and timer. It does not immediately run
a backup. Re-running is idempotent. To stop future runs, explicitly disable
and stop `k3s-recovery-backup.timer` as root; setting the variable false does
not remove an already installed timer. The timer is not persistent across
missed schedules. Changing K3s config, unit or binary requires another reviewed
adoption run to refresh the pinned local fingerprints. Runtime checks reject
known overrides and etcd, but are not a substitute for private review.

Each run serializes against itself, requires an active K3s service, stops it,
copies `server/db`, `server/cred`, `server/tls`, the matching token, config,
unit and binary, checks SQLite `integrity_check`, and checks SHA-256 of every
copied file before publishing the set. It requires the token to be a regular,
root-owned, root-only file (not a symlink); other layouts need review. It
flushes the verified files and directories, then publishes only after K3s
starts successfully. It attempts to restart K3s even when copying fails. It
keeps seven completed local sets, deleting old ones only
after a verified new set and successful service start. The checksum manifest
detects accidental corruption, not malicious tampering. Local sets are
**plaintext**, root-only under `/var/backups/k3s-recovery`; use full-disk
encryption as appropriate and restrict console/root access. Incomplete hidden
staging directories after a crash require private investigation and cleanup.
An unpublished verified staging set is also retained if K3s fails to restart;
investigate before considering it for recovery.
Do not publish, fetch into CI, or commit any backup.

The operator must independently monitor `k3s-recovery-backup.service`, the
timer, latest successful snapshot age, disk space and API/application health,
with alerts to a responsible person. A failed or missed run is not a backup.
Inspect `systemctl status` and the journal privately; errors are intentionally
generic. Abrupt termination or power loss can leave K3s stopped: use console
access to investigate and start the service, then validate the API and
workloads. The script does not check API readiness, upload, encrypt, notify,
or coordinate with other maintenance. Serialize backup runs with upgrades,
Secret rotation, configuration changes and application backup windows; its
lock only prevents overlapping instances of this backup.

### Off-host design and AWS boundary

After maintainer approval, design a separate authenticated, encrypted off-host
copy of each **complete** set, including its manifest, with independent
verification after transfer and restore testing. Prefer client-side authenticated
encryption with a recovery key held separately offline by authorized
maintainers; verify the exact tool, key escrow, rotation, recovery and key-loss
procedure before deployment. An unkeyed SHA-256 manifest is not authentication.
Do not store encryption keys beside ciphertext or depend solely on the lost
cluster for credentials.

Possible **lab-terraform** changes, not implemented or selected here: a
private versioned object bucket with public access blocked, encryption, bounded
retention/lifecycle and budget alerts; separate narrowly scoped backup-write,
recovery-read/decrypt and administration identities, with deletion/retention
controls independent of the host. Assess immutable retention, key and object
costs, minimum storage periods, transfer, restore charges, region, threat
model and break-glass access before choosing them. Restrict key policies,
audit access, test allowed and denied operations and avoid granting the host
delete or recovery-decrypt privileges. Use reviewed short-lived credentials
appropriate for the non-AWS host; do not add static AWS keys, expose the K3s
API, select a production destination, or create billable resources in CI.
Host compromise can still corrupt future backups; retain independent historical
copies and monitor failures. This design is not an implemented upload.

### Isolated recovery and verification

Use a disposable host isolated from production clients, DNS, storage and
external writers. Record backup time, target RPO/RTO, versions and owners;
choose a matching coordinated datastore/application checkpoint. Securely
obtain/decrypt the approved off-host set into root-only temporary storage.
Run `sha256sum -c SHA256SUMS` from inside the set without publishing output;
independently validate SQLite integrity and authentication of the encrypted
archive. Treat the token, database and all copied files as secrets.

1. Provision an empty compatible OS using the **fresh-host** process, without
   starting a new K3s cluster. Provide console access, private networking,
   firewall rules and the same compatible K3s version; verify the restored
   binary against its independently trusted release digest. Do not use the
   fresh-install role to initialize a datastore over the restore.
2. With K3s stopped and disabled, restore the matching set's `db`, `cred` and
   `tls` directories and `token` to `/var/lib/rancher/k3s/server/`, and its
   config, unit and verified binary to their original paths. Restore root
   ownership, restrictive modes (binary executable), systemd daemon reload,
   and only the reviewed configuration. Never combine sets from different
   times. Preserve the prior directories for rollback on a nonempty test host;
   never overwrite production without a separately approved rollback plan.
3. Before starting, review the original node name, IP, certificate SANs,
   endpoint and DNS against the isolated host. Prefer an isolated network
   reproducing the original addressing; if not possible, plan and test the
   installed K3s release's supported certificate/node identity transition.
   Do not reconnect to production or assume an address change is automatic.
   Start the restored service and investigate any bootstrap or encryption
   errors rather than resetting the cluster.
4. Restore application volumes and databases from their independent,
   coordinated backups using workload owners' procedures. Verify checksums,
   database-native consistency, sample application records and Secret reads
   without disclosing values; check API `/readyz`, node readiness, DNS,
   networking, pods and application behavior. Compare with the recorded
   checkpoint and note unrecoverable writes since it.
5. Test loss of the host, missing/wrong token, corrupt data, failed backup,
   missed schedule and a restore from the off-host copy. Record timings,
   evidence and gaps privately; destroy test copies securely. A successful
   checksum or service start alone is not a restore test. Keep test clusters
   isolated throughout to prevent split brain or external side effects.

Before any upgrade, take and verify a coordinated backup and test restoration
with the **old** K3s version and matching credentials/data; check the target
release's upgrade and restore compatibility. Take a new verified set after
successful upgrade or Secret rotation. Roll back by restoring a tested matching
set on an isolated replacement, not by assuming an in-place downgrade is safe.
Restores lose later writes and may require reconciling external state.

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
for local secret-handling conventions, migration drills and the Flux
federation design. It does not authorize changes to the existing issuer,
host, AWS resources, or workloads.

### OIDC metadata preview

The K3s role does **not** implement issuer migration. Do not use its normal
install, adoption or upgrade actions to change the issuer.
`playbooks/oidc-publish.yml` currently implements **preview only**. It does
not publish, invalidate caches, restore versions, or verify public HTTPS
content. Do not treat it as completing the federation prerequisites.
An authorized human can use it after issuer migration on a supported cluster,
with local `k3s kubectl` access, a trusted K3s kubeconfig, `ip`, and a
certificate valid for the reviewed, locally assigned RFC1918 node address.
It fetches discovery and JWKS locally and fails closed unless their exact
SHA-256 hashes match independently verified, known-good documents. It accepts
only the reviewed RSA/RS256 discovery and public-key schema; other valid
cluster configurations require separate review rather than bypassing checks.

Privately validate the known-good documents and their correspondence to the
intended cluster and signing identity first; merely hashing an unverified
response does not establish trust. Record their hashes with `sha256sum` on the
protected copies. In a vars file **outside Git**, set
`oidc_publish_enabled: true`, `oidc_publish_local_ipv4`, and
`oidc_publish_expected_discovery_sha256` and
`oidc_publish_expected_jwks_sha256` to the reviewed values. Then, only after
approval and isolated testing, run:

```sh
ansible-playbook playbooks/oidc-publish.yml -e @/secure/private-vars.yml
```

The role does not print documents or credentials. Keep private inventory,
kubeconfigs, trust documents and operator records out of Git and CI. A
successful preview is not permission to publish, restart K3s, or enable AWS
trust. Follow the separate recovery and testing guidance in the identity
design.

Review configuration changes locally first:

```sh
ansible-playbook playbooks/configure.yml --check --diff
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

The isolated backup fixture tests run in CI and can also be run locally with
`python3 -m unittest discover -s tests -v`. They mock service operations and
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
