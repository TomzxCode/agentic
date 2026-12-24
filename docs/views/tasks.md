# Tasks

The task list at `/` is the app's home page: everything still in flight, one row per task.

![The task list, with tag, person, and status filters, upcoming deadlines, and the tasks](../assets/views/tasks.png)

## Problem

You have more work than you can hold in your head, spread across repositories, people, and dates.
The list answers "what is still open, and what should I look at next" without you opening each task.
It narrows by search, project, status, priority, tag, person, repository, group, executor, model, requester, deadline, and deferral state, sorts by the field that matters, and surfaces the deadlines coming up.

Done and archived tasks stay out of the way by default.
Their status badges still count them, so you can pull either back into view in one click.

## How to use it

### The page, top to bottom

| Section | What it shows |
| --- | --- |
| `Filters` pop-up | Search over title, description, and summary, plus multi-select chip rows for projects, tags, people, statuses, priority, repository, group, executor, model, requester, deadline (`Overdue`, `Due soon`, `No deadline`), and deferral state (`Waiting`, `Snoozed`). The button carries the number of selected filter values. |
| `Display` pop-up | `Group by`, `Sub group by`, `Sort by` with a direction button, and the ordered list of task row columns with show/hide checkboxes and drag grips to reorder. |
| `Upcoming deadlines` | A `Within` window and the tasks due in it, overdue first. Hidden while a status filter is active. |
| Bulk bar | Floats at the bottom of the page once you tick a row: `N selected`, `Set status…`, `Set priority…`, `Set project…`, `Add tags…`, `Remove tags…`, `Apply`, `Clear`, `Delete`. |
| Task table | One table with the enabled columns as table columns in their chosen order; grouping adds a spanning heading row with a count for each group, and sub-grouping adds an indented heading row inside each group. The table scrolls sideways on a phone. |

### Filters and grouping

