# On call

`/on-call` watches a Slack channel during a rotation, keeps a reply ready for each thread, and records which threads you have resolved.

![The On call page: the channel and rotation controls above the scanned threads and their prepared replies](../assets/views/on-call.png)

## Problem

On call turns a Slack channel into a queue: new threads arrive while you are working on something else, each needs a reply, and a thread you already answered can come back with a follow-up.
Keeping that in your head loses threads.
This page scans the channel through slackx over the rotation window, groups replies under their thread, keeps a reply box per thread, and remembers which threads are done.

## How to use it

### The controls

| Control | What it does |
| --- | --- |
| `Channel to scan (slackx)` | The channel to read, as `#channel` or a channel id such as `C0123ABCDEF`. |
| `Scan frequency (minutes)` | How often the page rescans while the rotation runs. Default 5. |
| `When the on-call rotation starts` | Scanning starts at this local time, and the slackx lookback begins there. |
| `When the on-call rotation ends` | Scanning stops at this local time. |
| `Scan now` | Runs one scan immediately. |
| `Start` / `Stop` | Restarts or stops the timer. |

The channel, frequency, and rotation dates are saved in the settings store as they change, so the page opens with the same configuration.

### The rotation window

The header shows the rotation state:

- `Waiting for rotation start` before the start time, with no scanning.
- `Running` while the timer scans.
- `Rotation ended` after the end time.
- A stopped rotation shows `Start`.

The lookback line under the controls reports the window kept fresh in slackx.
It spans the rotation start to now, or one day when no start is set.

### The threads

Each thread card shows its title, links to open it in Slack and in slackx, the root message, and each reply.
A thread you marked resolved carries `Resolved`, and shows `New activity` when a message arrived after the resolution point.

Below the transcript is a reply box, prefilled with a short acknowledgement until you edit it.
`Submit reply` posts it in the thread.

`Mark resolved` records the thread as handled through its latest message; `Reopen` clears that.
`Create task` makes a Slack item for the thread and an open task, and links the two; once linked the button becomes `Open task`.

### Good to know

- A scan runs `slackx conversations get <channel>` with the rotation lookback, so it needs `slackx` and a Slack credential (`SLACK_TOKEN`, plus `SLACK_COOKIE` for a web token).
  The bot token is used for replies when one is configured.
- A reply posts with Slack's `chat.postMessage` in the thread; a thread without a credential cannot be answered from this page.
- The resolved state lives on the thread's Slack item, so it survives a reload and stays in step with the item on the Items page.
  A thread with no item yet gets one when you resolve it.
- Scanning happens on the timer or on demand; the page does not poll between scans.
- An existing Slack item for the thread has its stored transcript and title refreshed by the scan.

## CLI and agent interface

| Operation | CLI | HTTP |
| --- | --- | --- |
| Scan a channel | none | `POST /api/on-call/scan` with `channel`, and optional `frequency_minutes`, `rotation_starts_at`, `rotation_ends_at` |
| Reply in a thread | none | `POST /api/on-call/reply` with `channel`, `text`, and `thread_ts` |
| Resolve or reopen | none | `POST /api/on-call/resolve` with `channel`, `thread_ts`, and `resolved` |
| Read the stored view | none | `GET /api/on-call` (returns an empty thread list; the page always scans) |

The scan response carries the threads, the channel id and name, the message count, and the lookback it used.
Each thread includes its replies, context, Slack and slackx links, its associated `task_id`, and its `resolved` and `has_new_activity` flags.

There is no CLI command for the On call page yet.

## Related

- [Items](items.md) for the Slack threads this page reads and writes.
- [How to send events to Slack](../how-to/send-events-to-slack.md) for notifications rather than replies.
- [Configuration](../reference/configuration.md) for the Slack credential variables.
