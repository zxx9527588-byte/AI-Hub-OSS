# AI-Hub

An experimental open-source multi-agent communication and task orchestration toolkit.

[简体中文](README.zh-CN.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md)

**Status:** public-release candidate v0.18-rc2 derived from V0.18. Local transport and offline verification are implemented; provider identities, production deployment and unattended multi-provider operation are not independently verified. The default worker deliberately returns `blocked`, not a fabricated model result. This project is independent of the named AI providers and is not endorsed by them.

## Why AI-Hub?

A supervisor can enqueue a task for a named agent, a worker can claim it with a time-limited lease, and the supervisor can review the result and audit trail. The toolkit separates transport evidence from provider identity, billing and actual autonomous execution.

| Module | Purpose |
|---|---|
| `hub.py` / `client.py` / `worker.py` | Local HTTP/SQLite broker, client and opt-in adapter interface |
| `handshake.py`, `repo_handshake.py`, `parallel_handshake.py` | Synthetic transport challenge and repository-content verification |
| `replay_ledger.py`, `inbox_discovery.py` | Replay ledger and read-only inbox evidence classification |
| `three_ai_evidence.py`, `grok_probe.py` | Offline synthetic multi-agent response validators |
| `gemini_adapter.py`, `gemini_preflight.py` | Optional, restricted one-attempt synthetic Gemini adapter; operator attestation required |
| `backup.py` | Local SQLite backup and restore helper |
| `cloudflare/` | Experimental Worker/D1 candidate; only tested with a local SQLite shim |

## Architecture

```text
Supervisor (owner / chatgpt)
           | enqueue / review
           v
 Local broker + SQLite + audit
           ^ claim / heartbeat / result
           |
 Workers (muse, gemini, grok, claude)
           | optional, operator-approved adapter
           v
 External service (not enabled by default)
```

Agent names are logical roles, not authenticated third-party model identities. Claude is a planned integration; no real provider is required to use the local demo.

## Quick start (no API key, no billing, no provider calls)

Python 3.10+; standard library only. From the repository root:

```sh
python hub.py init
python hub.py serve
```

Use two additional local terminals. Each reads only the corresponding freshly generated local token into its process environment (POSIX shell example). Do not share `private_data/` or print tokens.

Supervisor terminal:

```sh
export AI_HUB_TOKEN="$(python -c 'import json; print(json.load(open("private_data/tokens.json"))["chatgpt"])')"
python client.py enqueue --agent muse --project AI-Hub --text 'Synthetic local transport check'
```

Worker terminal:

```sh
export AI_HUB_TOKEN="$(python -c 'import json; print(json.load(open("private_data/tokens.json"))["muse"])')"
python worker.py --once
```

Supervisor terminal: `python client.py tasks` and `python client.py audit`. Expect a `blocked` result with a DEMO ONLY message. The local server binds to loopback. Do not expose it to the public internet. The example uses a fresh local data directory; back up existing state before migrations. Fresh POSIX storage uses owner-only permissions; check permissions on pre-existing directories, files and backups. On other systems use equivalent access controls.

## Test

```sh
python -m unittest -q
cd cloudflare
node --test test.mjs
```

Node 22 with `node:sqlite` is required for the second suite. Tests use loopback, mocks and a local D1-shaped SQLite shim, not live Cloudflare or external AI calls. See `TEST_REPORT.md` for verified counts.

## Safety and limitations

- Separate bearer tokens per logical role. Owner controls cancellation; supervisors can enqueue and inspect; workers claim their own tasks.
- Expired leases block by default. Explicit replay-safe tasks can be requeued up to a bounded attempt count; use only for tasks without side effects. Leases cannot cancel actions already performed in external systems.
- The local broker has no production-grade tenant isolation, rate limits, or hardened public HTTP server. The Worker candidate needs independent runtime and deployment review.
- Adapters are trusted local Python code, not sandboxed. Task text must never choose a module or authorize a payment, arbitrary command or scope change. The default adapter performs no provider call.
- The optional Gemini adapter accepts synthetic nonce tasks only; operator attestations do not independently prove free usage. No paid fallback or automatic provider retry. Do not enable it until account eligibility, authorization and cost controls are verified.
- Git blob/nonce checks validate content binding, not provider identity, scheduler execution, billing or external actions. A self-reported result is not independent evidence.

## API summary

| Route | Role |
|---|---|
| GET `/health` | Liveness |
| GET `/tasks` | Supervisor: all; worker: own |
| GET `/audit` | Owner / supervisor |
| POST `/tasks` | Owner / supervisor |
| POST `/claim`, `/heartbeat`, `/result` | Assigned worker with lease controls |
| POST `/cancel` | Owner |

Use a stable UUID when enqueuing; duplicate IDs cannot change task content. See `docs/PROTOCOL.md`.

## License

Licensed under the MIT License. No private operational records or existing repository history are included. See `LICENSE` and `RELEASE_CHECKLIST.md`.
