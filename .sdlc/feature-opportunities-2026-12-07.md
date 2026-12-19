---
date: "2026-12-07"
repository: "TomzxCode/agentic"
scope: "whole project"
since: "2026-09-08"
goals_present: true
status: complete
---

# Feature Opportunities — TomzxCode/agentic

**Date:** 2026-12-07
**Scope:** whole project
**Signals window:** issues/PRs since 2026-09-08
**Strategic context:** goals.md present, roadmap.md absent (alignment scored against `.sdlc/context/goals.md` and the `.pdlc` vision's 12-month outcomes)

## Summary

- Opportunities surfaced: 8 (8 new, 0 recurring, 0 already requested)
- Top dimension: adjacent expansion
- Top score: 41.6 — FO-1, show what an agent run changed in its worktree

## Ranked Opportunities

| Rank | ID | Opportunity | Dimension | Evidence | R | I | C | A | Effort | Score | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | FO-1 | Show what an agent run changed (worktree diff in the run view) | Usage asymmetry | `routers/agent_streams.py:69` streams a transcript; `WorktreesPanel.vue` offers "Open in editor"; no diff surface anywhere (grep `diff` in `TaskView.vue`/`AgentPanel.vue`: unrelated hits only) | 8 | 4 | 1.0 | 1.3 | 1 | 41.6 | new |
| 2 | FO-3 | One search across tasks, items, notes content, people, and events | Usage asymmetry | `CommandPalette.vue` fuzzy-searches actions and tasks only; `ItemsView.vue` and the events page each search their own store; no FTS table in `backend/src/agentic` (grep `fts`: none) | 8 | 4 | 0.8 | 1.0 | 1.5 | 21.3 | new |
| 3 | FO-2 | Outbound notifications and a daily brief (deadlines, finished runs, SLO breaches) | Adjacent expansion | Webhooks are inbound only (`routers/webhooks.py`, README: "a named inbound URL"); the inbox recomputes on read (`routers/inbox.py`); the tray only opens/pops the stack (`launcher/`); no web push in the frontend (grep `WebPush`: none) | 9 | 5 | 0.9 | 1.5 | 3 | 20.25 | new |
| 4 | FO-8 | Phone quick capture: PWA share target | Adjacent expansion | The app is an installable PWA (vite-plugin-pwa); no `share_target` in the manifest (grep `share_target`: none); the vision names "the whole loop works from a phone" | 4 | 2 | 0.8 | 1.5 | 0.5 | 19.2 | new |
| 5 | FO-6 | Export and scheduled backup of the tracker's data | Adoption blocker | No export endpoint in the API sketch; no export command in `cli/src/agentic_cli/commands/`; the schedules docs use `make backup` as a placeholder example, nothing first-class exists | 5 | 3 | 1.0 | 1.2 | 1 | 18.0 | new |
| 6 | FO-4 | Store file attachments on a task (screenshots, PDFs, logs) | Surface gap | Items hold a URL, a pasted text body, or a path whose preview is "read live when opened and never stored" (README, Items); no upload endpoint exists (grep `upload` in `routers/`: none) | 7 | 4 | 0.9 | 1.2 | 2 | 15.1 | new |
| 7 | FO-5 | Agent spend and run-health rollup (tokens per task, model, day; failure rate) | Adjacent expansion | Usage events are recorded per run (`agents/runner.py:215-217` publishes `type: "usage"`; `models/agents.py:97`); no router or metric aggregates them (grep `usage` in `routers/*.py` and `metrics.py`: none); MetricsView covers autonomy and yield only | 6 | 3 | 0.9 | 1.2 | 1.5 | 13.0 | new |
| 8 | FO-7 | First-class recurring tasks (a schedule that creates a task with fields) | Comparative gap | Schedules run shell commands (`routers/schedules.py`); a recurring task is reachable only by hand-building schedule → execution graph → `agentic stack push` command-node plumbing; no `recurring` code exists (grep: none) | 5 | 3 | 0.8 | 1.0 | 1.5 | 8.0 | new |

## By Dimension

### Usage asymmetry (2)

- **FO-1 — Show what an agent run changed in its worktree**
  - **Value:** answer "what did the agent change" without opening the checkout.
  - **Evidence:** the run view streams the transcript (`GET /api/runs/{id}/stream`) and worktrees have "Open in editor" links, but no page shows `git status`/`git diff` for a run's worktree.
  - **Alignment:** directly serves the vision's "resume any task in under a minute".
  - **Suggested next step:** `/create-needs-assessment` is unnecessary; the gap is visible in the UI. Design the surface (diff panel per run, per-file editor links), then implement.
- **FO-3 — One search across tasks, items, notes content, people, and events**
  - **Value:** "where did I read that" is answered in one place instead of four searches.
  - **Evidence:** the command palette, the items page, and the events page each search their own store; the backend has no full-text index.
  - **Alignment:** neutral; a usability win that compounds with data volume.
  - **Suggested next step:** `/create-needs-assessment` (scope matters: titles-only versus stored item content, and FTS5 versus client-side).

### Adjacent expansion (3)

- **FO-2 — Outbound notifications and a daily brief**
  - **Value:** the moments that need the user (deadline due, run finished, review SLO breached, parked task returning) reach the phone or Slack instead of waiting for a page open.
  - **Evidence:** every signal already exists (inbox suggestions, deadlines, review SLO, stack returns) but nothing leaves the app: webhooks are inbound-only, the tray only opens the stack page, the PWA has no push.
  - **Alignment:** directly serves two vision outcomes: "always knows what is in flight" and "the whole loop works from a phone".
  - **Suggested next step:** `/create-needs-assessment` (channel choice is a real decision: web push, Slack DM via the existing poke machinery, or both).
- **FO-8 — PWA share target for quick capture**
  - **Value:** share a URL or text from any phone app into a new task or item.
  - **Evidence:** installable PWA today; no `share_target` in the manifest.
  - **Alignment:** serves the phone-loop outcome; tiny effort.
  - **Suggested next step:** `/create-issue` (small, well-understood).
- **FO-5 — Agent spend and run-health rollup**
  - **Value:** see what delegation costs and which runs fail or stall, without querying SQLite by hand.
  - **Evidence:** usage events are persisted in run streams but no endpoint aggregates them; the metrics page tracks the change lifecycle only.
  - **Alignment:** supports the "touchless majority, measured" outcome with a cost dimension.
  - **Suggested next step:** `/create-needs-assessment` (decide whether cost per token is in scope or just counts).

### Adoption blocker (1)

- **FO-6 — Export and scheduled backup**
  - **Value:** the local-first history survives a bad disk or a schema migration.
  - **Evidence:** data lives in one SQLite file under `~/.agentic`; nothing in the app or CLI produces an export or a guided backup.
  - **Alignment:** local-first positioning makes data ownership a promise; today the promise is implicit.
  - **Suggested next step:** `/create-issue` (small: an `agentic export` command plus documented snapshot guidance).

### Surface gap (1)

- **FO-4 — Stored file attachments on a task**
  - **Value:** hand the agent evidence (screenshot, PDF, log) that survives the file moving or being deleted.
  - **Evidence:** items store a URL, pasted text, or a path whose preview is read live and never stored; there is no upload path.
  - **Alignment:** serves current-context quality, which the resume-time outcome depends on.
  - **Suggested next step:** `/create-needs-assessment` (storage layout under `~/.agentic` and what context refresh does with a non-text file).

### Comparative gap (1)

- **FO-7 — First-class recurring tasks**
  - **Value:** "prep release notes every Monday" without wiring schedule → graph → command-node plumbing.
  - **Evidence:** schedules run shell scripts; execution graphs can create tasks only through an `agentic` command node; no recurring-task concept exists.
  - **Alignment:** weak; it is a convenience over composable primitives that already exist.
  - **Suggested next step:** `/create-roadmap` candidate, not immediate.

## Already requested (not re-proposed)

None. The repository has no open issues.

## Recommended Next Steps

| Rank | Opportunity | Next step |
|---|---|---|
| 1 | FO-1 | Design the run diff surface, then implement (evidence is code-only, no validation needed) |
| 2 | FO-3 | `/create-needs-assessment` (search scope decision) |
| 3 | FO-2 | `/create-needs-assessment` (channel decision), then `/create-issue` |
