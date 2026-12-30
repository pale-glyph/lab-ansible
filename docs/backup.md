# K3s backup and host recovery

**Status:** the real datastore and storage layout have not been verified.
The maintainer must inspect them privately; neither CI nor agents may connect
to the VPS. This procedure is for an explicitly reviewed single-server
SQLite installation matching the K3s role's adoption profile, not a generic
backup for an existing installation. No off-host copy is configured here.
Until an encrypted off-host copy and an isolated restore have succeeded, the
host is **not** replaceable using this automation alone.

## Inventory and select a datastore method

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

## Opt-in local automation

Review the [lifecycle adoption preflight](configuration.md#access-and-preflight), complete Secret migration,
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

## Off-host design and AWS boundary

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

## Isolated recovery and verification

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
