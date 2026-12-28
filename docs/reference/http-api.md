# HTTP API

The backend serves a JSON HTTP API under `/api`.
The web app and the `agentic` CLI both drive it.
Authentication is opt-in: with `AGENTIC_AUTH_ENABLED=true`, requests need a signed-in session cookie or a bearer token, except health, the auth endpoints, and inbound webhook hooks. Otherwise expose it only on a trusted network.

## Auth

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/auth/status` | Whether auth is enabled/configured and whether this request is authenticated. |
| `GET` | `/api/auth/login` | Start Google OAuth sign-in (`?next=/path` returns there afterward). |
| `GET` | `/api/auth/callback` | Google OAuth redirect target; creates the session cookie. |
| `POST` | `/api/auth/logout` | Revoke the current session and clear its cookie. |

## Health

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check with the service name and status. |

## Tasks

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/tasks` | List tasks. Accepts `status` (a configured status value), `project_id`, `tag` (repeatable, AND), and `q`. |
| `GET` | `/api/tasks/deadlines` | Tasks with a deadline, overdue first, within a window. |
| `POST` | `/api/tasks` | Create a task. `project_id` is required; tasks always belong to a project. |
| `POST` | `/api/tasks/bulk` | Update several tasks at once (status, priority, project, tags). |
| `DELETE` | `/api/tasks/bulk` | Delete several tasks at once, by `ids`. |
| `GET` / `PATCH` / `DELETE` | `/api/tasks/{id}` | Read, update, and delete a task. |
| `POST` | `/api/tasks/{id}/items` | Associate an item, by `item_id` or URL. |
| `DELETE` | `/api/tasks/{id}/items/{item_id}` | Remove an association. |
| `GET` | `/api/tasks/{id}/timeline` | The task's timeline events. |
| `GET` / `POST` | `/api/tasks/{id}/dependencies` | List and add task links. `POST` takes `related_id` and a `relation` of `before`, `after`, `related`, `parent`, or `child`; a `related` link is symmetric and unconstrained by the dependency cycle check, and `parent`/`child` links form a separate acyclic hierarchy. The read returns `before`, `after`, `related`, `parents`, and `children`. |
| `DELETE` | `/api/tasks/{id}/dependencies/{related_id}` | Remove a link. Pass `?relation=before\|after\|related\|parent\|child` to remove one kind when the pair carries several; without it the first link found is removed. |

`POST` and `PATCH` accept `waiting_on_person_id`, `follow_up_at`, and `snoozed_until`; a waiting task is marked `blocked_on_human`, and a task with an active snooze or wait is parked off the stack until the date passes.
Every task belongs to one project: `POST /api/tasks` requires `project_id`, and `PATCH /api/tasks/{id}` refuses `project_id: null`.
A task in a project keeps `harness_id` and `model` null unless the request names them; a later change to the project's defaults updates what the task resolves to without editing the task.
A task in a project uses that project's `task_statuses` list for its status keys, labels, closed-state rules, default status, and validation; tasks outside a project follow the app-level `task_statuses` setting.
Moving a task (through `PATCH` or `POST /api/tasks/bulk`) to a project whose statuses do not include its current status moves it to that project's first in-flight status.
The task representation returns those fields plus `waiting_on_name`, `project_id`, `project_name`, `effective_harness_id`, and `effective_model`.
`effective_harness_id` and `effective_model` are the executor and model the task actually uses after project inheritance and fallback to the app defaults.
A `PATCH` with `harness_id` or `model` set to `null` clears the task override when it is in a project.

The task detail (`GET /api/tasks/{id}`) also returns `checklist`, a list of the task's checklist items.

