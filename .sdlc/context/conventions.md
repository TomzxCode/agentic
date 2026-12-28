<!-- session_link: http://localhost:10000/?session=ses_ed778bb8affeJQ6f9Tkxe4MjUl -->
# Conventions

## Naming

- **Files:** Python modules are `snake_case.py`; Vue components are `PascalCase.vue`; other frontend JS modules are `camelCase.js` (`cycleTime.js`, `gridSetup.js`), frontend tests are `*.test.js` under `src/__tests__/`.
- **Variables:** `snake_case` in Python, `camelCase` in JavaScript.
- **Functions / Methods:** `snake_case` in Python, `camelCase` in JavaScript; FastAPI route functions are verbs (`list_tasks`, `create_run`).
- **Classes:** `PascalCase` in Python and JavaScript; SQLModel tables are singular nouns (`Task`, `SourceItem`, `AgentRun`).
- **Constants:** `UPPER_SNAKE_CASE` (`HARNESS_PRESETS`, `CONTEXT_INSTRUCTIONS`, `SESSION_LINK_KEYS`).
- **Database:** table names are the lowercased class name; columns are `snake_case`; foreign keys are `<entity>_id`.

## Directory Structure

- `backend/src/agentic/`, the FastAPI app. Wiring and cross-cutting modules, one concern per file: `main.py` (app wiring), `config.py`, `db.py`, `crud.py` (shared CRUD helpers, including `get_or_404`), `events.py`, `links.py`, `provenance.py`, `jobs.py`, `stack.py`, `schedules.py`, `metrics.py`, `inbox.py`, `refresh.py`, `ghx_cache.py`, `graphs.py`, and the `*_store.py` modules (`settings_store.py`, `decisions_store.py`, `feedback_store.py`, `review_store.py`).
- Domain packages, each imported by its defining submodule (the `__init__.py` files carry docstrings only, no re-export barrels): `models/` (SQLModel tables, by domain), `schemas/` (request/response models, by resource), `services/` (`shell`, `git`, `names`, `parsing`, `github`, `slack`, `sources`, `prompts`, `managed_tools`), `agents/` (`harnesses`, `client`, `pool`, `runner`, `executions`), and `rpc/` (JSON-RPC 2.0: `protocol.py`, `methods.py`, `server.py`, mounted at `POST /rpc`).
- `routers/` holds one module per resource; a resource too large for one module keeps its sub-concern in a sibling (`task_writes`, `task_service`, `task_items`, `task_dependencies`, `items_refresh`, `agent_runs` + `agent_streams`, `people` + `people_service` + `people_links`, `reviews` + `review_findings`), all mounted from `main.py`.
- `backend/tests/` holds pytest tests, one file per area or module (`test_agents_harnesses.py`, `test_services_prompts.py`, and so on); shared fixtures live in `conftest.py` and `_*_helpers.py`.
- `cli/src/agentic_cli/` is the user CLI: `cli.py` (root app + launcher), `runtime.py` (context, output format, API client), `rpc_client.py` (JSON-RPC client), `render.py` (plain-text renderers), and `commands/` (one module per resource, each exposing `register(app)`), with tests in `cli/tests/`.
- `frontend/src/` is the SPA: `App.vue`, `main.js` (router), `store.js`, `api.js`, plus one `camelCase.js` helper module per area (`gantt.js`, `markdown.js`, `toolLinks.js`), with `views/`, `components/`, `composables/`, and `__tests__/`.
- `docs/` is the zensical documentation site (`make docs`), organized by Divio type: `tutorials/`, `how-to/`, `reference/`, `explanation/`.
- `.sdlc/` holds SDLC artifacts (context, features, knowledge, templates).

## Coding Standards

- Python targets 3.12+ and uses type hints throughout.
- Use `structlog` for logging (`log = structlog.get_logger(__name__)`); do not use the stdlib logging module directly for app events.
- Ruff lint (E, F, I, UP, B, SIM) and format, line length 120, with `B008` ignored for FastAPI `Depends`.
- Types are checked with ty (`make typecheck`, `uv run ty check`). SQLModel columns used in query expressions are wrapped with `col(...)` so they type as columns, and bulk deletes/updates use `session.exec()` (not the deprecated `session.execute()`).
- Keep `__init__.py` files minimal; do not use `__all__` in them.
- SQLite enforces foreign keys, so deletes that touch parents use explicit, ordered `session.execute(sa_delete(...))` statements rather than relying on ORM cascade ordering.
- SQLModel's `create_all` (`db.create_db_and_tables`) only creates missing tables and never adds columns; add new columns in `db._ensure_columns()` and backfill seeded rows.
- Never mutate a JSON column dict in place, SQLAlchemy emits no UPDATE for it; assign a fresh object back to the attribute and merge concurrent writers (`_merged_state` in `graphs.py`).
- Blocking work (subprocess, network) runs off the event loop via `anyio.to_thread.run_sync`.
- The CLI prints through a plain Rich `Console(markup=False, soft_wrap=True)` so `[open]`-style text stays literal and piped JSON is not wrapped.

