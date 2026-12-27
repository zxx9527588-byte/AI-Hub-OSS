# Local protocol

`Authorization: Bearer TOKEN` is required except for `/health`. JSON requests use content type `application/json`. `POST /tasks` takes `id` (UUID), `agent`, `project`, `instruction`, optional `replay_safe` (false by default). `POST /claim` takes `worker` (unique process identifier) and returns a task with lease or no task. `POST /heartbeat` takes `id`, `worker`, `lease`. `POST /result` adds `state` (`completed` or `blocked`) and nonempty `result`. `POST /cancel` takes `id` and is owner-only.

A fresh claim has a 300-second lease; worker heartbeats run every 45 seconds. Do not reuse an expired lease. Recovered in-flight tasks require human review. The `completed` flag is a report, not proof of independent external execution. The audit table is not immutable. The local broker expires leases when the assigned worker claims again. Cloudflare candidate has different pagination and an expiry cron; its local shim is not a live deployment test.