## Task views

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/task-views` | List saved task views alphabetically by name, and create one. |
| `GET` / `PATCH` / `DELETE` | `/api/task-views/{id}` | Read, update, or delete a saved task view. |

A view has a unique case-insensitive `name` and a `config` object with `filters` (`search`, `tags`, `people`, `statuses`, `priorities`, `repositories`, `projects`, `harnesses`, `models`, `requesters`, `deadlines`, `states`), `group_by`, `sub_group_by`, `sort_by`, `sort_dir`, `columns` (`[{"id": ..., "visible": ...}]`), and `deadline_window` (1-365 days, default 7).
Names are trimmed and must be non-empty; a duplicate name answers 409. Creating without a config uses the defaults (`sort_by: updated`, `sort_dir: desc`, `deadline_window: 7`). An invalid enum or window answers 422.

## Checklists

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/checklist-templates` | List and create checklist templates. |
| `PATCH` / `DELETE` | `/api/checklist-templates/{id}` | Update or delete a template. Deleting a template also removes the items it put on tasks. |
| `POST` | `/api/checklist-templates/{id}/apply` | Add the template's missing items to every task that currently matches it. |
| `POST` | `/api/tasks/{id}/checklist` | Add a manual item. |
| `POST` | `/api/tasks/{id}/checklist/apply` | Add missing items from templates already applied to the task. |
| `POST` | `/api/tasks/{id}/checklist/reorder` | Apply a new display order; the body is `{"item_ids": [...]}` in the wanted order. Listed items get positions `0..n-1`, unlisted ones keep their relative order after them, and ids from another task are ignored. |
| `PATCH` / `DELETE` | `/api/tasks/{id}/checklist/{item_id}` | Check or uncheck, rename, or remove an item. |
| `POST` | `/api/tasks/{id}/checklist/{item_id}/convert` | Turn an item into a child task. The item stays, open, and carries `converted_task_id`, `converted_task_title`, and `converted_task_status`; the new task inherits the parent's harness and repositories. Moving that task to `done` also marks the item done. |

A template has a `name`, an optional `description`, a list of `rules`, and a list of `items`.
Every rule must match for the template to apply.
A rule is `{"field": ..., "op": ..., "values": [...]}`.

- Fields: `status`, `priority`, `waiting_on`, `tags`, `people`, `requested_by`, `repositories`, `before`, `after`, `related`, `parents`, `children`.
- Operators: `is_any` / `is_not_any` for `status` and `priority`; `has_any` / `has_all` / `has_none` for the list fields; `is_set` / `is_not_set` for `waiting_on`.
- `before` means the task has a prerequisite task in `values`; `after` means it has a following task in `values`; `related` means a related task in `values`.

The first time a task matches, the template's items are copied onto it and recorded, so editing the task later does not duplicate them.
Each item in the task detail carries `applicable`, which is false when its template no longer matches the task; the item stays but the UI disables it.
A manual item has no template and always applies.


