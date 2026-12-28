# Configuration

The backend reads environment variables prefixed with `AGENTIC_`, or the same keys from a `.env` file in the directory you start the server from (the repository root when you use the Makefile).
The Slack credentials keep the names `slackx` uses (`SLACK_TOKEN`, `SLACK_COOKIE`, `SLACK_API_BASE_URL`), so one configuration serves both tools; the `AGENTIC_` spellings are accepted too.

`.env.example` in the repository root lists every key with its default.

## Authentication

Authentication is opt-in.
Set `AGENTIC_AUTH_ENABLED=true` with a Google OAuth 2.0 Web client (`AGENTIC_GOOGLE_CLIENT_ID`, `AGENTIC_GOOGLE_CLIENT_SECRET`), the comma-separated `AGENTIC_AUTH_ALLOWED_EMAILS`, and the client's authorized redirect URI pointing at `/api/auth/callback` (or set `AGENTIC_AUTH_REDIRECT_URL` to the exact URL).
The web UI then shows a sign-in screen and keeps the session in an HttpOnly, SameSite=Lax cookie; sessions are stored as SHA-256 hashes in the database and removed on sign-out or expiry.
Protected routes without a valid session return `401`.
Health, the OAuth endpoints, and inbound webhook hooks (`/api/hooks/...`) stay public.
Set `AGENTIC_AUTH_TOKEN` to a random secret to let the `agentic` CLI, the launcher, and scripts authenticate with `Authorization: Bearer <token>` (`agentic --token` also overrides it per call).
When `AGENTIC_AUTH_ENABLED` is true but a credential is missing, protected routes fail closed with `503` and the sign-in screen lists the missing variables.
Without `AGENTIC_AUTH_ENABLED=true` the server keeps its trusted-network behavior.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTIC_DATA_DIR` | `~/.agentic` | Directory holding the SQLite database. |
| `AGENTIC_DATABASE_URL` | `sqlite:///<data_dir>/agentic.db` | Full database URL. Overrides `AGENTIC_DATA_DIR` when set. |
| `AGENTIC_WORKTREE_ROOT` | `~/.agentic/worktrees` | Where git worktrees are created. |
| `AGENTIC_FS_ROOT` | `~` | Root the repository picker may browse. Use `/` to allow browsing anywhere. |
| `AGENTIC_SDLC_DIR` | `~/.sdlc` | User-global SDLC reviews store the item view reads PR review reports from. |
| `AGENTIC_NOTES_DIR` | `~/notes` | Markdown notes tree holding the colleague-decisions reports the Decisions page reads (`decisions/YYYY/MM/DD.md`). Also read as `NOTES_DIR`. Read-only. |
| `AGENTIC_STATIC_DIR` | `backend/static` | Built SPA for the API to serve. |
| `AGENTIC_CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | CORS origins allowed for the Vite dev server. |
| `AGENTIC_LOG_LEVEL` | `info` | Log verbosity: `debug`, `info`, `warning`, or `error`. `debug` also logs a per-request timing breakdown as separate lines: one `request phase` line per timed step, a `request db` summary, and a `request tools` summary for helper CLI calls. |
| `AGENTIC_LOG_FILE` | `<data_dir>/agentic.log` | Where rendered log lines are appended. `none` or `off` disables the file. |
| `AGENTIC_DEFAULT_HARNESS` | `opencode` | Fallback harness by name, used when no harness is marked default. |
| `AGENTIC_AUTH_ENABLED` | `false` | Require Google OAuth sign-in (session cookie) or a static bearer token on protected routes. |
| `AGENTIC_GOOGLE_CLIENT_ID` | (empty) | Google OAuth 2.0 Web client ID. |
| `AGENTIC_GOOGLE_CLIENT_SECRET` | (empty) | Google OAuth 2.0 Web client secret. |
| `AGENTIC_AUTH_ALLOWED_EMAILS` | (empty) | Comma-separated Google account emails allowed to sign in. |
| `AGENTIC_AUTH_TOKEN` | (empty) | Static bearer token for the CLI, launcher, and scripts (`Authorization: Bearer <token>`). Also read as `AGENTIC_AUTH_API_TOKEN`. |
| `AGENTIC_AUTH_REDIRECT_URL` | (derived) | OAuth callback URL Google redirects to. Empty uses the server's `/api/auth/callback` URL. |
| `AGENTIC_AUTH_SESSION_TTL_DAYS` | `30` | Days a sign-in session remains valid. |
| `AGENTIC_GITHUB_LOGIN` | (empty) | The GitHub login that counts as "you": a merged PR this account authored and a task links is recorded as a change automatically, and the inbox and a repository's pull requests only offer to record a change for the same PRs. Empty auto-detects the authenticated `gh` account. |
| `AGENTIC_GITHUB_HOSTS` | `github.com` | Comma-separated GitHub hostnames, including GitHub Enterprise Server instances. Enterprise hosts use `gh`/`ghx` authentication (`gh auth login --hostname`). |
| `AGENTIC_GITLAB_TOKEN` | (empty) | GitLab API token for issue and merge request reads and writes. Also read as `GITLAB_TOKEN`. |
| `AGENTIC_GITLAB_HOSTS` | `gitlab.com` | Comma-separated GitLab hostnames, including self-hosted instances; a GitLab URL or remote only resolves to the GitLab adapter on these hosts. |
| `AGENTIC_GITEA_TOKEN` | (empty) | Gitea, Forgejo, or Codeberg API token for issue and pull request reads and writes. Also read as `GITEA_TOKEN`. |
| `AGENTIC_GITEA_HOSTS` | `gitea.com,codeberg.org` | Comma-separated Gitea/Forgejo/Codeberg hostnames, including self-hosted instances. |
| `AGENTIC_BITBUCKET_USERNAME` | (empty) | Bitbucket Cloud username for an app password; leave empty for access tokens and Data Center personal access tokens. |
| `AGENTIC_BITBUCKET_TOKEN` | (empty) | Bitbucket access token, app password, or Data Center personal access token. Also read as `BITBUCKET_TOKEN`. |
| `AGENTIC_BITBUCKET_HOSTS` | `bitbucket.org` | Comma-separated Bitbucket hostnames; `bitbucket.org` is Cloud, other listed hosts are Data Center. |
| `AGENTIC_AZURE_DEVOPS_TOKEN` | (empty) | Azure DevOps personal access token for work items and pull requests. Also read as `AZURE_DEVOPS_EXT_PAT` or `AZURE_DEVOPS_TOKEN`. |
| `AGENTIC_AZURE_DEVOPS_HOSTS` | `dev.azure.com` | Comma-separated Azure DevOps hostnames; `*.visualstudio.com` URLs are also recognized. |
| `AGENTIC_JIRA_EMAIL` | (empty) | Jira Cloud account email for an API token; leave empty for Data Center personal access tokens. |
| `AGENTIC_JIRA_TOKEN` | (empty) | Jira Cloud API token or Data Center personal access token. Also read as `JIRA_API_TOKEN` or `JIRA_TOKEN`. |
| `AGENTIC_JIRA_HOSTS` | (empty) | Comma-separated self-hosted Jira hostnames; `*.atlassian.net` Cloud hosts work without listing. |
| `AGENTIC_LINEAR_TOKEN` | (empty) | Linear API key for reading issues by URL. Also read as `LINEAR_API_KEY` or `LINEAR_TOKEN`. |
| `SLACK_TOKEN` | (empty) | Slack token the item view's poke action sends with. Also read as `AGENTIC_SLACK_TOKEN`. A web token (`xoxc-`) needs `SLACK_COOKIE` (the `xoxd-` value); a bot token (`xoxb-`) does not. Empty disables poking. |
| `SLACK_COOKIE` | (empty) | The `xoxd-` cookie that goes with an `xoxc-` web token. Also read as `AGENTIC_SLACK_COOKIE`. |
| `SLACK_BOT_TOKEN` | (empty) | Bot token used to post event notifications as a bot instead of as you. Also read as `AGENTIC_SLACK_BOT_TOKEN`. Falls back to `SLACK_TOKEN` when unset. |
| `SLACK_BOT_COOKIE` | (empty) | Cookie paired with an `xoxc-` bot token. Also read as `AGENTIC_SLACK_BOT_COOKIE`. |
| `SLACK_USER_ID` | (empty) | Default recipient for event notifications (a Slack user id, channel id, or channel name). Also read as `AGENTIC_SLACK_USER_ID` and settable under **Settings → Slack**. |
| `SLACK_EVENTS_USER_ID` | (empty) | Preferred recipient for event notifications; overrides `SLACK_USER_ID`. Also read as `AGENTIC_SLACK_EVENTS_USER_ID`. |
| `SLACK_EVENTS_CHANNEL` | (empty) | Channel recipient for event notifications. Also read as `AGENTIC_SLACK_EVENTS_CHANNEL`. |
| `SLACK_NOTIFY_USER_ID` | (empty) | Recipient used for test notifications. Also read as `AGENTIC_SLACK_NOTIFY_USER_ID`. |
| `SLACK_API_BASE_URL` | `https://slack.com/api` | Slack API base event notifications post to. Also read as `AGENTIC_SLACK_API_BASE_URL`. |
| `AGENTIC_GHX_BACKEND` | `cli` | How the server runs `ghx`: `cli` spawns the binary per call, `rpc` calls its JSON-RPC server (start one with `ghx rpc serve`), using the typed methods for reads and `cli.run` for the rest. Also on **Settings → Local tools**, where a change applies without a restart. |
| `AGENTIC_GHX_RPC_URL` | `http://127.0.0.1:8090` | `ghx rpc serve` base URL when the transport is rpc (the JSON-RPC endpoint is `<url>/rpc`). Also on **Settings → Local tools**. |
| `AGENTIC_GHX_RPC_TOKEN` | (empty) | Bearer token sent to the `ghx rpc serve` server. Only needed when it is bound beyond loopback. Also on **Settings → Local tools**. |
| `AGENTIC_SLACKX_BACKEND` | `cli` | How the server runs `slackx`: `cli` spawns the binary per call, `rpc` calls its JSON-RPC server (start one with `slackx rpc serve`), using the typed methods for reads and `cli.run` for the rest. Also on **Settings → Local tools**, where a change applies without a restart. |
| `AGENTIC_SLACKX_RPC_URL` | `http://127.0.0.1:8280` | `slackx rpc serve` base URL when the transport is rpc (the JSON-RPC endpoint is `<url>/rpc`). Also on **Settings → Local tools**. |
| `AGENTIC_SLACKX_RPC_TOKEN` | (empty) | Bearer token sent to the `slackx rpc serve` server. Only needed when it is bound beyond loopback. Also on **Settings → Local tools**. |
| `AGENTIC_RPC_TOKEN` | (empty) | Bearer token required by this server's own JSON-RPC endpoint (`POST /rpc`) when it is bound beyond loopback. Clients send it as `Authorization: Bearer <token>`. |
| `AGENTIC_RPC_ALLOW_EXEC` | `true` | Allow the `cli.run` JSON-RPC method, which runs the `agentic` CLI on the server. |
| `AGENTIC_MANAGED_TOOLS` | `false` | Start both ghx and slackx in serve mode alongside the server even when neither transport is `managed`. A transport explicitly set to `rpc` is not taken over. |
| `AGENTIC_AUTO_APPROVE_PERMISSIONS` | `true` | Auto-approve ACP permission requests. |
| `AGENTIC_WARM_HARNESS_SESSION` | `true` | Hold an ACP session open for the default harness from API startup, so the task view lists its model choices without spawning it. The session is recorded per harness and resumed on the next start, not opened again. Runs still spawn their own session. |
| `AGENTIC_QUEUE_URL` | `sqlite:///<data_dir>/queue.db` | Agent-run queue. Use a `redis://` or `postgres://` URL to share the queue across machines. |
| `AGENTIC_WORKER_CONCURRENCY` | `4` | Agent runs a worker processes concurrently. |
| `AGENTIC_WORKER_SWEEP` | `60` | Seconds between sweeps for stuck jobs left by a dead worker. |
| `AGENTIC_JOB_TIMEOUT` | `0` | Per-run job timeout in seconds. `0` disables it. |
| `AGENTIC_JOB_HEARTBEAT` | `120` | Seconds a job may go untouched before a sweep retries it. |
| `AGENTIC_JOB_RETRIES` | `1` | Times a run is retried after a failure or a dead worker. |
| `AGENTIC_OPENCHAMBER_URL` | (unset) | Base URL for **Open in OpenChamber** links. |
| `AGENTIC_OPENCHAMBER_SESSION_PATH` | `/?session={session}` | Path appended to the OpenChamber base. |
| `AGENTIC_TERMINAL_URL_TEMPLATE` | (unset) | URL template for **Open in terminal** links. |
| `AGENTIC_EDITOR_URL_TEMPLATE` | (unset) | URL template for the worktree **Open in editor** button. |
| `AGENTIC_GHX_URL` | (unset) | Base URL of the ghx web UI (`ghx serve`, default port 8080). When set, GitHub items link into it. A `managed` transport supplies it, since the server runs the UI itself (on a free port; it listens on all interfaces). |
| `AGENTIC_SLACKX_URL` | (unset) | Base URL of the slackx web UI (`slackx serve`, default port 8280). When set, Slack items link into it. A `managed` transport supplies it, since the server runs the UI itself (on a free port; it listens on all interfaces). |
| `AGENTIC_SLACK_REFRESH_POLICY` | (empty) | When to re-fetch Slack threads, for example `1d=1h,7d=6h,30d=1d,*=7d`. Empty disables it. |
| `AGENTIC_GITHUB_REFRESH_POLICY` | (empty) | When to re-fetch GitHub issues and pull requests, in the same format. Empty disables it. |
| `AGENTIC_GITLAB_REFRESH_POLICY` | (empty) | When to re-fetch GitLab issues and merge requests, in the same format. Empty disables it. |
| `AGENTIC_GITEA_REFRESH_POLICY` | (empty) | When to re-fetch Gitea, Forgejo, and Codeberg issues and pull requests, in the same format. Empty disables it. |
| `AGENTIC_BITBUCKET_REFRESH_POLICY` | (empty) | When to re-fetch Bitbucket issues and pull requests, in the same format. Empty disables it. |
| `AGENTIC_AZURE_DEVOPS_REFRESH_POLICY` | (empty) | When to re-fetch Azure DevOps work items and pull requests, in the same format. Empty disables it. |
| `AGENTIC_JIRA_REFRESH_POLICY` | (empty) | When to re-fetch Jira issues, in the same format. Empty disables it. |
| `AGENTIC_LINEAR_REFRESH_POLICY` | (empty) | When to re-fetch Linear issues, in the same format. Empty disables it. |
| `AGENTIC_ITEM_REFRESH_TICK` | `300` | Seconds between checks for items that are due. `0` disables the loop. |
| `AGENTIC_GHX_CACHE_REFRESH_INTERVAL` | `15m` | How often the background ghx cache pass runs, as a duration such as `15m`. Empty disables the pass, and pages then read whatever the cache already holds. |
| `AGENTIC_GHX_CACHE_TICK` | `60` | Seconds between checks for whether the ghx cache pass is due. `0` disables the loop. |
| `AGENTIC_REVIEW_SCAN_DEFAULT` | `include` | What a repository with no review-scan policy of its own does: `include` (scan every repository except the excluded ones) or `exclude` (scan only the repositories marked include). |
| `AGENTIC_REVIEW_SCAN_LIMIT` | `100` | How many results each of the review scan's two searches returns. |
| `AGENTIC_REVIEW_SCAN_EXCLUDE_AUTHORS` | `dependabot[bot]` | Comma-separated logins the review scan leaves out of its results. |
| `AGENTIC_REVIEW_SLO` | (empty) | How long a pull request may await your review before the inbox flags it and the review queue highlights it. A duration such as `8h` or `1d`; empty disables it. Measured from when the pull request was last marked ready for review, falling back to when the scan first saw it waiting when the timeline has no such event. |
| `AGENTIC_REVIEW_NUDGE_SLO` | (empty) | How long a pull request of yours may wait without any review from anyone before the inbox offers to poke its reviewers on Slack. A duration such as `1h30m` or `1d`; empty disables it. Measured from when the pull request was opened. |
| `AGENTIC_REVIEW_AUTO_POKE` | (empty) | Absolute ages at which to DM the requested reviewers of your unreviewed pull requests automatically, such as `24h,26h,28h`. A `+` repeats on the SLO's clock; `+~` repeats after each poke; `now+` starts immediately and `next+` skips the immediate round. Empty disables it. |
| `AGENTIC_REVIEW_AUTO_POKE_MESSAGE` | (empty) | The auto-poke DM text. Variables: `{link}`, `{url}`, `{title}`, `{slo}` (the triggering age), and `{elapsed}` (the pull request's age since opened or last ready for review). Empty uses the default wave message. |
| `AGENTIC_REVIEW_POKE_MESSAGE` | (empty) | The manual poke DM text, with the same variables. `{slo}` is the review nudge SLO. Empty uses the default wave message. |
| `AGENTIC_REVIEW_AUTO_POKE_TICK` | `60` | Seconds between checks for a due auto-poke round. `0` disables the loop. |
| `AGENTIC_SCHEDULED_TASK_TICK` | `30` | Seconds between checks for scheduled shell tasks that are due. `0` disables the loop. |
| `AGENTIC_SCHEDULED_TASK_TIMEOUT` | `3600` | Seconds a scheduled shell task may run before it is stopped and marked failed. |

Template placeholders:

| Setting | Placeholders |
| --- | --- |
| `AGENTIC_OPENCHAMBER_SESSION_PATH` | `{session}` |
| `AGENTIC_TERMINAL_URL_TEMPLATE` | `{session}`, `{cwd}`, `{harness}` |
| `AGENTIC_EDITOR_URL_TEMPLATE` | `{path}` |
| A harness resume command template | `{session}`, `{cwd}`, `{harness}` |

## Settings overrides

The session-link settings (OpenChamber URL and path, terminal URL template, and editor URL template) can also be set on the **Settings** page.
The ghx and slackx settings are under **Settings → Local tools**: the web UI base URLs, and how the server runs each tool (`cli` spawns the binary per call, `rpc` asks the tool's JSON-RPC server instead, started with `ghx rpc serve` or `slackx rpc serve`; reads go through the server's typed methods, so they answer in-process instead of spawning a child per call).
`managed` starts the tool's serve process from this server instead, so its web UI URL is shown as a link to open rather than as a field, and it fills in that tool's web UI URL for item links.
The process binds on all interfaces, listens on a free port, and requires a token this server generates (the binaries refuse a non-loopback bind without one); a process that exits while starting is retried on another port.
The web UIs have no login, so anyone who can reach this machine can read what the tool has cached.
That process's stdout and stderr are reprinted on the console running the server (for example the `make run-dev` terminal), one line at a time prefixed with the tool's name (`[ghx] `, `[slackx] `), so its lines stay distinguishable from the server's own logs.
The transport is read per call, so a change there applies without a restart, also for the worker that runs agents.
A stored override wins over the matching environment variable.
On the managed transport, the effective web UI URL keeps the configured host but takes the port the serve process bound, so item links follow a free port instead of a stale configured one.

The GitHub login is editable under **Settings → GitHub**; leave it blank to fall back to the authenticated `gh` account.

The refresh policies are editable under **Settings → Slack** (the Slack threads policy), **Settings → GitHub** (the GitHub issues/PRs policy), and **Settings → Issue providers** (the GitLab, Gitea, and Linear policies). The provider tokens and host lists are also editable under **Settings → Issue providers**; a blank field removes the override so the environment value or default host applies.

The GitHub cache refresh is the one background job that runs `ghx cache`, editable under **Settings → GitHub** as `ghx_cache_refresh_interval` (a duration such as `15m`; blank disables it), or through `AGENTIC_GHX_CACHE_REFRESH_INTERVAL`.
No page, endpoint, or CLI command refreshes a repository's cache: the pages read what that job last wrote.
The job uses a delta fetch for a repository whose cache is warm and a full history walk for one ghx has never completed, which is why it runs off the request path.
After a pass that refreshed a repository, the job runs the review scan, so the review queue's stored set follows the same cadence.

The review scan's SLOs are editable under **Settings → Review requests**: the review SLO (`review_slo`) and the review nudge SLO (`review_nudge_slo`).
The review auto-poke schedule (`review_auto_poke`) sits beside them: comma-separated absolute ages at which the requested reviewers of the user's unreviewed pull requests are DMed automatically, such as `24h,26h,28h`.
A repeat without `~` stays on the SLO's clock (`24h+1h`); `+~` waits that interval after each poke (`24h+~1h`). `now+` starts immediately, `next+` skips the immediate round, and the SLO's start time is the pull request's opening or last ready-for-review time.
The auto-poke message (`review_auto_poke_message`) accepts `{link}`, `{url}`, `{title}`, `{slo}`, and `{elapsed}`; blank uses the default wave message.
The manual poke message (`review_poke_message`) uses the same variables, with the review nudge SLO as `{slo}`.
Its background tick is `AGENTIC_REVIEW_AUTO_POKE_TICK` (60 seconds by default; 0 disables the loop).
Which repositories it considers is set under **Settings → GitHub**: `review_scan_default`, and a per-repository `review_scan` choice.
The scan covers reviews requested from a team you belong to through ghx's `@me` expansion, which reads the team memberships `ghx cache` records.
Each registered repository can also be set to include or exclude on its own.
See [How to read the review queue](../how-to/review-pull-requests.md).

**Agent prompts** are editable under **Settings → Agent prompts**.
Each prompt appears as a button in the agent panel when a task has exactly one associated issue or pull request of the prompt's kind, and clicking it starts a run with the prompt's variables resolved.
Variables come from the task (`{task_id}`, `{title}`, `{description}`, `{status}`, `{priority}`, `{deadline}`, `{tags}`, `{task_url}`, `{people}`, `{requested_by}`, `{repositories}`, `{worktree}`) and from the associated GitHub item (`{owner}`, `{repository}`, `{number}`, `{item_url}`, `{item_title}`, `{item_author}`, `{item_state}`).
The panel lists every variable and inserts it at the cursor.
When a task links several items, each gets a short id and the item fields become `{li.a.item_url}`, `{li.a.number}`, and so on; `{li.a}` alone is `owner/repository#number`.
Submitting a message also attaches a context block naming the task and the linked items the current view is about (the issue in the issue view, the pull requests in the PR view); a command (a message starting with `$` or `/`) is left as-is.
Two prompts are seeded by default: **Review PR** (`$review-pr-full {number} {owner}/{repository}`) and **Triage issue** (`$triage-issue {number} {owner}/{repository}`).
There is no environment variable for these; they live only in the settings store.

**Task statuses** are editable under **Settings → Task statuses**.
The ordered list, its labels, emoji, and closed flags live in the `task_statuses` key of the settings store; there is no environment variable for them.
Done and Archived are required, and a status still used by a task cannot be removed.

**Diagnostics** under **Settings → Diagnostics** lists the external commands the app runs: the server's Python interpreter, `git`, `ghx`, `gh`, `slackx`, and every configured harness.
For each one it shows whether the command is on `PATH`, where it resolved, and the version it reports.
Below those it dumps the two local caches: the repositories `ghx` has cached (issue and pull-request counts, cache age, whether each is stale, and the cache hit rate per retrieval operation) and `slackx`'s cache database (the workspace it belongs to, its file path, and the entity counts with when each was last updated).
The section is read-only and probes on demand, when you open it or press **Recheck**.

## Refresh policy format

A refresh policy is a comma-separated list of `age=interval` bands, with an optional `*` fallback, for example:

```text
1d=1h,7d=6h,30d=1d,*=7d
```

Omit the `*` band, or write `*=never`, to stop refreshing once an item outgrows the last band.
An empty policy disables that source.
An item's age is its upstream creation time when known, and otherwise the time it was recorded.

## Related

- [How to configure session links](../how-to/configure-session-links.md)
- [How to refresh items on a schedule](../how-to/refresh-items.md)
