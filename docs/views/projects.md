# Projects

`/projects` is the list of projects tasks can belong to.

## Problem

A developer juggling several initiatives needs a way to keep the tasks of each one together without stuffing that grouping into tags or repository groups.
A project is a top-level grouping for work: a task belongs to at most one project, and the list shows how many tasks each project holds.
A project can be associated to one or many repositories, listed on its card and picked when the project is edited.
A project can also name a default executor and model.
New tasks created in the project keep their own executor and model null, so they inherit the project defaults instead of copying them.
Changing the project defaults therefore updates every inheriting task.

Each project also carries its own task status list.
A new project starts from the app's current status settings; the list can be edited, reordered, added to, and trimmed per project.
Tasks in the project use that project's statuses for labels, icons, pickers, closed-state rules, and validation.
Every task belongs to a project; creating a task without `project_id` is refused, and a task's project cannot be cleared.
A project with tasks cannot be deleted: move or delete its tasks first.
A status still used by a task in the project cannot be removed until those tasks move off it.

## How to use it

### The list (`/projects`)

- The new-project form only takes a name and an optional description; default executor, default model, associated repositories, and task statuses are configured later in the project's edit view.
- Each project card shows its name, description, default executor and model badges, repository count, associated repository names, and task count, with `Tasks`, `Edit`, and `Delete`.
- `Tasks` opens the task list filtered to that project.
- `Edit` opens the project's edit view (`/projects/{id}`) for the name, description, default executor, default model, associated repositories, and task statuses seeded from the current app statuses; use `Add status`, `↑` / `↓`, `✕`, and the emoji, label, and `Closed` controls to shape the list, then `Save` updates the project and returns to the list.
- `Delete` removes an empty project after confirmation; a project with tasks refuses deletion until its tasks are moved or deleted.

Deleting a project never deletes its tasks.
A task can override the project executor or model on its own page; clearing the override makes it inherit again.
Done and Archived are required in every project because the stack, process view, and cycle-time metrics depend on them.

## CLI and agent interface

| Operation | CLI | HTTP |
| --- | --- | --- |
| List projects | `agentic project list` | `GET /api/projects` |
| Read one project | `agentic project get <project>` | `GET /api/projects/{id}` |
| Create | `agentic project create "Atlas" --description "the map" --harness-id opencode --model zai/glm --repository-ids <repo>` | `POST /api/projects` |
| Update | `agentic project update <project> --name "Atlas v2" --model zai/glm --repository-ids <repo>` | `PATCH /api/projects/{id}` |
| Clear defaults | `agentic project update <project> --clear-harness-id --clear-model` | `PATCH /api/projects/{id}` with `null` |
| Clear repositories | `agentic project update <project> --clear-repository-ids` | `PATCH /api/projects/{id}` with `{"repository_ids": []}` |
| Delete | `agentic project delete <project>` | `DELETE /api/projects/{id}` |
| List a project's tasks | `agentic task list --project <project>` | `GET /api/tasks?project_id=<project>` |

## Related

- [Tasks](tasks.md) for the project filter, grouping, and column.
- [Task](task.md) for the task page's Project property.
- [CLI reference](../reference/cli.md) for the `project` commands.
