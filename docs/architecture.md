# K3s architecture and release policy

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

See [K3s configuration](configuration.md#access-and-preflight) for local access
and [upgrade](upgrade.md) for maintenance. The host baseline and K3s lifecycle use separate plays. The operator
coordinates their order and recovery.

## Migration and implementation dependencies

`playbooks/site.yml` is the new explicit operation selector. Existing direct
entry points remain supported: use `site_operation=configure` for
`configure.yml`, `discover` for `discovery.yml`, `adopt` for the K3s
compatibility audit, `upgrade` for the K3s upgrade, `backup` for the backup
timer, and `oidc_preview` for the read-only metadata preview. The legacy
`inventories/lab/hosts.yml` is retained; new local work should use
`inventories/hosts.yml`, `inventories/group_vars/`, and
`inventories/host_vars/`. Host changes and approvals must still be reviewed
independently.

Full `site_operation=converge` is intentionally blocked before any mutations
until the firewall role is separated from the compatibility hardening role and
the required Flux integration is implemented. The baseline's platform
preflight is now a separate role; SSH and firewall configuration still share
the compatibility `safe_host_hardening` role and its existing approval
controls. The separate `bootstrap.yml` remains
fail-closed because fresh-host provisioning is not part of existing-host
adoption. OIDC publication is not implemented; `oidc_preview` does not
publish. AWS publication is outside site host operations and requires
independent authorization.

This orchestration relies on the boundaries being established by
[issue #11](https://github.com/pale-glyph/lab-ansible/issues/11),
[issue #14](https://github.com/pale-glyph/lab-ansible/issues/14), and
[issue #16](https://github.com/pale-glyph/lab-ansible/issues/16). Until their
required capabilities are available, do not treat a successful individual
operation as whole-host convergence.
