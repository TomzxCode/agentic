# Memory

## 2026-12-22: CI green on a rebased dependabot PR does not mean mergeable

- With several open uv PRs, merging one dirties the next (uv.lock interlock), so expect one `@dependabot rebase` round per PR, not one for the whole wave. A rebase can also land seconds before another PR merges and go CONFLICTING again immediately; round 2 on #169 (python-multipart) was needed even though its CI was green. Check `mergeable`/`mergeStateStatus` live right before each squash merge; never gate on checks alone.
- ghx's cached `pr list` lags merges by up to the 15-minute cache tick; verify merges with `gh pr view` or the run list, and never run `ghx cache` to refresh it (background job only).
- 2026-12-23: not every wave pays the rebase round. ruff, fastapi, and scalar-fastapi (#172-#174) squash-merged back-to-back CLEAN with zero conflicts (uv.lock blocks disjoint again); #97 remains the only open dependabot PR (ty check still red, needs code).

## 2026-12-20: the ag-grid 37 pair merged via fix-on-first-PR plus rebase-the-second

- The pair merged after raising workbox's `maximumFileSizeToCacheInBytes` to 3 MiB in `frontend/vite.config.js` (the grid chunk passed 2 MiB; the app stays local-first, so it must keep precaching). The fix rode #134's branch as a normal commit; #135 was then `@dependabot rebase`d, which recreated its branch on the true pair (37+37) plus the fix, and its CI went green without any local lock surgery.
- Ritual for the next grid major bump (38 will hit the same precache wall): verify the true pair in a scratch worktree (merge one branch, hand-bump the sibling in package.json, `pnpm install --no-frozen-lockfile`), lint+test+build, commit the config fix to the first PR, merge, rebase the second, merge when green.
- ag-grid 37 still logs module errors #240/#200 (`colDef.filter`, `api.getColumns` need CustomFilter/ColumnApi modules) in the mixed-pair CI runs; the true pair passes tests, so these prints are version-mismatch noise, not a v37 module-registration change to react to.
- `tasksView.test.js` "created 5m ago" fails about 1 in 3 full runs: it builds payloads from `Date.now() - 5*60_000` and asserts the rendered relative age, so a minute-boundary crossing flips it. Same class as the 2026-11-20 date-bound note; fix belongs in that test, not in the product code.
- #97 (agent-client-protocol 1.1.0) rebased onto 2026-12-20 main and still fails `ty check` with the same 11 diagnostics (missing `ConnectMcpResponse`/`DisconnectMcpResponse`, invalid `mcp_message` override, `AgenticClient` abstract at call sites). Still needs code, not a merge. jsdom 31.3.0 is settled: main runs it green.

## 2026-12-20: Google OAuth authentication is opt-in and fails closed once enabled

- `AGENTIC_AUTH_ENABLED=true` plus `AGENTIC_GOOGLE_CLIENT_ID`, `AGENTIC_GOOGLE_CLIENT_SECRET`, and comma-separated `AGENTIC_AUTH_ALLOWED_EMAILS` turns on Google sign-in; with the flag on and any of those missing, protected routes return `503` and `/api/auth/status` lists the missing variables instead of allowing access.
- Session cookies are opaque random tokens stored as SHA-256 hashes in the `authsession` table; OAuth uses PKCE with a server-side state row and a `/api/auth` state cookie. `/api/health`, `/api/auth/*`, and inbound `/api/hooks/...` stay public; `/docs`, `/openapi.json`, `/saq`, `/rpc`, and all other `/api` routes require a session cookie or `Authorization: Bearer` matching `AGENTIC_AUTH_TOKEN` (or `AGENTIC_RPC_TOKEN` for `/rpc`). The CLI and launcher read `AGENTIC_AUTH_TOKEN`.
- The frontend gates on `GET /api/auth/status` before loading app data, sends `credentials: 'include'` on fetches and EventSource connections, and returns to the sign-in screen on a `401` (`agentic:unauthorized` event).

## 2026-12-19: the ag-grid 37 pair passes tests but breaks the PWA precache limit

- ag-grid 36.3.0 landed since the 2026-11-08 entry (grid tests green on main). The 37.0.0 pair (#134/#135) passes all tests as a true pair (worktree-verified: 83 files / 1262 tests, eslint clean), while each PR's CI fails 10 grid tests across 4 files from its mixed pair. But `pnpm run build` fails: the bundle grows 1,996.57 kB → 2,182.80 kB, over vite-plugin-pwa's 2 MiB precache limit, and service-worker generation errors out. Merging needs `workbox.maximumFileSizeToCacheInBytes` raised or code splitting.
- jsdom 31.3.0 (#149): all 1231 tests pass, but vitest exits red on one unhandled error, `NotFoundError: No active pointer with the given id (0)`, from graphsView.test.js's drag test. `GraphEditor.vue` `startDrag` calls `setPointerCapture(event.pointerId)` (pointerId 0 under jsdom) and jsdom now throws when no active pointer exists; a real browser always has one during pointerdown. Fix is a try/catch (or skip capture for synthetic events), then the PR is mergeable.
- #97 (agent-client-protocol 1.1.0) still fails ty check with the same class of 11 diagnostics as 2026-12-04 (acp.schema lost Connect/DisconnectMcpResponse, invalid `mcp_message` override, `AgenticClient` abstract at its call sites); needs code, not a merge.

## 2026-12-14: docs-sync introspection quirks: cyclopts positionals and Settings() secrets

- Cyclopts gives every command parameter a flag name (`--task-id`) while keeping `POSITIONAL_OR_KEYWORD`, so no command ever "takes zero positionals": a docs placeholder like `<task>` binds to the required param positionally. When checking docs examples against the tree, compare placeholders against required params, not against `a.names`; and a flag's `<value>` placeholder in docs (e.g. `person link <person> --task <task>`) is the flag's value, not an extra positional. `webhooks test` has `--event-type` (not `--event`) and `--payload` takes a JSON file path; `person create` has `--aliases` (not `--handle`). The 2026-11-30 note called these renames; git history shows the docs flags never existed, they were written wrong.
- Instantiating `Settings()` reads the repo `.env` and `vars()` prints live Slack tokens. For docs default diffs use `Settings.model_fields[...].default` instead, which touches no environment.
- `app.routes` shows only routes declared on the FastAPI app; `app.openapi()["paths"]` (170 routes) is the full table, as the 2026-11-30 note says. `zensical build --clean --strict` is the docs build gate and passes in seconds.

## 2026-12-04: agent-client-protocol 1.1.0 (#97) needs code, not a merge

- ACP 1.1.0 expanded its `Client`/`Agent` protocols (new abstract members including `auth_status_update` in `acp/interfaces.py`), so #97 fails `ty check` with 11 diagnostics in `backend/src/agentic/agents/{client,pool,runner}.py` and `backend/tests/test_agents_client.py`. Merging it as-is turns main red on the lint/type step. The fix is implementing the new protocol members in the repo's client/pool and the test fakes (watch runtime semantics: auth status events dropped by a no-op), not `@dependabot rebase`.
- The same-day wave (#105-#109: ty, scalar-fastapi, httpx2, eslint-plugin-vue, vue-router) merged back-to-back with zero conflicts; mergeability flipped UNKNOWN for about a minute after each squash merge before returning CLEAN. No pnpm-lock or uv.lock interlock this time.

## 2026-11-20: date-bound tests go red on a schedule, and uv waves can go DIRTY mid-run

- The 2026-11-17 red-main repeat had a new cause: `test_cycle_time`'s API test pinned payload dates around 2026-10-20 while the route buckets against `utcnow() - days`, so it went red by itself exactly 30 days later (2026-11-19), before any dependabot PR existed. An API test that mixes fixed dates with a real `now` must build its payload from `datetime.now(UTC)`; the fix lives in that test, including a `finally` block that deletes the repository row so a failed assertion cannot leak it into later tests.
- uv bumps are not guaranteed to merge back-to-back: 3 of 4 (httpx2, scalar-fastapi, python-multipart) squash-merged cleanly, then cyclopts (#72) reported merge conflicts against the changed uv.lock. The fix is the usual ritual, not a local merge: `@dependabot rebase`, wait about 2.5 minutes for the recreated branch's checks, squash-merge. This nuance updates the 2026-11-08 note that five uv PRs merged back-to-back with zero conflicts.

## 2026-11-04: the ghx cache pass runs on its cadence or on demand

- `ghx_cache.py` owns every write to ghx's cache. `_ghx_cache_forever` in `main.py` runs it every `ghx_cache_tick` (60 s) once `ghx_cache_refresh_interval` (default 15m) has elapsed, and `POST /api/settings/ghx-cache/refresh` runs the same pass by hand (`origin="manual"`, `force=True`, which bypasses a failed repository's retry backoff). No page load, CLI command, or agent action refreshes a repository's cache; the My PRs read, the inbox nudge, and the repository listing only read what the pass last wrote.
- The Settings button is synchronous: the request waits for the whole pass, so a repository ghx has never fully cached can make it slow (one-hour full-history walk).
- The job refreshes every registered GitHub repository: the delta timeout for one whose cache `ghx repo list` marks warm, a one-hour full-history walk for a cold one. A failed repository backs off for an hour (`RETRY_AFTER`), and an unreadable cache listing skips the pass instead of risking a walk on every repository.
- This replaced the old behavior where `fetch_my_pulls` and `GET /api/github/repository?refresh=true` ran a delta. The repository view's "Refresh all" is now "Reload" and only re-reads the cache; the `refresh` query param is gone from that endpoint.
- The rule is recorded in `.sdlc/context/conventions.md` ("GitHub and ghx"), docs/views/{my-pulls,repositories}.md, and docs/reference/configuration.md. A new feature that wants fresher GitHub data reads the cache, waits for the next pass, or joins that one pass rather than adding a request path.

## 2026-11-02: the tray follows a push stream, not a poll

- `agentic-stack` keeps one SSE connection to `GET /api/stack/stream` open (reconnecting on a drop) instead of polling `/api/stack` every 30 s. The stream sends the stack on connect, on every announce, and when a parked task's date passes; a 300 s cap is the resync for anything the bus missed (a graph-created task, for example).
- A new stack mutation must announce or the tray stays stale until that resync: sync endpoints call `bus.publish_threadsafe("stack", ...)` (they run in the threadpool; the loop is bound in the lifespan), async endpoints `await bus.publish("stack", ...)`. Task writes announce too because a status, snooze, or waiting change moves an entry.
- The stream computes one `now` and passes it to both `sync_stack` and `seconds_until_change`: computing it twice lets the sync see a deferral as future while the wait sees it as past, which then sleeps the whole cap and misses the return.
- The status bar's always-visible API/DB summary is aggregated locally from the response headers; `GET /api/debug/requests` is read only while its details panel is expanded.

## 2026-10-31: The review scan reads ghx's cache, and cycle time stays on gh

- The review scan runs `ghx search prs --review-requested @me` and `--reviewed-by @me`, which are cache-only and span every cached repository. The scan never refreshes the cache itself: a repository ghx has never cached is outside the scan, and keeping the cache current is the ghx cache job's work (see 2026-11-02), so a scan never waits on repository fetches.
- `ghx search` accepts `--json` in both forms, but a space-form field list after a bare `--json` is found by scanning the positional args, so a query word that names a field is consumed as the field list. Pass `--json=` in code.
- Reviewer lists come from `ghx pr view --json`: its `reviewRequests` entries carry `type` (`User`/`Team`), not gh's `__typename`.
- The login fallback reads `gh config get -h github.com user`: local config, no API call, empty when authentication comes from `GH_TOKEN` alone.
- The cycle-time panel stays on `gh api graphql`. ghx's cache carries reviews and review requests, but only for repositories it has cached, and interrupted delta fetches leave gaps (ghx#11). Worth knowing separately: the GraphQL read silently caps at `CYCLE_TIME_RESULT_LIMIT = 1000` per repository, so busy repositories already under-report. Do not move it until coverage is complete and that cap is addressed.

## 2026-10-27: My PRs reads ghx per registered repository, and its refresh is a delta

- The My PRs page and the inbox nudge no longer run a `gh` GraphQL search. `list_my_open_pulls` runs `ghx pr list --author <login> --state open` once per registered GitHub repository and merges the rows newest-update-first. A pull request in a repository neither the app nor ghx knows is deliberately out of scope, not a silent gap; the cache key is (login, repository set), so registering a repository never answers from the previous list.
- `refresh_github_cache` runs `ghx cache --repo` without `--force` (a delta, never a forced full re-fetch). Since 2026-11-02 only the background ghx cache job calls it, not a page load or the repository endpoint.
- ghx now caches the head commit's check rollup and the review-thread counts on each pull request, so a row needs no second read; the individual checks stay on demand through `ghx pr checks`.
- In rpc/managed mode the typed adapter answers `pr list` from `pr.list`, which drops flags it does not map. `--author` must be mapped in `_typed_ghx_list`, or the read returns every author's pull requests as if they were the login's own.

## 2026-10-25: component test mocks must return fresh objects for ref-watching

- A `watch(ref, ...)` in a component under test never fires on the second `mockResolvedValue(sameArray)`: the helper built the array once, every call resolved with the same reference, and Vue's setter skips notification when `Object.is(newValue, oldValue)`. Production code gets fresh JSON (new objects) every fetch, so the watcher fires there. Use `mockImplementation(async () => [makeRow()])` whenever a component watches a ref that a mocked fetch replaces.
- Same-family trap found the week before: in-place mutation of a SQLModel JSON column is invisible to SQLAlchemy (no UPDATE), and in a Vue test a parent-owned draft replaced via `update:modelValue` keeps input state stable only when the parent stores the emitted object instead of mutating props.

## 2026-10-25: in-place edits of a JSON column are invisible to SQLAlchemy

- Graph execution state lives in a JSON column (`GraphExecution.state`), and the form-answer endpoint originally mutated that dict in place and called `session.add` + commit: no UPDATE was emitted (no attribute was reassigned), so the write silently vanished while the executor's stale copy kept winning. Any writer of a JSON column must assign a fresh (or copied) object back to the attribute (`execution.state = dict(state)` with new nested dicts for the parts it touches).
- The graphs executor also showed why polling writers need a merge step: the orchestrator persists its working state every pass, so an endpoint writing the same row between passes must be folded back in (`_merged_state`), and a form whose future is gone but whose status is still `waiting` means a lost request, which the executor now fails loudly instead of spinning.

## 2026-10-25: the frontend uses pnpm, and pnpm 12 locks itself into the lockfile

- `frontend/` is a pnpm project: `frontend/pnpm-lock.yaml` plus `"packageManager"` in `frontend/package.json`, which `pnpm/action-setup` reads through `package_json_file` in CI. There is no `package-lock.json`.
- `pnpm self-update` also rewrites that `packageManager` field, so upgrade pnpm that way rather than editing the field by hand.
- A pnpm 12 lockfile is a two-document YAML stream: the first document pins pnpm itself (`packageManagerDependencies`), the second holds the project importers. Two `importers:` keys are expected, not corruption.
- pnpm's isolated `node_modules` exposes real phantom dependencies: `ag-grid-community` is imported directly by `frontend/src/components/gridSetup.js`, so it must stay a direct dependency alongside `ag-grid-vue3` (npm's flat layout hid this).

## 2026-10-23: the managed transport starts the tools' serve mode, not `rpc serve`

- A ghx/slackx transport is one of `cli`, `rpc`, `managed`. `managed` means this server runs the tool: it starts `<tool> serve` on all interfaces and stops it with the API, and calls `<port>/rpc` on that same process with a token it generates (both binaries refuse a non-loopback bind without one). Both tools' serve modes answer the web UI and JSON-RPC on one port, which is why managed does not use `ghx rpc serve` (8090, no UI). The port is the serve default (ghx 8080, slackx 8280) when free and a free port otherwise, and a process that exits while starting (a lost bind race) is retried on another port; the URL item links use comes from the effective settings, so it follows the port actually bound. There is nothing to configure, so the Settings page hides the rpc URL and token unless the transport is `rpc`. That same URL also stands in for a blank web UI URL (`get_settings`), so item links into the tool work with nothing set, and the Settings page shows it as a link instead of the URL field.
- `rpc` stays for a server the user runs themselves, and `AGENTIC_MANAGED_TOOLS=1` starts both tools for a machine that configures nothing; an explicit `rpc` is never taken over by that flag. Patching a transport on the Settings page calls `managed_tools.sync()` so the processes start or stop without a restart.

## 2026-10-21: ghx and slackx web links use their own settings, not the RPC URLs

- `ghx_url` and `slackx_url` are the base URLs of the tools' **web** UIs (`ghx serve`, `slackx serve`), editable under Settings → Local tools. They are deliberately separate from `AGENTIC_GHX_RPC_URL` / `AGENTIC_SLACKX_RPC_URL`: `ghx serve` defaults to :8080 while `ghx rpc serve` defaults to :8090, and `ghx rpc serve` has no web UI at all. slackx happens to serve both on :8280.
- Links are built client-side in `frontend/src/toolLinks.js` from the effective settings in `store.settings`, then rendered by `ItemToolLinks.vue`. ghx routes are `#/<owner>/<repo>/<issues|pulls>/<n>`; slackx routes are `/archives/<channel>/p<ts>?thread_ts=<dotted ts>`. Keep the URL's repository casing: ghx matches routes against its cache case-sensitively.

## 2026-10-19: the worker never hot-reloads; only the API does

- `make run-dev` passes `--reload` to `agentic-server serve`, so the API picks up backend edits, but `agentic-server worker` is a separate long-lived process that keeps its imported classes. After adding a field to a SQLModel table, the API writes it while the old worker raises `AttributeError: 'X' object has no attribute 'y'` inside `execute_run` and the run fails. Restart the worker (or the whole `make run`) after backend model changes; `scripts/dev.py` does not restart a worker that exits, so killing it leaves runs stalling until it is started again.
- A fresh worker started outside `scripts/dev.py` is not torn down when the dev script exits, so a later `make run` runs two workers against the same queue. Prefer restarting the dev script over starting an orphan worker.

## 2026-10-19: the model picker reads warm ACP sessions the API process holds

- The API process holds one ACP connection + session open per harness (`agents/pool.py`): the default harness's from startup (started in the `main.py` lifespan, gated by `AGENTIC_WARM_HARNESS_SESSION`), any other's from the first `/api/harnesses/{id}/models` ask. These sessions are introspection-only and are never sent a message, so each ask reuses the held session instead of spawning; only a changed harness (command/args/model/env fingerprint) or a dead process reopens one. Runs are untouched because the worker still spawns its own session per run (that is what keeps a run alive across an API restart). Do not wire runs onto the pooled sessions.
- The test suite sets `AGENTIC_WARM_HARNESS_SESSION=0` in `backend/tests/conftest.py`; without it every `TestClient` lifespan spawns the machine's real default harness (~2s and a stray process). Pool tests build their own `HarnessSessionPool` with a fake `spawn`, never the singleton.
- A harness's model list exists only on its ACP session: `new_session` returns it as the `model` config option's `options` (opencode reports ~726 flat `{value, name}` entries; a harness may instead group them, which `session_model_choices` flattens). A per-run model lives on `AgentRun.requested_model` (added by `_ensure_columns`) and overrides the harness's own model for that run only; `RunCreate.model` sets it. The harness's own label for the model it answered with is stored on `AgentRun.model_name` (`_ensure_columns`), resolved from the session's model options by `runner.model_name` while the run streams, so the history, the API, and `agentic run get` can show a name instead of an id; rows recorded before the column existed fall back to the id.

## 2026-10-18: the backend packages have no re-export barrels

- `agentic.models`, `agentic.schemas`, `agentic.services`, and `agentic.agents` are packages whose `__init__.py` holds only a docstring. Import the defining submodule directly (`from agentic.models.tasks import Task`, `from agentic.services.prompts import build_context_prompt`); never re-export the whole surface from an `__init__.py`.
- Because nothing imports the model modules for their side effects, `create_db_and_tables` imports every model submodule itself so the tables register on `SQLModel.metadata` before `create_all`. Add a new model module to that import list, or its table is silently never created.
- Monkeypatching must target the module that defines the function, not the package: `services.shell` for `_run_cli`/`_git`/`_cli_available`, `services.github`/`services.slack`/`services.sources` for the fetchers, `agents.runner` for `execute_run`/`run_agent`, `agents.harnesses` for seeding. A patch on the retired package attribute silently does nothing and a test then drives the real code path.
- The CLI mirrors this: `cli.py` composes the command modules from `agentic_cli.commands` explicitly, and tests import the command module they exercise rather than reaching through `agentic_cli.cli`.

## 2026-10-18: the frontend suite runs in a reused jsdom (pool vmThreads)

- `frontend/vitest.config.js` sets `pool: 'vmThreads'`. The default pool builds a fresh jsdom environment for each of the 50 test files (about half the suite's time); reusing one environment per worker roughly halves the run (~31s to ~12s).
- Under `vmThreads` the VM realm makes `globalThis.location` non-configurable, so `vi.stubGlobal('location', ...)` throws `Cannot redefine property: location`. Do not stub `location`; `taskView.test.js` relies on jsdom's no-op `location.reload()` and jsdom prints one `Not implemented: navigation to another Document` line.
- `make test-frontend` runs `pnpm run test` (Vitest, no coverage); `make coverage-frontend` / CI run `pnpm run coverage`.

## 2026-10-18: the suite runs under pytest-xdist

- `make test-backend` / `make coverage-backend` run `pytest -n auto`; a bare `uv run pytest` is serial. Both pass (407 tests; ~18s serial, ~9s parallel on this machine).
- Coverage is off by default (no `--cov` in pytest `addopts`); turn it on with `make coverage-backend`, or `make test-backend COV="--cov=agentic --cov=agentic_cli --cov-report=term-missing"`.
- `backend/tests/conftest.py` assigns `AGENTIC_DATA_DIR` to a fresh `tempfile.mkdtemp()` unconditionally (not `setdefault`), because xdist workers inherit the controller's environment and would otherwise share one SQLite file (`table harness already exists`). Every test process must therefore get its own data dir.
- `create_db_and_tables` memoizes after its first call in a process, which is safe for the shared engine (tests delete rows, never tables) and keeps the per-test app lifespan cheap.


## 2026-10-17: creating a GitHub issue goes through `gh`, not ghx

- `ghx` has no issue-create command (only comment, list, view), so `POST /api/github/issues` and `services.create_github_issue` shell out to `gh issue create --repo owner/repo --title T --body B` and read the new issue's URL from stdout. `POST /api/github/issues` and `services.github.create_github_issue` are the one GitHub write that bypasses ghx; every read still uses ghx.
- The task view's "Create GitHub issue" button creates from the task's title/description without a dialog: exactly one task-linked GitHub repository creates immediately, zero or several reveal an inline picker (the same `SearchSelect` variant the repository property uses), and the new issue is then associated to the task as an item.
- A task's `repository_ids` may include non-GitHub repositories; only those whose `remote_url` contains `github.com` are offered or used.

## 2026-10-17: AG Grid in the repository view

- AG Grid renders the repository detail view's issues/PRs (`RepositoryItemsGrid.vue`, cells in `repositoryItemsCells.js`), the repositories list (`RepositoriesGrid.vue`, cells in `repositoriesCells.js`), and the people list (`PeopleGrid.vue`, cells in `peopleCells.js`). All import `components/gridSetup.js`, which registers the modules once (ClientSideRowModel, Text, Number and Custom filters) and exports `gridTheme`, the theme mapped to the design tokens. Only those modules are registered on purpose: sorting and column resizing are core, so `AllCommunityModule` is not needed (it roughly triples the JS chunk, 384 kB gzip vs 473 kB). There is no public `SortModule`; it is internal to the package.
- The repositories list grid's columns are Name (link to the detail page, default sort asc), Path, Branch (value filter), Issues and PRs (number filters), States, Remote (text filter), Added and Actions (remove). It replaces the old search box, GitHub/Other chips and sort select. The people list grid's columns are Name (link, default sort asc), Aliases (text filter), Tasks and Items (number filters), and Created (the person's `created_at` as an absolute `formatDateTime` line, text filter). The views keep their "X of Y" header by listening to the grid's `count` event, which the grid emits from `@model-updated` with `api.getDisplayedRowCount()`.
- The view's custom search box and Kind/State/Task-status chips are gone; filtering is per column, opened from each column's header filter button (`.ag-header-cell-filter-button`), so no filter field shows until the user clicks one. Columns with a discrete value set (Kind, State, Author, Task status) use a custom multi-select value filter, `ValuesFilter.vue`, modelled on the Set Filter (which is Enterprise): it needs `CustomFilterModule` and the grid option `enableFilterHandlers: true`, and is wired as `filter: { component: 'valuesFilter', doesFilterPass }` plus `filterParams: { getValues, label }` on the column. The filter collects its options itself from the grid's rows (`api.forEachNode` over `getValues(node.data)`), so the column definitions stay stable and the filter survives row-data updates; the model is `{ values: [...] }` and `doesFilterPass` matches any selected value against the row's values (a row can carry several task statuses). Title uses the text filter, `#` the number filter, and Tasks a text filter over the joined task titles. Do not click that button in a jsdom test: AG Grid's popup positioning then throws `Cannot read properties of null (reading 'getBoundingClientRect')` as an unhandled error. Drive filtering through `wrapper.getComponent(AgGridVue).vm.api.setFilterModel(...)` instead (AgGridVue exposes `api`).
- AG Grid Vue cell renderers run in the grid's own component context, so they cannot resolve globally registered components: `h('router-link')` renders an unknown element. The view resolves `RouterLink` with `resolveComponent('RouterLink')` and passes it (plus row actions) through the grid `context`; that also lets tests stub it by name and have the cells pick up the stub.
- AG Grid applies a changed `rowData` asynchronously, and with row animation on, removed rows linger (class `ag-opacity-zero`) until the fade ends, so a filtered-out row's text stays in the DOM for a while. The grid sets `:animate-rows="false"` and is updated via `api.setGridOption('rowData', ...)` in a watcher, not by the prop alone. Tests that filter or search then wait about 20ms (see `settleGrid` in `views2.test.js`) before asserting.
- AG Grid sets each cell's `line-height` to the row's content height (`--ag-internal-content-line-height`, the row height minus its borders) so plain text centers in the row. Buttons and badges put in a cell inherit it and grow taller than the row, so `.repo-grid .btn` and `.repo-grid .badge` reset their `line-height`, and the cell-content flex wrappers (`.repo-actions`, `.repo-chips`, `.repo-statuses`) use `height: 100%` with `align-items: center` to center in the cell.
- The list grids fill the height left below their page's other content, down to the viewport bottom, rather than a fixed height: the hosting view root carries `.page-fill` (flex column, `height: 100%`, children `flex-shrink: 0`) and `.repo-grid` is `flex: 1` with `min-height: 220px`. What remains below the grid is `.main`'s bottom padding (64px on desktop, 72px plus the safe-area inset on mobile), which is why the grid stops just above mobile browser chrome.
- The column chooser is home-grown on the Community `ColumnApiModule` (`GridColumnChooser.vue`: `api.getColumns()` and `api.setColumnsVisible`), because AG Grid's Columns tool panel and the header column menu are Enterprise. Each hosting view holds the grid's api from the grid's `ready` event and passes it to the chooser in the page header. `lockVisible` columns (the row Actions) are neither offered nor hideable. The choice is per device in `localStorage` under `agentic.gridColumns.<storageKey>` (`people`, `repositories`, `repository-items`), like the sidebar width, not server state.

## 2026-10-15: the CLI reads no env vars; only its flags work

- `AGENTIC_API_URL`, `AGENTIC_FORMAT`, and `AGENTIC_TIMEOUT` are read into `CONTEXT` at import, but `app.meta.default` in `cli.py` declares `api_url`/`format`/`timeout` with hardcoded defaults and calls `CONTEXT.update(...)`, which overwrites them, so all three env vars are ignored. The docstring, `client.py`, and the README claim otherwise; pass `--api-url`/`--format`/`--timeout` explicitly.
- `Settings` loads `.env` relative to the process working directory (`env_file=".env"`), so `backend/.env` is not read when the server runs from the repo root even though `.env.example` says to copy it there. Put the file where you start the server, or export the variables.

## 2026-10-15: UI-only layout preferences live in localStorage, not /api/settings

- The desktop sidebar width is a per-device preference (`agentic.sidebarWidth`, 260-560px), read and written in `App.vue`. Keep device-specific UI state (size, position, open/closed) in localStorage: the `setting` table is the server's state and is shared by every client, so a width there would fight across devices.
- 260px is the sidebar's floor because the bottom Search/New task row and the nav icon row start clipping below it; if that nav grows, re-measure before lowering the minimum.
- The sidebar's visibility has two separate states on purpose: `sidebarOpen` is the transient mobile drawer (reset on every navigation) and `sidebarHidden` is the persisted desktop preference. Collapsing them makes either a route change hide the desktop column, or a drawer close persist as a desktop preference.
- The desktop toggle is a floated element inside `.main`, not fixed chrome: that is what puts it at the page's left edge on the title's line with the title indented and the rest of the page at the edge, with no per-view markup. It therefore scrolls with the page; `data-no-hint` keeps it out of the focus-hint badges, which are scanned from `.main`.
- The debug bar (bottom status bar) is a per-device preference too (`agentic.debugBarHidden`, owned by `debugBar.js` and surfaced as Settings → Debug bar). `App.vue` unmounts it through `v-if` and adds `debug-bar-hidden` to `.app`, which zeroes `--status-bar-height` and trims `.main`'s bottom padding: the bar is what publishes that variable, so unmounting alone would leave the tasks bulk bar floating over a gap.

## 2026-10-15: a screen-edge swipe never reaches the page on mobile

- Android's system back gesture (and iOS Safari's edge back-swipe) owns the outer ~25px of the screen edge and consumes a touch that starts there before the page sees it, so an edge-triggered drawer or carousel cannot be made reliable by widening the zone. The sidebar drawer opens on a rightward swipe from anywhere on the page instead (`App.vue`), which also steers around the Gantt and dependency graph strips that scroll sideways.
- Touch sampling drifts sideways at the start of a swipe, so an axis lock must not be decided from one sample: require the horizontal travel to pass a threshold and to dominate the sideways travel before claiming the gesture, otherwise a thumb that drifts down first kills the swipe.

## 2026-10-13: the owner's live dev server is on :8600 (~/.agentic); ad-hoc CLI runs can miss AGENTIC_API_URL

- `make run` starts the API on `:8600` backed by `~/.agentic` (the real database). A scratch/test server must set `AGENTIC_DATA_DIR=/tmp/...`; the env var does work for `agentic-server`.
- A mid-script `export AGENTIC_API_URL=...` before `uv run agentic ...` is not reliably picked up, so an ad-hoc CLI call can silently hit `:8600` and write to the real database. Pass `--api-url` explicitly (or prefix the command with the var) and confirm the target before mutating.

## 2026-10-13: the focus stack is a separate StackEntry + TaskSession, not Task fields

- The stack is its own model: `StackEntry` (task_id, position, is_current, deleted_at) plus `TaskSession` (started_at/ended_at), so a task can exist without being queued and its stack history survives independently. Position 0 is current; every mutation re-derives `is_current` and opens/closes sessions in `stack.py`, and `execution_count`/`duration` are computed from sessions and never stored.
- The stack is materialized from the in-flight tasks: `sync_stack` (called at the top of every `/api/stack` endpoint) appends an entry at the bottom for any open/in-progress/blocked task that has never had one, and soft-deletes the entry when a task leaves those statuses. A task that was popped or removed keeps its soft-deleted entry, so it is not re-added until pushed again. Because of this, stack tests must clear tasks, not just entries (the `test_stack.py` fixture deletes every task).
- `pop` (the tray's "Mark Done") sets the task status to `done`; `remove` (Backspace) soft-deletes the entry only. Both keep the entry in `/api/stack/history`. `TaskSession` and `StackEntry` rows must be deleted before the task (FK order) in `delete_task`.
- The tray/global-hotkey piece is a separate `launcher/` workspace member (`agentic-stack`, pystray + pynput) that only opens the PWA stack page and pops over HTTP; the stack UI itself is the SPA route `/stack`. On macOS the pynput listener runs in a subprocess to avoid the AppKit runloop clash (the same reason task-stack isolated it).

## 2026-10-13: list rows render through shared card components

- Every `.item` list row is built from `EntityCard.vue` (header row with lead/title/title-extra/actions slots, body, meta), so repositories, people, harnesses, worktrees, runs, and groups share one layout instead of each view styling its own. Items use `ItemCard.vue` and tasks use `TaskCard.vue`, both wrapping `EntityCard`. A reference to a task or item from another entity (a person, a repository item) uses `TaskLink.vue` / `ItemLink.vue`, not a hand-written button. Add a new list row by composing these rather than writing `.item` markup by hand.
- `store.sourceLabel` is the single source of item-source labels (GitHub, Slack, …); the old per-view `SOURCE_LABELS` map is gone. `TaskCard` owns the status picker, priority icon, person/tag filter chips, deadline badge, and age, so task rows are identical wherever they appear.

## 2026-10-13: the default harness is an is_default row, not AGENTIC_DEFAULT_HARNESS

- `Harness.is_default` (at most one row) is the harness a run uses when a task picks none; `AGENTIC_DEFAULT_HARNESS` is now only a name fallback for when no row is flagged. `seed_harnesses` picks it once (installed `opencode2`, else `opencode`) and records the non-overridable key `harness_default_seeded` in the `setting` table, so a later choice made in Settings is never overwritten.
- `GET /api/harnesses` reports `is_default` per harness and `PATCH /api/harnesses/{id}` demotes the others, which is what the Settings page uses. The marker row is not in `OVERRIDABLE_KEYS`, so it is invisible to the settings API (do not expect to see it under `/api/settings`).

## 2026-10-13: harness model is selected over ACP, never via a CLI flag

- A harness's `model` is applied with ACP `session/set_config_option(config_id="model", ...)` right after the session is created or resumed (`_apply_model` in `agents.py`). `opencode acp`/`opencode2 acp` reject `--model` as an unknown flag and the process fails to start, so the old "append `--model` to args" wiring was broken. `new_session` returns the model list and current value under `configOptions` (id `model`), and `set_config_option` changes it.
- A harness that lacks a model config option or rejects the value logs a warning and emits a `warning` transcript event, then runs with its own default; the setting never fails a run. pi (1.3.0) does expose the option now, so the "pi has none" case is about other harnesses.
- `Harness.model` is editable per harness in Settings → Agent harnesses and shown in the run harness picker; blank means the harness default. The CLI `harness create/update --model` was already wired.
- `Harness.default_model_source` (`<json file>#<template>`) is how the harness's own default is shown without spawning it (about 1.7 s over ACP): opencode reads `~/.config/opencode/opencode.json#model`, pi reads `~/.pi/agent/settings.json#{defaultProvider}/{defaultModel}`. The read is user-level only: a project config in the run's cwd, or an agent that resolves a fallback the file does not name, is not visible from it.

## 2026-10-12: opencode ACP defaults to its own model, not the CLI's

- `opencode acp` creates sessions with opencode's built-in default model (observed `opencode/big-pickle`), which is independent of the model `opencode run` resolves (observed `zai-coding-plan/glm-5.3`). With no valid `opencode` provider credential, that default fails with `Upstream request failed: Invalid credential`, and the ACP turn errors.
- The ACP model is selectable (see the 2026-10-13 entry); setting `"model"` in `~/.config/opencode/opencode.json` (this machine uses `zai-coding-plan/glm-5.3`) changes the default that `new_session` reports. A project-local `.opencode/opencode.json` in the run cwd works too, but agentic's cwd varies (worktree root or a repository).

## 2026-10-12: factory metrics are computed from explicit change records

- A `change` is recorded explicitly (CLI `agentic change`, `POST /api/changes`); nothing auto-creates one from an agent run, commit, or PR yet, so autonomy and yield are only as complete as what is recorded.
- autonomy_rate = touchless accepted changes / accepted changes in the window; yield = accepted changes not reverted / accepted changes whose observation window has elapsed. Changes still inside the observation window are pending and excluded from yield, so a recent change never counts as a survivor by default. Keep `metrics.py` pure (no DB) so the formulas stay deterministic.
- direction compares the value to a stored `metricbaseline` with a flat tolerance (default 0.02); with no baseline it is `no-baseline` and with no value `no-data`. `change.repository_id` / `worktree_id` are cleared when a repository is deleted and changes/interventions are deleted with their task.

## 2026-10-12: Tags are a normalized JSON list on Task, filtered in process

- Tags reuse the existing `task.tags` JSON column (no table, no migration). `crud.normalize_tags` trims, drops empties, and de-duplicates while preserving order, and the tasks router applies it on create and update. `GET /api/tasks` accepts a repeatable `tag` query parameter and keeps only tasks carrying every requested tag (AND), filtered in process like `q`. `GET /api/tags` derives `{name, count}` from the tasks, ordered by count descending then case-insensitive name. Tags are case-sensitive. The SPA filters the already-loaded list client-side (`store.tagFilter`), it does not send `tag` to the API; the CLI (`task list --tag`, `tag list`) does.

## 2026-10-11: the frontend dev toolchain upgrades as a set

- vue-router 5 needs vite `^7.3 || ^8`, vite 8 needs `@vitejs/plugin-vue` 6, and vitest 5 must move with `@vitest/coverage-v8` 5. Dependabot's per-package PRs fail `pnpm install --frozen-lockfile` on their own because of these peer constraints; bump the set together (done in PR #7).

## 2026-10-10: the domain entity is Task (renamed from Problem)

- Everything user-facing and internal uses "task": model `Task`, table `task`, columns `task_id` (association/worktree/agentrun/timelineevent), API `/api/tasks`, CLI `agentic task`, SPA routes `/task/:id`. `db._migrate_problem_to_task()` renames an existing database in place (table, FK columns, timeline messages) and must run before `create_all`, otherwise `create_all` would create an empty `task` table and orphan the data.

## 2026-10-10: Agentic (tasks + agents app) foundations

- Stack was chosen with the user: FastAPI + SQLModel/SQLite, Vue 3 + Vite + vite-plugin-pwa, single-user local-first, lightweight integrations (metadata/content pulled on demand, no OAuth).
- Harness abstraction is **ACP (Agent Client Protocol) over stdio** via the `agent-client-protocol` Python SDK. A harness is a `harness` table row (command + args); do not special-case individual agents in code. `opencode acp` and `pi-acp` both verified working.
- Data model centers on `Task`; external things are `SourceItem`s linked via `Association` (many-to-many). Worktrees and agent runs hang off a task; every change writes a `TimelineEvent`.
- Context refresh parses a JSON `{summary, actions}` out of the agent's reply and merges the actions into the task's checklist. Parse **only `message` events, never `thought`**: opencode interleaves them on the same stream, so concatenating both corrupts the JSON. Extraction must also salvage truncated JSON (models do hit output limits).

## 2026-10-10: ACP runner gotchas

- After the prompt turn completes, terminate the harness process (`process.terminate()` + bounded `wait`). Waiting for it to exit on its own hangs: `opencode acp` stays alive until stdin closes.
- `pkill -f "agentic --host"` matches the invoking shell's own command line and kills it. Kill the server by PID discovered from the listening port instead.
- The backend serves `backend/static` (the Vite build output) as the SPA; `frontend/vite.config.js` writes its build there directly.
- SQLite runs with `PRAGMA foreign_keys=ON`, but SQLModel/SQLAlchemy does **not** order ORM `session.delete()` calls to satisfy FK constraints. Deletes that touch parents must use explicit, ordered `session.execute(sa_delete(...))` statements (see `routers/tasks.py`).
- `opencode acp` turn latency is variable (10s to 60s+ for a one-word reply); do not treat a run that is still `running` after a minute as hung.
- Frontend is mobile-first below 760px: the sidebar becomes an off-canvas drawer toggled by `.topbar .menu-btn`. When adding a class that sets `display` on an element that also has `.btn`, scope it to `.topbar <class>` (or place it after `.btn`): `.btn { display: inline-flex }` otherwise wins on source order and the hidden element shows.
- Session links: OpenChamber opens a session at `<base>/?session=<id>` (web) or `openchamber://session/<id>` (native deep link); both are `base` + `openchamber_session_path`. The resume command lives on `Harness.resume_command` (a template), because the harness command (e.g. `pi-acp`) is not the CLI to resume with (e.g. `pi`).
- SQLModel's `create_all` only creates missing tables, it never adds columns. New columns on existing tables need `_ensure_columns()` in `db.py` (a plain `ALTER TABLE`), plus a backfill for seeded rows when a column gains a default.
- Two console scripts, two packages: `agentic` (the `agentic-cli` package in `cli/`) is the user client over HTTP; `agentic-server` (the `agentic` backend package in `backend/`) runs and inspects the server. A uv workspace at the repo root (`members = ["backend", "cli"]`, root `package = false`) installs both into one `.venv`; the root lists both as dependencies so a plain `uv sync` installs their console scripts. Run tests/lint from the repo root.
- `cli/src/agentic_cli/cli.py` is the cyclopts app whose global flags (`--api-url`, `--format`, `--timeout`) live on `app.meta.default`. Inside the launcher, `app(tokens)` returns the command's value instead of printing it, so the launcher must `return app(tokens)` or output is silently dropped.
- Cyclopts prints command return values through Rich: markup eats `[open]`-style text and the default width wraps long output (breaking piped JSON). The CLI pins a plain `Console(markup=False, soft_wrap=True)`.
- Concurrent `uv run` invocations against this project can re-sync the venv and kill a background server; run the server with `uv run --no-sync` (or the venv binary) when also running CLI commands.
- The repository picker is a **server-side** directory browser (`GET /api/fs/list`, `DirectoryPicker.vue`), not a browser file input: a browser `<input webkitdirectory>` never reveals absolute server paths. Browsing is confined to `settings.fs_root` (default `~`); the picker adds several folders via `POST /api/repositories/bulk`.
- Repository groups (`RepositoryGroup` + `RepositoryGroupMember`, plus nullable `Task.group_id`) name a set of repositories; the group's name/description/paths are injected into the context-refresh prompt by `build_context_prompt` so the agent knows which checkouts may be relevant. Deleting a group detaches tasks (sets `group_id` null); deleting a repository removes its group memberships. New columns on existing tables still need `_ensure_columns` (`task.group_id` was added that way).
- The frontend has a command palette (`CommandPalette.vue`, opened with Ctrl/Cmd+K from `App.vue`): it fuzzy-searches a mix of actions (new task, go to settings) and tasks, and navigates on Enter. Items carry a `run` callback supplied by `App.vue`. On a task page it adds a "This task" section whose items call `store.focusField` (set by `TaskView`), and `EditableText`/`SearchSelect` expose `activate()` so the palette can jump straight into editing a field.
- App settings (`setting` table, overridden on the Settings page) include `editor_url_template`; `WorktreesPanel` renders an "Open in editor" button per worktree that opens it with `{path}` substituted (the path keeps its leading slash, so use `vscode://file{path}`). The frontend loads effective settings into `store.settings`.
- Focus hints: press `f` (only when not typing) to set `store.hintMode`. `App.vue` scans `.main` for `a[href], button, input, textarea, select, [tabindex]` (skipping disabled controls and the transcript), assigns letters (`a..z`, then `aa..`), renders fixed-position badges, and focuses the matching control on keypress; `Esc` exits. This covers every control, buttons included, without per-field wiring.
- Task↔Repository is many-to-many (`TaskRepository`); `Task.repository_id` is gone from the model. `db._migrate_task_repositories()` moves old single values into the join table and nulls the column. SQLite cannot `DROP COLUMN` a column that carries a foreign key, so `task.repository_id` lingers in migrated databases, unused. Deleting a task or a repository removes the join rows; worktree creation defaults to one of the task's repositories and `_resolve_cwd` falls back to the task's first repository.
- An item's source (`slack`/`github`/`gdrive`/`url`/`note`) is inferred from the value by `infer_item_source` in `services.py`; the UI and CLI omit it (`ItemCreate.source` is optional). An explicit source still wins. Text that is not a URL (per `looks_like_url`: needs a scheme or a bare domain, and no spaces) is a `note`: `_upsert_item` moves it into `content` and leaves `url` null rather than storing a bogus link.
- The **Items** page (`ItemsView.vue`, route `/items`) lists every `SourceItem` with per-source filters and search; `ItemRead.task_ids` (populated by `_item_read` in `routers/items.py`) links each item back to the tasks that use it. Repositories, groups, and harnesses stay under Settings.
- Linking an item to a task from the Items page reuses the task-side endpoint (`POST /api/tasks/{id}/items` with `item_id`) rather than adding an item-side endpoint; the picker is a `SearchSelect` of the tasks the item is not yet linked to.
- Task creation can import a GitHub issue: `TaskCreate.github_url` makes `create_task` fetch the issue (via `ghx`), fill title/description, and link it as an item. The New task modal leads with a paste-the-URL field (`GET /api/github/issue?url=` gives a preview via `fetch_github_issue`) and keeps a filterable, number-descending issue list (`GET /api/github/issues`) under "or pick from a repository".
- All GitHub access goes through **`ghx`** (`ghx issue list`, `ghx issue view`, `ghx pr view`), never `gh`. ghx's `--json` is a boolean that emits the whole object (no field list), and the repo selector is the global `-R/--repo`. Its JSON field names match gh's (`number`, `title`, `state`, `author.login`, `labels[].name`, `url`, `body`).

- Never call `ghx cache` on a repository ghx has no completed cache for from a request path: it walks the entire history (every issue and PR with comments) and its resume state makes each retry start the walk again. `ghx repo list --json nameWithOwner,cachedAt` says which repositories are safe to refresh as a delta; `list_cached_repositories` in `services/github.py` wraps it.

## 2026-10-25: ty (the type checker) has three sqlmodel quirks

- A model attribute with a bare annotation and no `Field()` (e.g. `Task.title: str`) resolves to plain `str` under ty, so `select(Task.title)` fails `no-matching-overload`; wrap it as `col(Task.title)` (same for `Task.summary`).
- sqlmodel's generated `select` overloads stop at four positional entities. A five-or-more-column select cannot typecheck; add `# ty: ignore[no-matching-overload]` rather than splitting the query (agent_streams `_task_signature` deliberately keeps one cheap query for SSE polling).
- `session.get(Model, id)` returns `Model | None` and ty flags every attribute access on it, including in tests. Assign to a variable and `assert x is not None` first; this is the repo's established pattern.
- CI order matters: the Lint step runs first, so when it fails the format/type-check/test steps never run and their failures stay hidden. Run `ruff check`, `ruff format --check`, `ty check`, and prettier locally before pushing, not just pytest/eslint.

## 2026-11-01: test-suite leak convention and the CI flake it caused

- The backend suite shares one SQLite DB per pytest-xdist worker, so every test must delete the rows it creates; a leak poisons later tests in the same worker, and which tests collide depends on the worker split. This flaked CI for days with different victims (`test_associating_github_item_links_its_repository`, `test_item_fetch_auto_populates_people`).
- Two interactions to remember: leftover `repository` rows adopt a monkeypatched fake `detect_remote_url` on the next listing sync (so a later test's `_repository_for_item` match grabs the oldest row), and `upsert_person` matches existing people case-insensitively by name, so a leftover "Ada" hijacks a fetched author.
- The per-file standalone leak scan (run each file on a fresh DB, dump `repository`/`person` rows after) finds unconditional leakers but misses pair-interaction leaks; pair sweeps (file A then victim file in one process) catch those.

## 2026-11-01: resolving dependabot uv PRs when @dependabot rebase refuses

- `gh pr update-branch` pushes a merge commit to a dependabot branch, after which `@dependabot rebase` answers "PR has been edited by someone other than Dependabot". `@dependabot recreate` would work, but local resolution is faster: merge main into the branch, `git checkout origin/main -- uv.lock`, `uv lock --upgrade-package "pkg==version"`, commit, push.
- The pyproject dev-group lines (`ty`, `zensical` are adjacent) conflict instead of auto-merging, so check pyproject for conflict markers before committing; `uv lock` through a pipe (`| tail`) masks its parse errors, and a chain after a failed `git merge` aborts at the `&&`, leaving earlier steps undone.
- uv version matters: uv 0.10.4 rewrote the lock's `revision` from 5 to 3; self-update to latest (0.13.6 now) before regenerating locks. Each squashed dependabot merge changes main's uv.lock, so the remaining uv PRs go DIRTY one wave at a time; npm PRs auto-merge because their lock sections are disjoint.
- 2026-12-08: the DIRTY can be uv.lock-only. cyclopts (#123) conflicted on uv.lock alone (both pyprojects auto-merged) after three sibling bumps landed, no adjacent pyproject lines involved. The `@dependabot rebase` comment went from comment to green checks in about 2.5 minutes, and merge attempts during the post-merge UNKNOWN window fail transiently (retry after ~20s).

## 2026-11-08: ag-grid bumps land as a pair, and 36.3.0 is currently unmergeable

- ag-grid-community and ag-grid-vue3 must merge together, but 36.3.0 itself breaks the frontend grid tests in every combination (mixed pair: 3 failures; true pair: 33 across 4 files; 36.2.0: 12/12 pass). 36.3.0's new theme engine renders a different grid DOM (ag-styled-root + theme params, measurement containers with huge row heights), so rows never appear in tests. #33 was merged then reverted; #34 stays open until the grid tests or gridSetup.js theme wiring are updated (todo recorded).
- `pnpm install` after switching branches never downgrades packages the new lockfile dropped. Dependency-set verification in worktrees needs `rm -rf node_modules && pnpm install --frozen-lockfile`, or you measure a mixed set (this produced a false pass in a pre-flight and a false failure afterward on 2026-11-08).
- Five uv PRs squash-merged back-to-back with zero conflicts: uv.lock package blocks merge disjointly, so the 2026-11-01 DIRTY-wave ritual only bites when two bumps touch adjacent pyproject lines (ty/zensical).

## 2026-11-15: one ghx call covers several repositories, and the cached row carries the readiness facts

- ghx's list commands (`pr list`, `issue list`) accept `--repo` more than once, and `--json` then answers an object keyed by repository label (`owner/name` on github.com, `host/owner/name` otherwise); `--limit` applies per repository. `list_my_open_pulls` reads every registered repository in one call and only falls back to one call per repository when the batch fails, because ghx stops at the first repository it cannot read (a repository whose remote no longer resolves fails the whole call).
- A ghx older than these commits accepts several `--repo` flags but silently prints one repository's rows as a bare array, so a batch reply that is not an object must be discarded and re-read per repository rather than attributed to one of them.
- The `pr.list`/`issue.list` JSON-RPC methods still take a single `repo`, so the typed adapter in `services/shell.py` refuses a call naming several repositories and leaves it on `cli.run`; taking the first `--repo` value would have answered with one repository's rows as if they were all of them.
- The readiness columns (mergeability, closing issues, description edit time, head commit time) are ghx cache columns filled when a row is fetched, so rows cached before the ghx schema upgrade read empty until that repository's cache is refreshed: an empty mergeability value is a stale cache, not a pull request GitHub reports nothing for.

## 2026-11-15: the warm harness session is recorded and resumed, not reopened per API start

- A held model-list session is a real session in the agent's own store, so `agents/pool.py` records its id per harness in the non-overridable setting `harness_warm_session:<harness id>` (with the fingerprint and cwd it was opened for) and resumes it on the next start (`session/resume`, `session/load` for a harness like pi-acp that lacks resume). A changed harness or cwd, or a session the harness no longer has, opens a new one and records it; deleting a harness drops the record.
- The pool must never call `session/new` when a usable record exists: with `--reload` the API starts on every file save, and each start used to leave an unused session in opencode's store. Runs still open their own session per run, which is intended.

## 2026-11-15: vue and vue-router dependabot PRs interlock in pnpm-lock snapshots

- A pnpm-lock snapshot key carries the peer's resolved version (`vue-router@5.5.0(vue@3.5.44)`), so a vue bump re-keys the vue-router entry and a vue-router bump keys against vue's old version; two such PRs cannot both merge against each other's base and the second goes CONFLICTING on pnpm-lock.yaml alone (package.json auto-merges). The 2026-11-01 note that npm PRs merge back-to-back holds only for bumps that do not peer on each other.
- Wave order that worked: merge all non-interlocking PRs first, then merge the counterpart whose changed line main has not moved (vue 3.5.45 merged cleanly while vue-router was still 5.4.0), then comment `@dependabot rebase` on the last one and merge once its recreated branch's checks go green (about 2 minutes). A failed `gh pr merge` attempt does not poison the rebase, unlike `gh pr update-branch` (2026-11-01).
- 2026-12-01: this interlock is not a vue/vue-router special case: eslint 10.16.0 (#101) merged first and eslint-config-prettier 10.1.9 (#100) went CONFLICTING on pnpm-lock.yaml the same way. Treat any two frontend dev-dep PRs touching pnpm-lock in one wave as potentially interlocking; the same wave order plus rebase ritual resolved it (rebase comment to green rechecks took about 90 seconds).

## 2026-11-15: ag-grid 36.3.0 landed through #34; the breakage was column virtualization, not the theme engine

- The 2026-11-08 diagnosis was wrong about the mechanism: under jsdom the 36.3 grid rendered rows, cells, and renderer components fine; what changed is column virtualization, which now drops every column it cannot fit into a measured viewport width, and jsdom measures no width, so only the first few columns render. The far-right columns (State, Links, Actions) were the failing assertions. The three list grids now pass `suppressColumnVirtualisation`, which costs nothing at their size (8-12 narrow columns).
- ag-grid-vue3 36.3.0 depends on ag-grid-community 36.3.0, so bumping vue3 alone leaves two community copies (the app's direct 36.2.0 plus vue3's nested 36.3.0), and modules registered on the app's ModuleRegistry never reach the grid. A vue3 bump PR must move the community specifier in the same change; #34 carries both since dependabot only bumps one.
- Dependabot rebased #34 onto main before the fix landed (the branch conflicted with the 2026-11-15 merge wave), and the rebase commit's CI run failed exactly as the mixed pair should; pushing the fix commit on top made CI green.

## 2026-11-17: a red main fails every PR in a dependabot wave

- The whole first daily wave (#50-#54, five uv bumps) failed the same Python check because main had been red since 2026-11-16: three `ty` errors from `number: object` annotations breaking `int(number)` calls in the PR-review code. The bumps themselves were clean. When every PR in a wave fails one check, check main's CI before diagnosing the PRs.
- Fixing main does not green the PR branches (they carry the broken base), so `@dependabot rebase` each and merge once the recreated runs pass. A PR's mergeability flips to UNKNOWN right after a squash merge lands on main; that is GitHub recomputing, and the merge succeeds on retry a few seconds later.

## 2026-12-02: ghx stores bot authors as plain logins

- `ghx pr list --author "app/dependabot"` matches nothing even with the PRs cached: ghx's cache stores the author login as `dependabot` (type Bot), while gh's live API reports the same author as `app/dependabot`. Filter ghx by the plain login.

## 2026-12-07: test_scheduler_runs_due_tasks_once is a minute-boundary flake

- The test seeds `next_run_at = utcnow() - 1min` on a `* * * * *` task; `create_run` recomputes `next_run_at` with croniter to the next minute boundary. If the test body (about 0.2 s) straddles that boundary, the second `run_due_once()` finds the task due again and `assert == 0` fails with `assert 1 == 0`. Roughly a 0.3% flake per run; it hit #114 (dompurify, frontend-only) at 07:47 UTC on 2026-12-07 and a `gh run rerun --failed` went green. On failure in a future wave: rerun the failed job, do not diagnose the PR.
- Do not "verify" it locally with `pytest backend/tests/test_schedules.py::test_scheduler_runs_due_tasks_once`: run standalone, `_clear()` executes before any test has created the tables and it fails with `no such table: scheduledtaskrun`, a false failure that looks like the real one. Reproduce with a script that calls `create_db_and_tables()` first (or run the whole file), with a fresh `AGENTIC_DATA_DIR` so the real `~/.agentic` DB is untouched.

## 2026-12-14: ag-grid 37.0.0 pair passes all tests but breaks the PWA build

- The true pair (community and vue3 both at 37.0.0, verified on a scratch worktree with a fresh `pnpm install`) passes all 1231 frontend tests; the red CI on #134/#135 was only the mixed-pair split, not 37.0.0 itself. The real blocker is bundle size: the pair grows `assets/index-*.js` from 1,994 kB to 2.14 MB, over vite-plugin-pwa's default 2 MiB workbox precache limit, so `pnpm run build` fails with `PLUGIN_ERROR` telling you to configure `workbox.maximumFileSizeToCacheInBytes`.
- Before merging the pair: raise `maximumFileSizeToCacheInBytes` in the PWA config (or split the vendor chunk). Then merge #135, let dependabot rebase #134 onto the new main, and merge it once the recreated run goes green.

## 2026-12-14: agent-client-protocol 1.1.0 is an API break, not a safe bump

- #97 fails the Python check with real `ty` errors, not the scheduler flake: `acp.schema` no longer exports `ConnectMcpResponse`/`DisconnectMcpResponse`, the `mcp_message` override no longer matches the base class, and `AgenticClient` gained abstract members so the repo's client cannot be instantiated. The backend ACP code needs adaptation (roughly the MCP connect/disconnect response types and the client's abstract surface) before the PR can merge.

## 2026-12-18: croniter 8.0.0 merged on green CI alone; fastapi hit the uv.lock rebase ritual

- The 2026-12-18 wave merged #151/#152/#153/#154/#155/#156 with main green on the final squash. croniter 8.0.0 (a major release that changed expression semantics) needed no scheduler code: the backend suite covers the scheduler and stayed green, so a major croniter bump is mergeable on green CI alone.
- #154 (fastapi) went conflicting on uv.lock right after #152's requirement bump landed; the usual `@dependabot rebase` re-created the branch, checks passed in about 2 minutes, and the second merge attempt succeeded. Consistent with the 2026-11-01 and 2026-12-08 notes.
- Blockers unchanged: #97 (agent-client-protocol 1.1.0 needs client/pool code), #149 (jsdom pointer-capture CI break), #134/#135 (ag-grid 37 pair needs the PWA maximumFileSizeToCacheInBytes raise first).

## 2026-12-15: jsdom 31.2.0 breaks CI with an unhandled pointer-capture error, not a test failure

- #139 (jsdom 31.0.1 -> 31.2.0) fails deterministically (rerun confirmed): vitest reports 80/80 test files passed but exits 1 on one uncaught exception, `NotFoundError: No active pointer with the given id (0) is found`, originating in `src/__tests__/graphsView.test.js` (last test: "lays out as steps are removed when that mode is chosen").
- jsdom 31.2 makes pointer-capture APIs throw for an inactive pointer id instead of silently ignoring them; the dispatch pattern from the 2026-10-15 note (`el.dispatchEvent(new PointerEvent(...))`) is what now trips it. Merging needs a test or app fix (capture guards or a valid pointerId), not a rebase.
- Merge wave 2026-12-15 landed #136/#137/#138/#140/#141/#142; #142 and #136 needed the standard `@dependabot rebase` (ty/zensical pyproject adjacency, eslint/eslint-config-prettier pnpm-lock interlock).
- 2026-12-17: jsdom 31.3.0 (#149) fails CI with the identical unhandled pointer-capture error, so the blocker persists across 31.x; no jsdom PR merges until the test/app fix lands. The same wave squash-merged cyclopts (#150) and sse-starlette (#148) back-to-back despite both touching uv.lock and backend/pyproject.toml, with no rebase needed.
- 2026-12-20: the fix landed on the #149 branch (try/catch around `setPointerCapture` in `GraphEditor.vue`: jsdom throws where `?.` only guards a missing method) and #149 merged green. Future pointer-capture call sites need the same guard under jsdom 31.x; optional chaining is not enough.
