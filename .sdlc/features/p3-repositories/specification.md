---
title: "Repositories and directory picker"
status: done
session_link: "http://localhost:10000/?session=ses_ed778bb8affeJQ6f9Tkxe4MjUl"
---

# Specification: Repositories and directory picker

## Overview

Repositories are served by `routers/repositories.py`, and the picker by `routers/fs.py`.
`services.py` provides `detect_remote_url`, `detect_default_branch`, and the git helpers; worktree removal on repository delete reuses `remove_worktree`.

## Architecture

```mermaid
flowchart LR
    C[Client / SPA] --> RP[routers/repositories.py]
    C --> FS[routers/fs.py]
    RP --> SVC[services: git detect/remove]
    RP --> DB
    FS --> CFG[settings.fs_root]
    DB[(Repository, Worktree)]
```

## Data Models

### Repository

| Field | Type | Constraints | Description |
|---|---|---|---|
| id | string | PK | Repository id |
| name | string | not null | Display name (defaults to folder name) |
| path | string | not null | Absolute path |
| remote_url | string | nullable | Detected origin |
| default_branch | string | nullable | Detected branch |

## API Contracts

The normative contract is in [`api.yaml`](api.yaml) once written; the table below is the summary.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/repositories | List repositories |
| POST | /api/repositories | Register one repository |
| POST | /api/repositories/bulk | Register several, with per-path errors |
| GET | /api/repositories/{id} | Read one |
| DELETE | /api/repositories/{id} | Remove one and its worktrees |
| GET | /api/fs/list | Browse the server filesystem |

## Sequences

### Register a repository by path

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as repositories router
    participant S as services
    participant DB as SQLite
    C->>R: POST /api/repositories {path}
    R->>R: resolve path, require .git
    R->>S: detect_remote_url, detect_default_branch
    R->>DB: upsert repository
    R-->>C: 201 RepositoryRead
```

## Technical Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Detection | `git remote get-url origin` and `origin/HEAD` | Avoids asking the user for metadata |
| Bulk add | Loop and collect errors | One bad path should not block the rest |
| Picker | Server-side `GET /api/fs/list` | A browser file input cannot reveal server paths |
| Repository delete | Remove worktrees and associations first | Foreign keys are enforced |

## Risks and Unknowns

1. Repository paths are machine-specific; the database is not portable across machines.
2. Browsing is confined to `AGENTIC_FS_ROOT`; setting it to `/` opens the whole filesystem.

## Out of Scope

- Cloning repositories; only existing local checkouts are registered.
- Per-repository credentials.
