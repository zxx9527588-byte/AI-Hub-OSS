# Public release checklist — v0.18-rc2

- [x] Recover V0.18 archive and verify supplied checksum (previous packaging round).
- [x] Export allowlisted source without private history, operational records, credentials, and real request/response fixtures.
- [x] Add bilingual documentation, contribution guide, security policy, roadmap, test workflow and MIT license.
- [x] Project owner confirms adoption of MIT (2026-12-26).
- [x] Repeat local automated privacy/pattern scan and manual review of credential handling and configuration; harden fresh POSIX data storage and role token validation.
- [x] Repeat both local suites: 156 Python + 14 Node/SQLite shim tests pass.
- [ ] Create a separate public GitHub repository with no private repository history; verify a public checkout and run CI.
- [ ] Enable private vulnerability reporting and publish contact instructions.
- [ ] Independently review source provenance, platform permissions and live deployment before production use.

This experimental source release is not a production deployment, independent security certification or proof of Codex program eligibility. Do not claim live AI integration or adoption without evidence.
