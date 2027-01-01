# K3s upgrade and rollback

Use `playbooks/site.yml` with `site_operation=upgrade`, or the direct
`playbooks/upgrade.yml` entry point, after
[preflight](configuration.md#access-and-preflight). This operation upgrades
K3s only; it does not upgrade the operating system.

The detailed [backup and recovery procedure](backup.md) is a separate, opt-in operation. It is not enabled by the K3s role and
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