## GitHub and ghx

- The ghx cache pass in `ghx_cache.py` (every `ghx_cache_refresh_interval`, 15 minutes by default) is what keeps every GitHub page current. No page load, CLI command, or agent action refreshes a repository's cache: pages read ghx's cache, so a read never waits on a delta fetch (or starts a whole-history walk). The one exception is the Settings page's `Force refresh` button (`POST /api/settings/ghx-cache/refresh`), which runs that same pass by hand and waits for it. A new feature that needs fresher GitHub data reads the cache, waits for the next pass, or belongs in that pass rather than adding a request path.
- A read that spans several repositories repeats `--repo` on one `ghx pr list` / `ghx issue list` call instead of starting a process per repository (`list_my_open_pulls`). ghx answers such a call with an object keyed by repository label, so the caller maps the keys back to its repositories. ghx stops at the first repository it cannot read, so a read that must tolerate one bad repository falls back to listing each one on its own. The `pr.list`/`issue.list` JSON-RPC methods still take a single repository, so a multi-repository call stays on `cli.run` in `rpc`/`managed` mode (the typed adapter refuses to answer it with only the first repository's records).

## Testing

- Backend and CLI tests run in parallel across processes (`make test-backend`, `uv run pytest -q -n auto`); pass extra args through `COV` (`make test-backend COV="--cov=agentic ..."`).
- `backend/tests/conftest.py` points `AGENTIC_DATA_DIR` at a fresh temp dir per process (assigned unconditionally, not `setdefault`) and sets `AGENTIC_WARM_HARNESS_SESSION=0`, so no test spawns the real ACP harness pool.
- Monkeypatch the module where the symbol is used or defined (`monkeypatch.setattr(shell, ...)`), never the package.
- Frontend tests run with Vitest (`make test-frontend`) under jsdom with `pool: 'vmThreads'`; shared stubs (for example `ResizeObserver`) live in `src/test-setup.js`.
- Do not `vi.stubGlobal('location', ...)`; stub `RouterLink` through mount options instead.
- AG Grid applies row changes asynchronously, so a test that narrows rows waits on a `settleGrid()` helper (`flushPromises()` plus a short timeout) before asserting.

## Frontend and UI

- The web app is designed with mobile in mind: design and check screens at phone widths as well as larger viewports, so the app stays usable on a phone.
- Breakpoints are max-width based, with the primary one at 760px.
  Below 760px the sidebar becomes an off-canvas drawer toggled from the top bar, and secondary chrome (command palette trigger, keyboard hints, some nav) hides.
- Controls stay touch-friendly on small screens (icons carry `aria-label`s, buttons keep a comfortable tap size, and form fields use 16px text so mobile browsers do not zoom on focus).
- Respect mobile browser chrome and notches by accounting for `env(safe-area-inset-*)` in full-height or edge-anchored regions.
- The Settings icon is always last in the sidebar's default nav order (`SIDEBAR_NAV_ITEMS` in `frontend/src/sidebarNav.js`). Add a new page before `settings`, never after it. The user can still reorder the icons in Settings → Sidebar.
- The sidebar has two layouts, chosen per device in Settings → Sidebar (`agentic.sidebarLayout` in `frontend/src/sidebarLayout.js`): `full` (task list above the page icons) and `rail` (a thin column with only the icons, spread over the sidebar's full height). Below 760px the rail is the drawer itself: it opens as a narrow 56px icon strip, not the full-width task list. Rail mode hides the resize handle and keeps the saved width for when the full sidebar comes back.
- Card components compose: `EntityCard.vue` is the shared shell (slots for `title`, `lead`, `select`), and `TaskCard.vue` and `ItemCard.vue` wrap it instead of duplicating markup.
- AG Grid registration is shared: `components/gridSetup.js` registers the row-model, filter, and column-API modules once and exports the `gridTheme` mapped to the app's design tokens.
- Per-device UI preferences (sidebar state, grid column choices, status bar) persist in `localStorage`, not in user settings.
- List views needing a multi-select filter use the shared `ValuesFilter.vue` custom filter (`valuesFilter: ValuesFilter` in the grid's component definitions), because AG Grid's Set filter is Enterprise-only.
- On a phone, a `SearchSelect` made for repeated picks (multi-select, or one that keeps its list open for the next pick) opens as a bottom drawer: a backdrop, a titled sheet with a close button, and no autofocus in its filter so the keyboard does not cover the options. Status, priority, and waiting-on pickers pass the `drawer` prop to do the same despite being single picks; other fixed single picks keep the anchored popup.
- A `SearchSelect` in multiple mode lists its chosen values in a `Selected` section above the options, where tapping one removes it, and the list below offers only unchosen values; `Select all` takes the remaining options. The selected section and the options scroll together rather than the section staying pinned.
- Task statuses are user-configured in the `task_statuses` setting (value, label, emoji, closed), in display order. The SPA reads `store.statuses` and `statusLabel`/`statusEmoji`; never hardcode a status list. Labels and emoji are presentation, the value on a task is stable, and `done` and `archived` are required.
- Related option sets (status filters, queue scopes, PR facets, page tabs, range presets) share one `.pill-group` frame (`frontend/src/styles/controls.css`), whose segments wrap on narrow screens; the inbox tab strip is the one nowrap, horizontally scrolling group.
- Text fields, selects, and default buttons share one height (39px, 46px on phones), so a row that mixes them lines up; `.btn.sm` stays compact for secondary actions, and textareas size to their rows.
- Grid cell renderers resolve link components at setup time with `resolveComponent('RouterLink')` (see `RepositoriesView.vue`, `PeopleView.vue`).
- A table that becomes cards on a phone (My PRs, the task's PR list) hides its header, so every state cell carries a `data-label` attribute naming its column, rendered by a mobile-only `::before`. Never leave a card cell as a bare value such as `none` or `No`.
- On a phone, the task view's properties panel shows only the properties set on the task (Status and Priority always show, and links show when the task has linked tasks). A tap on its header reveals the remaining fields, and the header hides when every property is already set.
- The task view's Issue and PR modes list a task's linked items when it has more than one. The list and the selected item's panel are two separate views, never shown together: no selection shows only the list (never the first item), and a selection replaces the list with that panel plus a back control to the list. A task's pull requests use the same `.my-pulls-table` markup and columns as the My PRs page, with each row navigating to that pull request inside the task; issues keep a compact row. A repository name too long for its cell keeps its end visible (`…/agentic`) and elides the start, since the repository says more than its owner. The selection lives in the query (`?view=pr&item=owner/repo/42`), not in component state, so it is linkable and the back button moves between items while the page stays on the task; switching modes drops the selection. The list's state comes from one `GET /api/github/task/{id}` read, never a request per item. A pull request whose base branch is another listed pull request's head branch in the same repository stacks on it: the list groups a stack's rows together, tip first and the branch it all merges into last, and a narrow leading gutter (only present when the list has a stack, and with no visible header) draws the rail joining the rows. The branch names are not printed, since the row acts on the pull request, not its branch; the row's tooltip carries the head and base branches, and the stack's bottom row marks the trunk with a hollow node. The gutter drops out on a phone, where the list is cards.
- In the review queue, a step's result is the tint of its cell (green pass, red fail, amber needs a decision, blue informational), with no verdict text or emoji in the cell; the tooltip names the verdict, and each Surfaces token carries its own tint.
- A pull request's readiness vocabulary is shared by the task list and the My PRs table: status (open, draft, merged, closed), an individual reviewer assigned (a team-only request does not count), checks passing, open inline comment count, merge conflicts, a linked issue, an up-to-date description, and ready to merge. The description counts as up to date when it is non-empty and its last edit (or creation, when never edited) is not older than the latest commit. GitHub's `mergeStateStatus` decides readiness (`CLEAN` only); a failed mergeability read falls back to approved, green checks, and no open comments. The Blocker column shows `none` when nothing blocks the merge (a ready or already merged pull request), and otherwise the first blocker. Author-actionable blockers come first: `checks failing`/`checks pending`, then `comments open`, then `needs review`, then `no reviewer`; `draft`, `closed`, `conflicts`, `behind`, and `hooks` outrank those. GitHub's generic `BLOCKED` state is resolved from the row's own signals and only reads `branch rules` when none of them explains it. It never reads a bare `No`. A merged or closed pull request never reads `waiting on` a reviewer; it names only its approvers. ghx caches a pull request's mergeability, closing issues, description edit time, and head commit time, so these columns come from the cached `ghx pr list`/`pr view` record and need no separate GitHub read.

## Commit Messages

Conventional Commits: `<type>[(scope)]: <description>`, with the imperative mood and no trailing period.
Types seen in history: `feat`, `fix`, `refactor`, `docs`, `build` (dependabot bumps).
Scopes are lowercase and name the area touched, for example `feat(import):`, `feat(ui):`, `fix(items):`, `feat(timeline):`.

## Branching

`main` is the default and deployment branch; changes land through PRs (dependabot bumps open their own `dependabot/*` branches).
Agent worktrees created for a task use the branch `agentic/<slug-of-title>-<first-4-chars-of-task-id>`, for example `agentic/cli-driven-problem-2f43`.

## SDLC Documentation Style

- Write one sentence per line in markdown artifacts, so diffs stay small and reviewable.
- Use sentence case for headings, not title case.
- Prefer bullet lists and tables over prose paragraphs.
- Avoid em dashes; use commas or parentheses instead.
- Acceptance criteria are fenced `gherkin` blocks tagged with their requirement ID.
- Keep terminology consistent with `vocabulary.md`.
