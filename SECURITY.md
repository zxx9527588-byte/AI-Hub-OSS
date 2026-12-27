# Security policy

This is an experimental release candidate, not a production service. Do not expose the local HTTP server publicly. Do not include personal data, live credentials, tasks, provider logs or operational records in issues or pull requests.

Before a public release, the maintainer should enable a private vulnerability-reporting channel in the new repository and publish contact instructions. Until then, contact the maintainer privately through an established authorized channel. Do not open a public issue with exploit details or secrets.

Threat model: untrusted task text, stolen role tokens, stale leases, replayed responses, malicious local adapters, false claims of identity or zero cost, and exposure of task/audit data. Use owner-only access to the data directory and backups; fresh POSIX data files are created with restrictive permissions, but pre-existing files and non-POSIX access controls require operator review. Keep tokens per role; rotate compromised tokens out of band; restrict runtime and adapter privileges; back up state; verify external provider authorization separately. No claim of complete security, tamper-proof audits or exactly-once external actions.

If a credential was ever committed, removing a file is not enough: revoke/rotate it and review the affected history. Preserve incident evidence privately. Do not convert the existing private repository to public without a separate full-history review.
