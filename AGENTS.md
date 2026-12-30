# Repository guidance

This is a public, human-operated repository. Never connect to the VPS, run
discovery against it, or change its services without explicit human approval.
CI is validation-only and must not receive production credentials.
Do not commit secrets, private connection details, kubeconfigs, or discovery
output. Preserve the distinction between existing-host adoption and future
fresh-host provisioning. Review changes and rollback plans on disposable
hosts before any production operation.