## Events

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/events` | Every task's timeline as one stream, newest first, with each event's task title and status. Accepts `task_id`, `type`, `actor`, `client`, `q`, `limit` (1-500, default 50), and the `before` / `before_id` cursor for older pages. |
| `POST` | `/api/events/{id}/slack` | Send one event to Slack. `/send` and `/send-to-slack` are aliases. The recipient comes from the body (`user_id`, `channel`, `recipient`, or `login`) or the `user_id` / `channel` query, then from the configured event recipient. |
| `POST` | `/api/events/slack` | Send several recent events to Slack: the `event_ids` in the body, a task's latest 50 with `task_id`, or the latest 50 overall. `/send` and `/send-to-slack` are aliases. |

## Worktrees, sessions, and runs

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/tasks/{id}/worktrees` | List and create worktrees. |
| `DELETE` | `/api/tasks/{id}/worktrees/{worktree_id}` | Remove a worktree. |
| `GET` / `POST` | `/api/tasks/{id}/sessions` | List and record agent sessions. |
| `GET` / `PATCH` / `DELETE` | `/api/tasks/{id}/sessions/{session_id}` | Read, update, and remove one recorded session. |
| `GET` | `/api/sessions/{session_id}` | The tasks an agent session is recorded against, each with its session row and task. An unrecorded session answers `[]`. |
| `GET` / `POST` | `/api/tasks/{id}/runs` | List runs and enqueue a run (a `model` in the body overrides the harness's model for that run). |
| `POST` | `/api/tasks/{id}/context/refresh` | Enqueue a context-refresh run. |
| `GET` | `/api/tasks/{id}/context` | Read the task's summary and checklist. |
| `POST` | `/api/tasks/{id}/summary/refresh` | Enqueue a summary-refresh run. |
| `GET` | `/api/runs/{id}` | One run. |
| `GET` | `/api/runs/{id}/events` | The run's recorded events. |
| `POST` | `/api/runs/{id}/cancel` | Cancel a run. |
| `GET` | `/api/runs/{id}/stream` | Server-sent events for the agent transcript. |
| `GET` | `/api/tasks/{id}/stream` | Server-sent events for task changes. |

## Stack

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/stack` | List the focus queue and push a task onto it. A parked task is absent until its date passes; pushing it clears its snooze and wait. |
| `GET` | `/api/stack/stream` | Server-sent events carrying the whole stack, sent on connect, on every write, and when a parked task's date passes. The tray follows this instead of polling. |
| `GET` | `/api/stack/history` | Soft-deleted entries, excluding those parked by a deferral. |
| `GET` | `/api/stack/current` | The current task. |
| `POST` | `/api/stack/pop` | Complete the current task and promote the next. |
| `POST` | `/api/stack/reorder` | Move an entry. |
| `POST` | `/api/stack/{id}/promote` | Make an entry current. |
| `PATCH` / `DELETE` | `/api/stack/{id}` | Edit the task or remove the entry. |

## Items, repositories, and people

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/items` | List and create source items. A create takes `url`, `path`, or `content`; a filesystem path is stored as source `file` with kind `file` or `directory`. |
| `POST` | `/api/items/refresh-due` | Run one refresh pass immediately. |
| `POST` | `/api/items/refresh-source/{source}` | Re-fetch every item of one source now, ignoring the refresh policy. |
| `GET` / `PATCH` / `DELETE` | `/api/items/{id}` | Read, update, and delete an item. A Slack thread is marked done with `{"done": true}` and reopened with `{"done": false}`; `new_since_done` on the read says a message arrived after the decision. |
| `POST` | `/api/items/{id}/refresh` | Refresh one item now. A path is re-statted and its content is never stored. |
| `GET` | `/api/items/{id}/path` | Read a path item's current file preview or directory listing. The read does not write the content back to the item. |
| `GET` | `/api/items/{id}/reviews` | List the review reports a pull request item has on disk. |
| `GET` | `/api/items/{id}/reviews/{name}` | Read one review report. |
| `GET` | `/api/items/{id}/reviewers` | The PR's reviewers and pending review requests, one row each, read live from GitHub through `ghx`, plus `next_poke_at` when the review auto-poke schedule has a next round. |
| `POST` | `/api/items/{id}/poke` | Send a reviewer a Slack DM asking for their review. The body is `{"login": "<github login>"}`. |
| `GET` / `POST` | `/api/repositories` | List and create registered repositories. The listing re-reads each checkout's `origin` and adopts a changed remote and derived name. |
| `POST` | `/api/repositories/bulk` | Add several repositories at once. |
| `GET` / `PATCH` / `DELETE` | `/api/repositories/{id}` | Read, update (its review-scan policy), and remove a repository. |
| `GET` / `POST` | `/api/projects` | List projects with their task counts, and create a project. A project takes an optional `harness_id` default executor, `model` default model, `repository_ids` list of repositories it is associated to, and `task_statuses` list (omitted starts from the app's current statuses; a JSON string is also accepted). |
| `GET` / `PATCH` / `DELETE` | `/api/projects/{id}` | Read, update, or delete a project. Patching `harness_id` or `model` to `null` clears that default. `repository_ids` replaces the project's repositories (an empty list clears them, `null` leaves them unchanged). `task_statuses` replaces the project's statuses; a status still used by a task in the project is refused with 422. Deleting a project with tasks is refused with 409. |
| `GET` / `POST` | `/api/people` | List and create people. |
| `GET` / `PATCH` / `DELETE` | `/api/people/{id}` | Read, update, and remove a person. |
| `POST` | `/api/people/{id}/merge` | Merge one person into another. |
| `POST` | `/api/people/{id}/notes` | Add a timestamped note to a person. |
| `PATCH` / `DELETE` | `/api/people/{id}/notes/{note_id}` | Edit or remove a person's note. |
| `POST` | `/api/tasks/{id}/people` | Link a person involved in a task. |
| `DELETE` | `/api/tasks/{id}/people/{person_id}` | Unlink a person from a task. |
| `POST` | `/api/tasks/{id}/requesters` | Link a person who requested a task. |
| `DELETE` | `/api/tasks/{id}/requesters/{person_id}` | Unlink a requester from a task. |
| `POST` | `/api/items/{id}/people` | Link a person on an item. |
| `DELETE` | `/api/items/{id}/people/{person_id}` | Unlink a person from an item. |
| `GET` | `/api/tags` | Tags in use, with counts. |

## Issue and PR providers

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/providers` | The configured issue/PR providers (GitHub, GitLab, Gitea, Bitbucket, Azure DevOps, Jira, Linear), each one's capabilities, and configured hostnames. |
| `GET` | `/api/providers/item?url=` | Fetch one issue or pull request from any supported provider URL. |
| `GET` | `/api/providers/issues` | List a repository's issues, by `repository_id` or by `provider`, `owner`, and `repo` (optional `host`), with `state` and `limit`. |
| `POST` | `/api/providers/issues` | Create an issue in a repository's provider from a title and body. |
| `GET` | `/api/providers/repository` | List every issue and pull request of a repository, all states by default, syncing the state fields back onto stored items. |
| `POST` | `/api/providers/pull/comment` | Leave a top-level comment on a pull request from any provider that supports comments. |

The legacy `/api/github/issue`, `/api/github/issues`, `/api/github/repository`, and `/api/github/pull/comment` routes accept the same URLs and repositories; a registered repository's remote selects its provider. Jira and Linear issues are addressed by URL and have no repository listing, issue creation, or pull requests; Bitbucket Data Center has pull requests only.

## Review queue

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/reviews` | Every pull request with review reports in the store, with its review-step state and, for a row past the review SLO, `slo_wait_seconds` and `slo_seconds` (`?refresh=true` re-reads each PR's GitHub fields). |
| `GET` | `/api/reviews/task/{task_id}` | The same rows, scoped to the pull requests a task is linked to. |
| `GET` | `/api/reviews/findings/{number}` | The must/should/may findings the review skills recorded, by `repository` (`owner/name`). |
| `POST` | `/api/reviews/findings/{number}/decisions` | Record the reviewer's `include`/`skip` decision on each named finding in its skill's state file; returns the updated findings. |
| `POST` | `/api/reviews/{number}/approve` | Approve a pull request on GitHub with an optional review comment (`repository` is `owner/name`); 502 when `gh` could not submit it. |
| `GET` | `/api/reviews/report/{number}/{name}` | Read one review report, by `repository` (`owner/name`) and its path. |
| `GET` | `/api/reviews/scores` | Every scored review run in the store, with the 0-1 score, its rubric (step), repository, author, and review time. |
| `GET` | `/api/reviews/scan` | The review scan's last pass and how many pull requests it holds. |
| `POST` | `/api/reviews/scan` | Run the review scan now, without waiting for the next cache refresh. |

## My PRs

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/my-pulls` | The open pull requests the configured GitHub login authored across the registered GitHub repositories, with each PR's check rollup, review decision, approvers, unresolved review threads, whether anyone but the author has reviewed it, the requested reviewers, and the tasks its stored item is associated with. Each read lists them together from ghx's cache; a background job refreshes that cache, never this read, and `?refresh=true` only bypasses the short answer cache. |
| `GET` | `/api/my-pulls/checks` | One pull request's individual checks, failing first, read on demand through `ghx pr checks` for its CI badge's popover (query `repository` as `owner/name` and `number`; `refresh=true` bypasses the 30-second cache); each check carries its name, state, description, and detail URL, plus the rollup and the total check count. A read that could not run returns the error instead of an empty list. |
| `POST` | `/api/my-pulls/poke` | DM each named reviewer of a pull request on Slack, asking for their review. Names the PR by fields (`repository`, `number`, `title`, `url`) and takes `logins`; each login is reported as poked or failed with its reason. |

## PR feedback

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/feedback` | Every reviewer-comment analysis file in the store, with its recommendation and decision state (`?refresh=true` re-reads each PR's GitHub state). `repo` (`owner/name`, case-insensitive) and `pr` narrow the read to one pull request, which is what the PR view's Feedback tab asks for. |
| `POST` | `/api/feedback/{feedback_id}/decision` | Record an `implement` / `decline` / `defer` decision, or `null` to reset it, in one analysis file's frontmatter. |

## Decisions

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/decisions` | Every colleague-decisions report under the configured notes root (`AGENTIC_NOTES_DIR` or `NOTES_DIR`, default `~/notes`), aggregated into decisions, headlines, not-heard names, and cross-cutting notes. Read-only; a missing root yields an empty payload with `root` null. |

## Scheduled tasks

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/schedules` | List and create cron-scheduled shell tasks. Each has a `timezone` (IANA name); omitted means the server's zone. |
| `GET` / `PATCH` / `DELETE` | `/api/schedules/{id}` | Read, update, and delete one scheduled task. |
| `POST` | `/api/schedules/{id}/run` | Run one now, ignoring its schedule. |
| `GET` | `/api/schedules/{id}/runs` | The task's run history, newest first. |
| `GET` | `/api/schedules/runs` | Every task's executions, newest first. |
| `GET` | `/api/schedules/runs/{id}` | One run, with its exit code and output. |
| `GET` | `/api/schedules/preview` | The next runs of a cron expression in a timezone (query `schedule`, optional `timezone`), plus the zone used. |

## Execution graphs

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/graphs` | List workflows and create one from a name and definition. |
| `POST` | `/api/graphs/validate` | Check a definition without saving it; returns the issues and warnings. |
| `GET` / `PATCH` / `DELETE` | `/api/graphs/{id}` | Read, update, or delete a graph. |
| `POST` | `/api/graphs/{id}/run` | Start an execution of the graph now. |
| `GET` | `/api/graphs/executions` | Every execution across graphs, newest first. |
| `GET` | `/api/graphs/executions/{id}` | One execution, with each node's status and output. |
| `POST` | `/api/graphs/executions/{id}/cancel` | Cancel a running execution. |
| `POST` | `/api/graphs/executions/{id}/forms/{node_id}` | Answer a form node's fields and resume the execution. |

A definition wires nodes with edges: agent runs, Agentic commands, shell scripts, forms, and schedule or event triggers.
Saving a graph keeps one subscription in step with each event trigger.

## Webhooks and event bus

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/webhooks/endpoints` | List and create entry points. `kind` is `generic` or `github`; the secret is the HMAC key on GitHub and an optional shared token on a generic endpoint. |
| `GET` / `PATCH` / `DELETE` | `/api/webhooks/endpoints/{id}` | Read, update, or delete one endpoint with its subscriptions and stored events. |
| `GET` / `POST` | `/api/webhooks/endpoints/{id}/subscriptions` | List or create the workflows wired to an endpoint. Each carries `events` (empty matches all) and `filters` (`path` plus `equals`, `contains`, or `exists`). |
| `GET` | `/api/webhooks/subscriptions` | Every subscription, optionally filtered by `endpoint_id`. |
| `PATCH` / `DELETE` | `/api/webhooks/subscriptions/{id}` | Update or remove one subscription. |
| `GET` | `/api/webhooks/events` | Stored deliveries, newest first; query `endpoint_id`, `event_type`, `limit`. |
| `GET` | `/api/webhooks/events/{id}` | One event with its payload and the workflows it started. |
| `POST` | `/api/webhooks/events/{id}/replay` | Deliver a stored event to the current subscriptions again. |
| `POST` | `/api/webhooks/endpoints/{id}/test` | Send a sample event through an endpoint, skipping its secret. |
| `POST` | `/api/hooks/{id}` | The generic inbound entry point. Optional secret in `X-Webhook-Secret`, `Authorization: Bearer`, or `?secret=`. Event type from `?event=` or `X-Event-Type`. |
| `POST` | `/api/hooks/github/{id}` | The GitHub inbound entry point. Verifies `X-Hub-Signature-256` against the endpoint secret; event type and delivery id come from GitHub's headers. |

Both inbound routes answer `202` with the stored event id, its type, and one delivery per matching workflow (`started`, `skipped`, or `failed`).

## On call

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/on-call/scan` | Read a Slack channel through slackx over a rotation window and group the messages into threads. The body is `channel` plus optional `frequency_minutes`, `rotation_starts_at`, and `rotation_ends_at`; before the start it returns no threads and `inactive: true`. |
| `POST` | `/api/on-call/reply` | Post `text` in a thread. The body is `channel`, `text`, and optional `thread_ts`; a reply Slack refuses answers 502. |
| `POST` | `/api/on-call/resolve` | Mark a thread resolved or reopened on its Slack item. The body is `channel`, `thread_ts`, `resolved`, and optional `resolved_through_ts`. |
| `GET` | `/api/on-call` | The stored view, currently an empty thread list; the page scans instead. |

## Graph, process, Gantt, inbox, and operations

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/graph` | The whole before/after dependency DAG (nodes and edges). |
| `GET` | `/api/gantt` | Tasks, one marker per timeline event. |
| `GET` | `/api/process` | The task pipeline as a production line: stations, moves, cycle time, bottlenecks, flow efficiency, and the backlog forecast. Accepts `days` (1-730, default 90). |
| `GET` | `/api/inbox` | Suggested next actions: reviews past the SLO, own unreviewed pull requests whose requested reviewers can each be poked (`reviewers`, with an `open_pr` action for the app's PR page), own unreviewed pull requests nobody was asked to review, closable tasks, missing change records, leftover worktrees. |
| `GET` | `/api/operations` | The provenance audit log. |

## Page visits

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/page-visits` | Record a batch of page visits (`{ "visits": [...] }`, each with `path`, `route_name`, `title`, `started_at`, and `ended_at`). Visits under a second or over a day are dropped, and recording one does not write an operations audit row. |
| `GET` | `/api/page-visits/report` | Time per page, per place, and per local day over a window. Accepts `days` (default 7) and `tz_offset` (the client's offset from UTC in minutes, east positive). |
| `GET` | `/api/page-visits/visits` | Every visit overlapping a time range, oldest first. Accepts `start` and `end` as ISO instants (defaulting to today's local day) and `tz_offset` for that default. A range may not exceed 366 days. |

## Changes and metrics

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` / `POST` | `/api/changes` | List and record changes. |
| `GET` / `PATCH` / `DELETE` | `/api/changes/{id}` | Read, update, and delete a change. |
| `POST` | `/api/changes/{id}/status` | Move a change through its lifecycle. |
| `POST` | `/api/changes/{id}/interventions` | Record a human touch. |
| `GET` | `/api/metrics` | Autonomy rate and yield. |
| `GET` | `/api/metrics/cycle-time` | Issue-close and review cycle-time trends, per repository, read from GitHub. |
| `GET` | `/api/metrics/baselines` | List stored baselines. |
| `PUT` / `DELETE` | `/api/metrics/baselines/{metric}` | Set or clear one metric's baseline. |

## Harnesses, settings, and integrations

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/harnesses` | Harness availability and the default flag. |
| `GET` | `/api/harnesses/full` | Full harness rows. |
| `GET` | `/api/harnesses/{id}/models` | The models a harness offers, read from its ACP session. |
| `POST` | `/api/harnesses` | Create a harness. |
| `PATCH` / `DELETE` | `/api/harnesses/{id}` | Update or remove a harness. |
| `GET` / `PATCH` | `/api/settings` | Effective settings and overrides. `task_statuses` is a JSON list of `{value, label, emoji, closed}`, in display order; a status tasks still use cannot be removed. |
| `POST` | `/api/settings/refresh-policy/preview` | Preview a refresh policy's schedule. |
| `GET` | `/api/settings/refresh-status` | When the background refresh job last ran for each source, and the ghx cache job. |
| `POST` | `/api/settings/ghx-cache/refresh` | Run the ghx cache pass now, ignoring its cadence and any repository's retry backoff. Waits for the pass. |
| `POST` | `/api/settings/tools/{tool}/restart` | Restart the managed serve process for `ghx` or `slackx`, so it picks up a new binary or its own config. 404 for another tool and 409 when this server does not manage it. |
| `GET` | `/api/settings/diagnostics` | Presence and versions of the external commands and harnesses the app runs. |
| `GET` | `/api/github/issues` | Issue picker for import. |
| `GET` | `/api/github/task/{id}` | The GitHub issues and pull requests a task links, with their current state, in one read for the task view's Issue and PR tabs. |
| `POST` | `/api/github/issues` | Create an issue from a title and body. |
| `GET` | `/api/github/issue` | One issue by URL. |
| `GET` | `/api/github/pull/reviewers` | A pull request's reviewers, read from its `?url=` the way the item read does, plus `next_poke_at` when the review auto-poke schedule has a next round. Backs the standalone pull request page, which has no stored item to address. |
| `POST` | `/api/github/pull/comment` | Leave a top-level comment on a pull request, addressed by URL. The body is `{"url": "...", "body": "..."}`; an empty body answers 400 and a write `ghx` could not post answers 502. |
| `POST` | `/api/github/pull/poke` | Send a reviewer a Slack DM asking for their review, addressed by URL. The body is `{"url": "...", "title": "...", "login": "<github login>"}`. |
| `GET` | `/api/github/repository` | A repository's issues and pull requests (via `ghx`), all states by default, read from ghx's cache. The cache is refreshed by a background job, never by this endpoint, so it never waits on a delta fetch. |
| `GET` | `/api/slack/users` | Name the Slack user ids given (via `slackx`), fetching an uncached user from Slack. |
| `POST` | `/api/slack/send` | Send events to Slack. `/send-event` sends one, `/send-events` sends several, and `/events`, `/event`, `/event/{id}`, and `/events/{id}` are aliases. The recipient comes from the body or the `user_id` / `channel` query. |
| `POST` | `/api/slack/test` | Post a test message to the configured recipient, with optional `text`; `/test-notification` is an alias. |
| `GET` | `/api/fs/list` | Server-side directory picker. |
