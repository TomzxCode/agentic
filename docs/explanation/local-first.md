# Why Agentic is local-first

Agentic is a single-user, local-first tool.
It runs on your machine, stores its data on your machine, and assumes one person is using it.

## What that means

- The default database and worktrees live under `~/.agentic`.
- Persistence is SQLite through SQLModel, and the schema is created and migrated in place rather than by a migration tool.
- Authentication is opt-in: the default has none and trusts the network; enabling it requires a Google sign-in session or bearer token.
- Integrations are lightweight and metadata-only: GitHub uses `ghx` and Slack uses `slackx` when those CLIs are on your `PATH`.
- Agent runs go through a durable queue, so the API only enqueues and a worker executes.

## Why this design

The problem Agentic solves is scattered context for one person's work.
The threads, issues, and checkouts relevant to a piece of work live in many systems, and re-reading them to resume is slow.
Keeping the data local removes the OAuth flows, webhooks, and continuous two-way sync that a hosted, multi-tenant version would need, and it keeps the tool fast and private.

The cost is explicit. There is no hosted deployment, no shared team workspace, and no continuous sync with external systems; content is pulled on demand or on a refresh schedule.

## What it does not do

- No multi-user access or tenancy isolation; single Google accounts come from an allowlist.
- No OAuth integrations with external systems (sign-in only), no continuous two-way sync, and no outbound webhooks; inbound webhooks are one-way.
- No hosted or cloud deployment.
- No interactive agent permission approval; requests are auto-approved.

## Security consequence

Because authentication is opt-in and off by default, anyone who can reach the port can read and change everything and can trigger agent runs unless Google OAuth sign-in is enabled.
Run Agentic only on a trusted network, over a private VPN such as Tailscale, or with `AGENTIC_AUTH_ENABLED=true`.

## Related

- [How to expose Agentic on your network](../how-to/expose-on-your-network.md) covers the practical setup.
- [How agents are wired](../explanation/how-agents-are-wired.md) explains the queue and worker.