The `Filters` pop-up searches over title, description, and summary, plus multi-select chip rows for project, priority, repository, group, executor, model, requester, deadline, and deferral state. Options that only some tasks use appear when a task uses them.
Every filter is multi-select: click any number of values in a row to match any of them (OR), click an active value again to remove it, and use the row's `All`, `Anyone`, or `Any …` button to clear that row.
Each filter row has its own text box to narrow the visible options by label (case-insensitive); a selected value keeps filtering even while its option is hidden by the search.
The tag row is `All` plus one chip per tag in use, with its count, and only appears when at least one task carries a tag.
The person row is `Anyone` plus one chip per person linked to an in-flight task, with their count.
The status badges show one badge per configured task status, each with its emoji, label, and count; edit the list under [Settings](settings.md#task-statuses).
The pop-up closes on an outside click, `Esc`, or `Done`, and `Clear filters` clears every filter at once.

`Display` opens the grouping, sorting, and column options.
`Group by` offers `None`, `Status`, `Priority`, `Person`, `Tag`, `Repository`, and `Project`.
`Sub group by` offers the same fields (except the primary one) and splits each group into subgroups inside the same table; the subgroup resets if the primary grouping switches to the same field.
A task that carries several people or tags appears under each of them.
`Repository` groups by a task's first repository only, so a task spanning several repositories shows up once.
`Project` groups by the task's project; every task belongs to one, so there is no unassigned group.
Groups sort `Urgent` to `Low` by priority, and an empty `No …` group sorts last.
Tasks sort within each group by the selected `Sort by` field and direction; the default is updated newest first.
`Sort by` offers `Updated`, `Created`, `Priority`, `Status`, `Deadline`, and `Title`, and the direction button toggles ascending and descending.
Missing dates and deadlines sort last in either direction, and status order follows the configured status list.

The `Columns` list chooses which task table columns appear (`Status`, `Priority`, `Title`, `Project`, `Executor`, `Model`, `People`, `Deadline`, `Waiting / snooze`, `Age`, `Next item`, `Tags`) and their left-to-right order.
Drag a column's grip to reorder it, and use `Reset columns` to restore the default order and visibility.

Click one or more status badges to filter by those statuses and click each again to clear it.
Click a tag chip or a person chip on a card to add it to the same filter the tag and person rows apply.
Separate filters combine with AND, so a tag plus a person plus a status plus a priority narrows to tasks that satisfy all of them.

The counts tell you what a filter would show, not what it currently shows.
The status badges ignore the status filter but respect the other filters.
The deadline and deferral options count tasks in the current status scope that match the other filters.

### Changing tasks in place

| Control | What it does |
| --- | --- |
| Status icon on a row | Opens the status picker. Saves immediately. |
| Priority icon on a row | Opens the priority picker. Saves immediately. |
| Row checkbox | Starts a bulk edit. |
| `Apply` in the bulk bar | Sends the chosen status, priority, project, and tag additions and removals for every selected task. |
| `Delete` in the bulk bar | Deletes every selected task after a confirmation, including its runs and worktrees. |

Inline status and priority changes show first and roll back with an error toast if the save fails.
Selecting a bulk project switches the status picker to that project's status list.
Moving a task to a project whose statuses lack its current status moves it to that project's first in-flight status.
Selection is dropped whenever you change a filter, so a bulk edit never reaches a row you can no longer see.

### Keyboard shortcuts

These work anywhere in the app.

| Keys | Action |
| --- | --- |
| `Cmd/Ctrl+K` | Open the command palette, which fuzzy-searches actions and tasks. |
| `Cmd/Ctrl+N` | Open the new-task form. |
| `Cmd/Ctrl+B` | Hide or show the sidebar. |
| `f` | Turn on focus hints, which letter every control on the page. `Enter` confirms, `Backspace` undoes, `Esc` exits. |
| `Esc` | Close the palette or the open modal. |

### What persists

Grouping is remembered on the device, under `agentic.taskGroup`, and the sub-grouping under `agentic.taskSubGroup`.
Sorting is remembered on the device too, under `agentic.taskSortBy` and `agentic.taskSortDir`.
The shown task row columns and their order are remembered under `agentic.taskColumns`.
The search, status, priority, tag, person, repository, group, executor, model, requester, deadline, and state filters are in memory only and reset when you reload.
The deadline window is not remembered either.

### Good to know

- Tasks without a deadline stay last whichever way deadline order is toggled.
- There is no Refresh button: the list reloads when you navigate back to it.
- `Select every shown task` lives inside the bulk bar, so it only appears after you tick one row.

## CLI and agent interface

Everything the page reads is one endpoint, and the writes map onto the task commands.

| Operation | CLI | HTTP |
| --- | --- | --- |
| List and filter tasks | `agentic task list --status open --project <project> --tag bug --q "ingest"` | `GET /api/tasks?status=&project_id=&tag=&q=` |
| Upcoming deadlines | `agentic task deadlines --within-days 30` | `GET /api/tasks/deadlines` |
| Change a status | `agentic task update <task> --status done` | `PATCH /api/tasks/{id}` |
| Change a priority | `agentic task update <task> --priority 2` | `PATCH /api/tasks/{id}` |
| Change the executor or model | `agentic task update <task> --harness-id opencode --model zai/glm` | `PATCH /api/tasks/{id}` |
| Edit many tasks at once | none | `POST /api/tasks/bulk` |
| Delete many tasks at once | none | `DELETE /api/tasks/bulk` |
| Ways to narrow the list | `--status`, `--project`, `--tag` (repeatable, AND), `--q` | same as query parameters |

`--tags` on `agentic task create` and `agentic task update` sets the whole tag list, so an agent replaces tags rather than adding one.
Grouping, the deadline window, and the client-side filters (search, priority, person, repository, group, executor, model, requester, deadline state, deferral state) have no server equivalent.

## Related

- [Projects](projects.md) for the project list and `agentic project` commands.
- [Task](task.md) for the Project property and creating a GitHub issue from a task.
- [Stack](stack.md) for the ordered queue of the same in-flight tasks.
- [How to use the focus stack](../how-to/use-the-focus-stack.md).
- [CLI reference](../reference/cli.md) for the full `agentic task` surface.
