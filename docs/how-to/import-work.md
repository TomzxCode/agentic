# How to import an issue or Slack thread

## Problem

You want a task that already carries its upstream context, instead of retyping a title, a description, and links by hand.

## Prerequisites

- A running API (see the [tutorial](../tutorials/getting-started.md)).
- `ghx` on your `PATH` to fetch GitHub issues and pull requests.
- A provider token set under **Settings → Issue providers** (or through the matching `AGENTIC_*_TOKEN` variable) for GitLab, Gitea/Forgejo, Bitbucket, Azure DevOps, Jira, or Linear, plus hosts for self-hosted instances. GitHub Enterprise Server hosts go under **Settings → GitHub**.
- `slackx` on your `PATH` to fetch Slack threads.

## Steps

1. Click the `+` at the top of the sidebar to open the new-task form.

   ![The new-task form, with the import field at the top and a repository picker below it](../assets/new-task.png)

2. Paste a GitHub, GitLab, Gitea/Forgejo, Bitbucket, Azure DevOps, Jira, or Linear issue or pull request URL into the import field.
   Agentic detects the provider from the URL, prefills the title and description, and links the issue to the task as an item.
3. To import a Slack thread instead, paste its permalink.
   Agentic gathers the thread with `slackx` and runs an agent to name the task and summarize the discussion.
4. To browse a repository instead of pasting, expand **or pick from a repository**, choose a registered repository on GitHub, GitLab, Gitea/Forgejo, Bitbucket, or Azure DevOps, and pick an issue from the filterable, newest-first list.
5. Save the task. Tags and a deadline can be set later on the task page.
6. Add more context later from the task's **Items** panel: paste an issue or Slack permalink, a Google Drive doc, a URL, a note, or a path to a local file or directory.
   Agentic infers the source from what you paste.
   A path stays a reference: its preview is read live when you open the item, not stored.
   Text files are shown in full, and a Markdown file is rendered as Markdown.

If the Slack naming run fails, open the task and click **Name & summarize** in the **Context** panel to retry it.

## Verification

The task header shows the linked item, and the **Items** page lists the item with a link back to the task.

## Related

- [Run an agent against a task](../how-to/run-an-agent.md) to summarize the imported context.
- [CLI reference](../reference/cli.md) for `agentic link add` and `agentic task create --slack-url`.
