# CLI

Agentic installs three command-line tools.

| Command | Role |
| --- | --- |
| `agentic` | The user client. Talks to a running API over HTTP, so agents and people can drive the app's content without touching the database. |
| `agentic-server` | The backend. Runs the server and reports its configuration. |
| `agentic-stack` | The optional tray and global-hotkey companion for the focus stack. See [Use the focus stack](../how-to/use-the-focus-stack.md). |

## Install

`uv sync` in the repository root puts the commands in the repository's `.venv`.

To use `agentic` from anywhere, install it as a [uv tool](https://docs.astral.sh/uv/concepts/tools/):

```bash
uv tool install ./cli          # from the repository root
uv tool install -e ./cli       # editable: code changes apply immediately
```

`-e` links the command to the working tree, so edits under `cli/src/` take effect without reinstalling.
This installs `agentic` only; run the backend from the workspace with `uv run agentic-server`.

## Global options

| Option | Purpose |
| --- | --- |
| `--api-url` | API base URL. The default is `http://127.0.0.1:8600`. |
| `--format` | `auto`, `json`, or `text`. Defaults to `auto`, which uses JSON when the output is piped and text otherwise. |
| `--timeout` | Per-request timeout in seconds. Defaults to `60.0`. |

Point the client elsewhere with `--api-url`:

```bash
agentic --api-url http://box:8600 task list | jq '.[].id'
```

The client does not read `AGENTIC_API_URL`; pass `--api-url` explicitly.

## Commands by resource

Run `agentic --help` for the full tree, grouped by resource.

### Tasks

```bash
agentic task create --title "Fix the flaky ingest test" --project <project> --tags bug --tags ci
agentic task create --title "Ship the beta" --project <project> --deadline 2026-11-01T17:00
agentic task create --title "Await review" --waiting-on <person> --follow-up 2026-11-02T09:00
agentic task create --slack-url https://acme.slack.com/archives/C123/p1700000000000000
agentic task list --status open
agentic task list --project <project>  # only tasks in this project
agentic task list --tag bug          # every given tag must match
agentic task update <task> --project <project>
agentic task update <task> --clear-project
agentic task update <task> --clear-deadline
agentic task update <task> --waiting-on <person>   # parks it until the person is cleared
agentic task update <task> --follow-up 2026-11-02T09:00   # park until this date
agentic task update <task> --clear-waiting        # stop waiting and clear the date
agentic task update <task> --snooze 2026-11-03T09:00
agentic task update <task> --clear-snooze         # bring it back now
agentic task deadlines               # due in the next 7 days, overdue first
agentic task deadlines --within-days 30
agentic task link <task> <other> --relation before   # other must be done first
agentic task link <task> <other>                     # other follows (after)
agentic task link <task> <other> --relation related  # related either way (not in the graph)
agentic task link <task> <other> --relation parent   # other is a parent of this task
agentic task link <task> <other> --relation child    # other is a child of this task
agentic task deps <task>             # tasks linked before, after, related, parents, children
agentic task unlink <task> <other>   # remove the link, or pass --relation to pick one kind
agentic task convert <task> <item>   # turn a checklist item into a child task
agentic graph                        # the whole before/after DAG (nodes and edges)
agentic tag list                     # tags in use, with task counts
```

### Task views

```bash
agentic view list                     # saved task list views
agentic view get <view>               # one view and its configuration
agentic view create "Urgent" --config '{"group_by":"priority","sort_by":"priority","filters":{"priorities":["3"]}}'
agentic view update <view> --name "Urgent now" --config '{"sort_by":"deadline"}'
agentic view delete <view>
```

`--config` takes a JSON object with `filters`, `group_by`, `sub_group_by`, `sort_by`, `sort_dir`, `columns`, and `deadline_window` fields, matching the HTTP API's task view config.
Omitting `--config` creates a view with the default configuration; `update` leaves the configuration unchanged when it is omitted.

### Projects

```bash
agentic project list                 # projects with task counts
agentic project get <project>
agentic project create "Atlas" --description "the map" --harness-id opencode --model zai/glm --repository-ids <repo> --repository-ids <repo2> --task-statuses '[{"value":"ready","label":"Ready","emoji":"🟢","closed":false}, {"value":"done","label":"Done","closed":true}, {"value":"archived","label":"Archived","closed":true}]'
agentic project update <project> --name "Atlas v2" --model zai/glm --repository-ids <repo> --task-statuses '<json list of statuses>'
agentic project update <project> --clear-harness-id --clear-model
agentic project update <project> --clear-repository-ids
agentic project delete <project>     # only when it has no tasks
```

New tasks created with `--project` keep their executor and model null, so they inherit the project defaults.
Pass `--repository-ids` once per repository associated to the project; `--clear-repository-ids` empties the list.
Every task requires a project; the quick stack add and graph executions use the first existing project or create a `Default` project.
Existing unassigned tasks are attached to a `Default` project at server startup.
Without `--task-statuses`, a new project starts from the app's current status set.

### Stack

```bash
agentic stack push --title "Fix the flaky ingest test"   # add to the top, becomes current
agentic stack push --title "Then write the notes" --position next
agentic stack list                   # current task first
agentic stack current                # just the current task
agentic stack pop                    # complete the current task, promote the next
agentic stack promote <entry>        # make an entry current
agentic stack reorder <entry> 3      # move an entry to position 3
agentic stack history                # popped and removed entries
```

### Items and links

```bash
agentic item create --path ./docs/design.md       # a local file or directory
agentic link add <task> --url https://github.com/o/r/issues/482
agentic link add <task> --path ./docs/design.md   # a local file or directory
agentic link add <task> --item-id <item>
agentic item refresh-due             # run one refresh pass immediately
agentic item done <item>             # mark a Slack conversation done
agentic item reopen <item>           # reopen it
```

### Worktrees, runs, and context

```bash
agentic worktree create <task>
agentic context refresh <task>       # agent rewrites summary and proposes checklist items
agentic run create <task> --prompt "Investigate the failure"
agentic run wait <run-id>            # block until it finishes
agentic run stream <run-id>          # live transcript
```

### Sessions

```bash
agentic session add <task> <session-id> --cwd /path/to/checkout --label "repro"
agentic session list <task>          # recorded sessions, with reopen links
agentic session tasks <session-id>   # the tasks a session is recorded against
agentic session get <task> <session> # one session and how to reopen it
agentic session remove <task> <session>
```

`--harness-id` overrides the harness a session is recorded against; it defaults to the task's harness.

### Changes and metrics

```bash
agentic change create <task> --title "Fix the flaky ingest test" --change-class bugfix
agentic change accept <change>       # also: verify, reject, revert, intervene
agentic metrics show                 # autonomy rate and yield, with direction
agentic metrics cycle-time --repository ghx --days 90   # issue-close and review trends
agentic metrics baseline set autonomy_rate 0.2
```

### People and operations

```bash
agentic person create --name "Ada Lovelace" --handle ada
agentic person link <person> --task <task>          # also: --item <item>
agentic person link <person> --requested-by <task>  # they asked for the task
agentic person list                  # people with task and item counts
agentic operation list --actor agent # audit log: what changed, from where, by whom
```

### Scheduled tasks

```bash
agentic schedule list                # scheduled shell tasks, with last status
agentic schedule create --name backup --schedule "0 3 * * *" --command "make backup" --timezone "Europe/Paris"
agentic schedule run <schedule>      # run one now
agentic schedule runs <schedule>     # one task's run history
agentic schedule runs                # every task's executions, newest first
```

### Execution graphs

```bash
agentic graphs list                  # workflows, with next and last run
agentic graphs create --name "Build" --definition graph.json
agentic graphs run <graph>           # start an execution now
agentic graphs executions            # every graph's executions, newest first
agentic graphs executions <execution>
```

### Webhooks

```bash
agentic webhooks list                # entry points, with workflow and event counts
agentic webhooks create --name "GitHub PRs" --kind github --secret "$SECRET"
agentic webhooks subscribe <endpoint> <graph> --event pull_request --filter action=opened
agentic webhooks events <endpoint>   # stored deliveries, newest first
agentic webhooks event <event>       # payload and the workflows it started
agentic webhooks replay <event>      # run those workflows again
```

### Settings

```bash
agentic settings set --slack-refresh-policy "1d=1h,*=7d" --github-refresh-policy "1d=1h,30d=1d" --gitlab-refresh-policy "1d=1h,30d=1d" --gitea-refresh-policy "1d=1h,30d=1d" --bitbucket-refresh-policy "1d=1h,30d=1d" --azure-devops-refresh-policy "1d=1h,30d=1d" --jira-refresh-policy "1d=1h,30d=1d" --linear-refresh-policy "1d=1h,30d=1d"
```

`--task-statuses` takes the same JSON list the Settings page saves: objects with `value`, `label`, `emoji`, and `closed`, in display order.

### Backend

```bash
agentic-server                  # start the server (same as: agentic-server serve)
agentic-server serve --reload
agentic-server worker           # process queued agent runs; run alongside the API
agentic-server info             # data dir, database, queue, harness availability
agentic-server rpc serve        # the server's JSON-RPC endpoint on its own
```

## Resources

`agentic` exposes these top-level resources: `task`, `view`, `project`, `tag`, `stack`, `item`, `link`, `person`, `repository`, `worktree`, `run`, `session`, `context`, `harness`, `settings`, `change`, `metrics`, `operation`, `schedule`, `graph`, `graphs`, `events`, `webhooks`, `rpc`, and `health`.
The Process and On call pages have no CLI command; read them over HTTP (`GET /api/process`, `POST /api/on-call/scan`).
