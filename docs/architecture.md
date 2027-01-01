# K3s architecture and release policy

Fresh installation uses playbooks/site.yml. Discovery audits existing profiles. Upgrade requires separate maintenance.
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

Site applies the disposable Linux baseline and optional SSH after preflight.
Use inventories/hosts.yml and separate maintenance plays as described in
[the operator guide](../README.md). Existing clusters require separate review.

This orchestration relies on the boundaries being established by
[issue #11](https://github.com/pale-glyph/lab-ansible/issues/11),
[issue #14](https://github.com/pale-glyph/lab-ansible/issues/14), and
[issue #16](https://github.com/pale-glyph/lab-ansible/issues/16). Until their
required capabilities are available, do not treat a successful individual
operation as whole-host convergence.
