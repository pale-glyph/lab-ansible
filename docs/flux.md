# Flux bootstrap and ownership

Flux bootstrap is planned in [#14](https://github.com/pale-glyph/lab-ansible/issues/14). No playbook installs Flux or reconciles workloads. Review the [identity prerequisites](sops-and-k3s-aws-identity.md) before planning bootstrap.

## Ownership and bootstrap order

| Repository | Responsibility |
| --- | --- |
| `lab-ansible` | Planned human-reviewed issuer migration and public metadata publication, preserving existing workloads; local SOPS conventions and operator runbooks. No AWS trust or unattended host change. |
| `lab-terraform` | Independent HTTPS origin and publisher policy (#47); separately approved KMS key/policy, IAM OIDC provider and tightly scoped role/trust (#37). No K3s workload mutation. |
| `lab-kubernetes` | Approved Flux `kustomize-controller` service-account projection/configuration and workload SOPS decryption. No host configuration or broad AWS role. |

Proposed order, each step separately reviewed and tested. Existing-host
discovery and adoption (#11) remain prerequisites; the supported lifecycle
profile must not be assumed to match the current host. The hosting resources
in `lab-terraform` #47 do not themselves authorize publication or attach the
publisher policy. Coordinate Flux bootstrap in `lab-ansible` #14 and workload
identity consumption in `lab-kubernetes` separately.

1. Agree on the precise issuer, audience, subject, AWS account/role, KMS key,
   independent hosting, recovery owner, and rollback plan. First establish
   local Ansible SOPS with administrator-only temporary AWS sessions.
2. In an isolated K3s environment, verify issuer claims and projected-token
   rotation, publish and validate discovery/JWKS over HTTPS, and validate the
   Flux/AWS SDK credential refresh path.
3. In a non-production AWS account, register the OIDC provider and create the
   least-privilege role and KMS policy. Test allowed role assumption/decryption,
   then denied wrong issuer, audience, subject, KMS key, and unrelated AWS
   actions. Never use production credentials in CI.
4. Exercise key rotation, endpoint outage, role revocation, and recovery.
   Only after maintainer approval, plan any live host and Flux migration as a
   separate change with backup, maintenance window, and rollback steps. Keep
   existing workloads and issuer unchanged until that approval.
