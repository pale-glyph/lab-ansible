# SOPS and K3s-to-AWS workload identity design

**Status: human-operated design; no issuer, host, IAM, or workload changes are approved.**

This design covers two separate uses of SOPS:

1. Human-operated Ansible uses AWS KMS to protect sensitive inventory values
   committed to this public repository.
2. Flux may use short-lived AWS credentials to decrypt Kubernetes configuration
   on the existing, self-managed K3s cluster.

The second use is not equivalent to EKS IRSA. No AWS credentials, K3s issuer
changes, public endpoints, or production resources are created by this document.
Preserve the current K3s issuer and workloads until a reviewed migration is
approved. This work is coordinated with [#1](https://github.com/pale-glyph/lab-ansible/issues/1)
and [#3](https://github.com/pale-glyph/lab-ansible/issues/3).

Inventory decryption is proposed in [#21](https://github.com/pale-glyph/lab-ansible/issues/21). Keep sensitive values outside Git until the loader and handling procedures are reviewed and tested.

## Local Ansible SOPS conventions

- Keep ordinary inventory public and non-sensitive. Put secrets in separate
  SOPS-encrypted YAML files under inventory `group_vars/` or `host_vars/`, with
  filenames ending in `.sops.yaml` or `.sops.yml` (for example,
  `inventories/lab/group_vars/all.sops.yaml`). Encrypt values before adding a
  file to Git. SOPS leaves YAML keys and structure visible, so neither should
  contain secret material.
- A root `.sops.yaml` creation rule should match only those inventory secret
  paths and name the approved AWS KMS key ARN. The ARN and rule are not
  credentials. Do not add a real account/key identifier until the key is
  approved and exists. Use the SOPS editor on the intended encrypted path so
  plaintext is not staged in the repository; verify the resulting file is
  encrypted before committing. Never commit a plaintext draft, decrypted copy,
  editor backup, or local credential.
- For Ansible loading, use the `community.sops.sops` **vars plugin**, not
  `include_vars` on ciphertext and not a lookup whose result is printed. The
  plugin supports SOPS-encrypted files in `group_vars/` and `host_vars/`;
  enabling it and pinning the collection, SOPS CLI, and supported versions
  should be a separate reviewed implementation change. Do not assume the
  current `ansible.cfg` loads SOPS files. Keep host/group matching explicit
  and fail if a matching `.sops.*` file is not encrypted.
- Maintainers authenticate locally with an approved AWS IAM Identity Center
  profile and temporary administrator session (for example,
  `aws sso login --profile lab-sops-admin`, then set `AWS_PROFILE` for the
  local Ansible/SOPS process). No long-lived access key, session token, or
  AWS credential file goes in inventory, shell history, CI, or GitHub. Grant
  only the KMS encrypt/data-key generation permissions needed to write and
  `kms:Decrypt` on the specific key to read; separate key administration from
  ordinary use.
- Treat decrypted variables and Ansible output as secrets. Do not use
  `debug`/`ansible-inventory --list` on secret-bearing inventory, verbose
  logging, public callbacks, or unreviewed `--diff`; use `no_log: true` on
  tasks that handle secret values and avoid including them in failure messages.
  SOPS protects data at rest, not values in the Ansible process or remote host.
  CI must never have the KMS role or credentials.
- Recovery requires an authorized maintainer to regain the temporary KMS
  decrypt role and keep the KMS key enabled. Keep backups encrypted; do not
  delete or disable an old key until all ciphertext and backups have been
  re-encrypted and independently verified with the replacement. For recipient
  changes, update SOPS key metadata and test decryption; for a suspected
  compromise, rotate the SOPS data key and recipients, revoke the compromised
  access, and review Git history and backups. Key deletion or loss of all
  authorized decrypt principals can make committed ciphertext unrecoverable.

### OIDC metadata preview

The K3s role does **not** implement issuer migration. Do not use its normal
install, adoption or upgrade actions to change the issuer.
`playbooks/oidc-publish.yml` currently implements **preview only**. It does
not publish, invalidate caches, restore versions, or verify public HTTPS
content. Do not treat it as completing the federation prerequisites.
An authorized human can use it after issuer migration on a supported cluster,
with local `k3s kubectl` access, a trusted K3s kubeconfig, `ip`, and a
certificate valid for the reviewed, local endpoint (locally assigned RFC1918 address).
The required issuer is `https://oidc.paleglyph.com` and the required JWKS URI is
`https://oidc.paleglyph.com/openid/v1/jwks`. Local API access alone cannot satisfy these checks.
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

## K3s service-account federation evaluation

### Claims and token lifecycle

AWS IAM can federate an OIDC JWT using
`sts:AssumeRoleWithWebIdentity`; it does not require the cluster to be EKS.
However, the token issuer must be registered as an IAM OIDC provider and its
issuer metadata and signing keys must be reachable by AWS over public HTTPS.
This is a prerequisite, not a feature supplied automatically by K3s.

Before any implementation, an authorized operator must privately establish the
existing K3s server's exact service-account issuer from its effective
configuration and verify that a token's `iss` claim matches it exactly. Do not
guess a default, change `--service-account-issuer`, or publish the value from
discovery. The IAM provider URL and discovery document's `issuer` must match
that exact value, including scheme and path. The projected token requested for
AWS must use audience `sts.amazonaws.com`; the role trust must require both:

```text
<issuer-without-https://>:aud = sts.amazonaws.com
<issuer-without-https://>:sub = system:serviceaccount:<namespace>:<service-account>
```

The subject must identify only the dedicated service account used by
`kustomize-controller` (the Flux controller that performs SOPS decryption), not
a namespace wildcard or every service account. A bounded projected
service-account token should be explicitly mounted for that controller with
the STS audience and a reviewed expiration. Kubernetes projected tokens
normally default to a one-hour requested lifetime; kubelet rotates them when
they are older than 80% of their lifetime or 24 hours, whichever comes first.
The consuming application must reread the token file. AWS STS sessions are
separate: `AssumeRoleWithWebIdentity` defaults to one hour, has a 15-minute
minimum, and is capped by the role's configured maximum (up to 12 hours).
Choose and test short values appropriate to Flux reconciliation and SDK
refresh. A bound token's offline validation does not immediately learn that a
Pod or service account was deleted, so role trust revocation and token expiry
must be part of the incident plan.

K3s does not provide the EKS IRSA admission webhook. Flux documents two
workload identity paths that must be checked against the deployed Flux
version:

- **Controller workload identity:** explicitly project the STS-audience token
  into `kustomize-controller` and configure the AWS SDK web-identity settings,
  including `AWS_ROLE_ARN` and `AWS_WEB_IDENTITY_TOKEN_FILE`. An annotation
  alone does not configure this non-EKS path.
- **Object-level workload identity:** Flux 2.6 added this behind the
  `ObjectLevelWorkloadIdentity` feature gate. A `Kustomization` can select a
  same-namespace service account using
  `.spec.decryption.serviceAccountName`; Flux uses its
  `eks.amazonaws.com/role-arn` annotation and requires TokenRequest API access.
  The EKS-named annotation is part of Flux's documented integration; it does
  not mean the K3s cluster has EKS IRSA.

Both require the public issuer setup and AWS trust described here. Confirm the
installed Flux version, feature gate and RBAC, token file/refresh behavior,
and SOPS/KMS operation in isolation before selecting either path. Do not
assume role annotation, TokenRequest support, or credential refresh works on
the current cluster without that verification.

### AWS trust and decryption boundary

Terraform should register only the verified issuer and `sts.amazonaws.com`
client ID, then create a dedicated role whose trust policy constrains both
`aud` and the exact `sub` above. Do not grant the role access to unrelated
AWS services. Its permissions and the KMS key policy should allow only
`kms:Decrypt` on the single approved SOPS key (and any narrowly scoped
supporting read needed by the selected SDK); it must not be a key
administrator. Test access to other keys and AWS actions as explicit denials.
Confirm the SOPS encryption context and KMS policy behavior in the test
environment rather than assuming an encryption-context condition is present.

### Public discovery and JWKS publication

AWS must be able to retrieve the issuer's OpenID configuration at
`<issuer>/.well-known/openid-configuration` and the signing-key set at the
document's `jwks_uri`. Publish only those static public documents from a
dedicated, stable HTTPS origin with a publicly trusted certificate. Do not
proxy the Kubernetes API, expose the API server, expose cluster credentials,
or publish the signing private key. The JWKS contains public keys only.
AWS's OIDC provider URL must use HTTPS and may include the issuer path, but
must not include a port or query string.

Protect publication integrity: restrict write access to the origin and DNS,
require reviewed changes, retain a known-good copy and hashes of the
published documents, and check that the discovery issuer and JWKS match the
approved issuer and public signing keys before publishing. Do not let ordinary
application CI publish or alter trust material. Monitor availability and
unexpected changes. Do not rely on TLS alone to protect the publication
pipeline.

Keep the origin and its DNS/TLS lifecycle independent of AWS credentials and
the K3s API. Establishing and serving the initial discovery/JWKS documents
must not depend on assuming the role those documents enable. This avoids a
bootstrap loop. Hosting the documents on the cluster itself or behind an AWS
role/KMS dependency is not an acceptable initial design.

Key rotation and recovery need a K3s-specific runbook before federation:

1. Back up the current public discovery/JWKS documents and record key IDs;
   never back up or publish signing private keys through the web origin.
2. Test the K3s-supported signer rotation and AWS's JWKS refresh/caching
   behavior in isolation. During a planned transition, publish the old and
   new public keys with an overlap that covers token and relying-party cache
   lifetimes before removing an old key. Do not assume AWS refreshes keys
   immediately.
3. If publication is unavailable, restore the verified public documents from
   the independent backup. If a signing key or issuer is suspected compromised,
   disable the role trust first, then follow the tested K3s rotation/recovery
   procedure and re-enable trust only after validation.
4. Do not change the live issuer or signing keys as part of this design task.
   If safe overlap, recovery, or AWS refresh behavior cannot be demonstrated,
   do not enable federation.

### Required isolated migration and recovery drills

Before a production proposal, use a disposable, representative K3s version and
configuration and a separate test origin. Record results without recording
tokens, kubeconfigs, private keys or live discovery output in Git or CI logs.
AWS role assumption and decryption are deferred until separately approved trust
is deployed; they are not prerequisites for publishing metadata.

1. Privately inventory the effective API server flags, K3s version, issuers,
   API audiences, JWKS URI, signing and verification key configuration, and
   consumers of service-account tokens. Verify flag support for that installed
   version and compare the private API discovery and key IDs with the
   independently trusted cluster. Inspect claims and verify signatures locally
   without printing tokens. Never export signing private keys for publication.
2. Verify an existing API-audience token and its intended RBAC before migration.
   In a maintenance window with a tested backup and console recovery, configure
   the public issuer first for issuance and retain every existing issuer for
   validation, preserving all internal API audiences. Never add
   `sts.amazonaws.com` to API audiences. Verify old and newly issued tokens,
   authentication, RBAC and dependent components. Independently review and
   wait for token expiry and refresh before considering removal of any legacy
   issuer; rollback to the recorded configuration if validation fails.
   The [pinned K3s release](https://github.com/k3s-io/k3s/blob/v1.37.4%2Bk3s1/pkg/daemons/control/server.go)
   supplies both the cluster service issuer and `k3s` as default API
   audiences; do not infer the effective audience set from the discovery
   issuer alone. Verify the installed release and effective settings rather
   than assuming these defaults apply to every host.
3. Use a separate projected, short-lived `sts.amazonaws.com` token and verify
   locally its exact issuer, audience, subject, expiry and signature against
   the cluster's public JWKS. Confirm it is rejected as a Kubernetes API
   credential, and that a token with an unrelated audience is also rejected.
   Exercise token refresh and existing workload behavior without exposing the
   token in command arguments, process listings or logs.
4. On the separate origin, test initial keys-before-discovery publication,
   repeat publication without changes, a failed write, a stale cache and
   restoration of known-good object versions. Fetch both documents over HTTPS
   independently and compare their hashes and issuer/JWKS correspondence with
   the approved private API snapshot. If verification fails, stop and recover;
   never treat a successful upload as proof of public integrity.
5. Test a supported signer transition with old and new public keys overlapping
   for at least the maximum token lifetime and all observed relying-party cache
   and refresh intervals. Measure CloudFront caching and separately validate
   STS refresh once test trust is approved; a CloudFront invalidation cannot
   force STS or other relying parties to refresh. Remove an old key only after
   independent approval and demonstrated compatibility. Alert on unexpected
   key IDs, document hashes, issuer changes, endpoint failures and denied
   federation. For suspected compromise, revoke dependent role trust first;
   restoring an old document does not revoke already issued credentials.

Retain the reviewed configuration and known-good document hashes and S3
version IDs in a protected operator record outside Git. Recovery is an
explicit human operation: restore the verified matching versions, refresh the
authorized CloudFront cache if required, independently verify HTTPS content,
and investigate before re-enabling trust. S3 version retention is not a
substitute for a tested independent backup or a cluster signing-key recovery
plan.

See [Flux bootstrap order](flux.md) for ownership and dependencies.

## Fallback if federation is not viable

For approval only, use SOPS with an `age` recipient for Flux-managed workload
secrets instead of AWS KMS federation. Keep local Ansible inventory SOPS
protected with AWS KMS and IAM Identity Center as above. Inject the age
decryption private key into the Flux controller's Kubernetes Secret through a
human-operated, documented bootstrap channel; never commit it, put it in CI,
or place it in an ordinary Git-managed Secret. Restrict access to that Secret,
document backup and recipient-rotation/recovery, and test that Flux can decrypt
the intended files and not gain AWS permissions. If that operational key
custody is unacceptable, stop for maintainer review rather than silently
adding static AWS access keys.

## Official references

- [Kubernetes service-account token projection and issuer configuration](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [Kubernetes projected-volume token lifetime and rotation](https://kubernetes.io/docs/concepts/storage/projected-volumes/#serviceaccounttoken)
- [K3s server options](https://docs.k3s.io/cli/server)
- [AWS IAM OIDC identity providers](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_create_oidc.html)
- [AWS IAM role trust for OIDC providers](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html)
- [AWS OIDC provider API constraints](https://docs.aws.amazon.com/IAM/latest/APIReference/API_CreateOpenIDConnectProvider.html)
- [AWS STS `AssumeRoleWithWebIdentity`](https://docs.aws.amazon.com/STS/latest/APIReference/API_AssumeRoleWithWebIdentity.html)
- [Flux SOPS decryption](https://fluxcd.io/flux/components/kustomize/kustomizations/#decryption)
- [Flux AWS OIDC federation](https://fluxcd.io/flux/integrations/aws/#with-oidc-federation)
- [Flux object-level workload identity](https://fluxcd.io/flux/integrations/object-identity/)
- [Flux object identity installation and RBAC requirements](https://fluxcd.io/flux/installation/configuration/object-identity/)
- [Flux Kubernetes service-account issuer discovery](https://fluxcd.io/flux/integrations/cross-cloud/#for-clusters-without-a-built-in-public-issuer-url)
- [SOPS documentation](https://getsops.io/docs/)
- [Ansible `community.sops` collection and vars plugin](https://github.com/ansible-collections/community.sops)
