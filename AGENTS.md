# Repository guidance

This is a public, human-operated repository. Never connect to the VPS, run
discovery against it, or change its services without explicit human approval.
CI is validation-only and must not receive production credentials.
Do not commit secrets, private connection details, kubeconfigs, or discovery
output. Preserve the distinction between existing-host adoption and future
fresh-host provisioning. Review changes and rollback plans on disposable
hosts before any production operation.

## Structure and inputs

Use site.yml for ordered convergence, discovery.yml for inspection and backup.yml
for recovery scheduling. Reserve upgrade.yml for reviewed binary replacement.
Keep inspections read-only and avoid per-role wrappers or operation dispatch.


- Keep target selection, operation order and privilege boundaries in
  `playbooks/`. The lab inventory runs on the controller itself. Verify
  `--list-hosts` with synthetic inventory before testing. Coordinate new
  orchestration and inventory interfaces with [#18](https://github.com/pale-glyph/lab-ansible/issues/18).
- Keep packages and accounts in common, access controls in
  ssh, server lifecycle in k3s, backup in k3s_backup and
  metadata inspection in oidc. Keep recovery procedures in
  [backup](docs/backup.md) and [upgrade](docs/upgrade.md).
- Prefix public inputs with the role name. Document types, units and safe
  defaults in defaults/main.yml. Group and then host settings override role
  defaults. Reserve role vars for internal constants such as release pins.
  Extra vars take precedence even over role vars. Validate effective values.
  Use synthetic examples and redact sensitive output, including diffs and errors.

## Implementation and failure handling

- Prefer native idempotent modules, structured ansible_facts and registered
  JSON over parsing terminal text. Use command argv for necessary external
  tools, justify shell use and define accurate changed_when and failed_when.
  Notify handlers only on changes. Validate candidate configs before reload
  and flush handlers before dependent health checks.
- Validate types, ranges, paths and incompatible combinations before writes.
  Check actual release, service state, network ownership, capacity and recovery
  prerequisites as applicable. Stop on missing evidence. Preserve existing
  approval gates pending [#19](https://github.com/pale-glyph/lab-ansible/issues/19).
  Use one operation-level decision and avoid redundant confirmation flags.
- Support check mode for predictable changes. Skip or explicitly reject unsafe
  simulations and document gaps. Only force read-only probes in check mode
  after reviewing side effects. Verify independent access before hardening.
- Define the failure boundary, backup contents, restore order and health
  checks before mutation. Preserve prior state across retries, report partial
  failure and document manual intervention if automated rollback is unsafe.
  Never silently reset a datastore or overwrite an unknown installation.

## Definition of done

- Run [repository validation](README.md#validation-and-pr-trust). Test normal,
  invalid and unsupported inputs, repeat runs, interruption and recovery where
  relevant. Exercise changes twice on disposable targets and verify expected
  second-run changes, service health and rollback. Coordinate disposable
  Debian coverage with [#23](https://github.com/pale-glyph/lab-ansible/issues/23).
- In each implementation PR map every acceptance criterion to working behavior
  and sanitized evidence (environment, commands, results and limitations).
  Identify untested or incomplete items and link follow-up tickets. Keep
  tickets open for missing behavior even when design or scaffolding has merged.
- Update the affected guides in the same PR with prerequisites, usage,
  validation, limitations and recovery. Verify links and commands against
  current entry points. Distinguish local fixtures from integration evidence.
  Require working implementation and meaningful tests for each capability claimed.
