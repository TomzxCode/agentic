# Process

`/process` reads the task pipeline as a production line: the queue at each station, the moves between them, and where a completed trip spends its time.

![The Process page: the production line, cumulative flow, bottlenecks, human waits, and cycle time](../assets/views/process.png)

## Problem

A count of open tasks says how much work exists, not where it waits.
Tasks sit in the backlog, move to in progress (rework included), park when blocked on a dependency or a human, wait to merge, and finish in done.
The Process page treats those stages as stations on a line and reports arrivals, completions, queue growth, cycle time, and the share of a trip each station consumes.
Every number comes from the status changes recorded in each task's timeline, so the page shows the history the app already keeps.

## How to use it

### The page

The header reads `Process` with a `Window (days)` selector (30, 90, 180, 365; default 90) and `Refresh`.
The window applies to every section.

### Production line

The drawing has seven stations: Backlog, In progress, Blocked, Blocked on human, Merging, Done, and Archived.
The number in a station is its current queue, and the number on an arrow is how many items took that move inside the window.
An edge with no moves keeps its line and hides its label.

Moves the drawing does not show, such as done back to backlog or a direct skip to archived, are listed under the diagram.

### Cumulative flow

One snapshot per day of every station's inventory.
A widening band is a queue forming; a narrowing one is work draining.

### Bottlenecks

The header states which station took the largest share of an average completed trip.
The bar splits that trip across stations, and each active station below shows its current count, arrivals, departures, a weekly inventory sparkline, and a trend of `Filling`, `Draining`, or `Steady`.
When nothing completed in the window, the section says so and still shows the queue pressure.

### Human waits

The two human-gated stations get their own section: `Blocked on human` and `Merging`.
It states how much of an average completed trip those waits took, and each row shows the current count, its share of a completed trip, and the median wait.
The numbers come from the task status changes, so a task counts here only while its status is one of those two.
When nothing completed in the window waited on a human, the section says so.

### On the line now

The tasks currently on the line (backlog, in progress, rework, blocked, blocked on a human, or merging), longest wait first, with each task's current station and how long it has been there.
Clicking a title opens the task page.
When nothing is on the line, the section says so.

### Cycle time

Five cards describe completed items: median, p90, mean (with fastest and slowest), the completed count, and flow efficiency.
Flow efficiency is the share of a trip spent in focused work, from the focus-stack sessions the server clips to each trip; `n/a` means there are no sessions to measure.

Below the cards, a histogram buckets completed trips by duration.
A spike on the right means old work landed all at once.

### Flow

- `Work in process` is the average number of items on the line.
- `Throughput` is completions per day over the window.
- `Implied cycle time` is Little's law (WIP divided by throughput), shown next to the observed median.
- `Backlog forecast` is the P50 and P85 date to clear the current backlog, from the observed completion rate. It reads `the line is clear` when nothing is waiting.

The weekly chart puts arrivals and completions side by side.
Where the window's arrivals stand now splits them into done, on the line, and archived.

### Where the time goes

Station waits of completed items: median and mean per station, and how many items visited it.
Only stations something actually waited in are listed.

### Good to know

- The page reads status changes from the task timeline, not a separate process log.
  A status change the timeline did not record is invisible here.
  The walk corrects its last station to the task's current status, so a task never appears in the wrong station at the end.
- A task status the app does not know falls back to the backlog.
  In review and rework count as in progress, blocked on a dependency counts as blocked, blocked on a human and merging are their own stations, and cancelled counts as archived.
  A custom status counts as in progress, or as archived when it is marked closed in [Settings](settings.md#task-statuses).
- The window options are 30, 90, 180, and 365 days; the API accepts 1 to 730.
- Nothing polls: the report loads on mount, when you change the window, and when you press `Refresh`.
- The report is read-only; station moves happen on the task page.

## CLI and agent interface

| Operation | CLI | HTTP |
| --- | --- | --- |
| Read the process report | none | `GET /api/process?days=90` |

The endpoint returns the whole report: stations and their labels, the moves between them, cycle-time stats and histogram, Little's law figures, the backlog forecast, outcomes, weekly flow, aging WIP items, dwell per station, wait shares, queue pressure, and touch efficiency.
An agent can read the same numbers the page draws without parsing the SVG.

There is no CLI command for the Process page yet.

## Related

- [Metrics](metrics.md) for autonomy rate, yield, and cycle time read from GitHub.
- [Gantt](gantt.md) for the same tasks on a time axis.
- [Stack](stack.md) for the focused work behind flow efficiency.
