# Verification report — v0.18-rc2, 2026-12-26

This is a separate public-release candidate based on V0.18. The previous packaging round verified the original archive checksum and ran 195 original tests. Private records and project-specific evidence were excluded from the public candidate. RC2 removes the private application draft and hardens new POSIX data directory/database permissions and minimum role-token length, adding two regression tests.

Fresh local run (Python 3.13.5, Node v22.16.0):

- `python -m unittest -q`: 156 passed.
- `cd cloudflare && node --test test.mjs`: 14 passed.
- Total: 170 passed, no failures or skips reported.
- Source/package review checks common credential formats, private contact and repository identifiers, runtime state files, and hard-coded service endpoints. No matching live credentials or private operational identifiers were identified by the limited review. Known examples, synthetic fixtures, public service API endpoint and logical provider names remain.

No provider calls, payment, deployments or remote CI were performed. Tests do not establish live D1, actual model execution, identity, unattended operation, billing, security certification or program eligibility. The local broker remains loopback-only; adapters are not sandboxed. Independent source-provenance and deployment-security review remain outstanding.
