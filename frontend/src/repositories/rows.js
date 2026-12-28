// Grouping, filtering, and sorting that backs the Repositories page and the
// repository detail view. Pure: the views hand it repositories and items already
// loaded in the store, so no request or backend change is involved.

import { isProviderSource, itemKind, itemNumber, parseIssueUrl, parseRemoteInfo, stateBreakdown } from './parse'

function itemTarget(item) {
  if (!isProviderSource(item?.source) || !(item.task_ids || []).length) return null
  const parsed = parseIssueUrl(item.url)
  if (!parsed || !parsed.repo) return null
  return parsed
}

function remoteTarget(remote) {
  const parsed = parseRemoteInfo(remote)
  if (!parsed || parsed.provider === 'linear') return null
  return parsed
}

function sameRepository(parsed, remote) {
  return (
    parsed.provider === remote.provider &&
    parsed.host === remote.host &&
    parsed.owner === remote.owner &&
    parsed.repo === remote.repo
  )
}

// The issue/PR items a repository owns: a provider source, associated to at
// least one task, with a URL whose provider coordinates match the repository
// remote. Each returned item carries a normalized kind and number.
export function itemsForRepository(repository, items) {
  const remote = remoteTarget(repository?.remote_url)
  if (!remote) return []
  return (items || [])
    .map((item) => {
      const parsed = itemTarget(item)
      if (!parsed || !sameRepository(parsed, remote)) return null
      return { ...item, kind: itemKind(item), number: itemNumber(item) }
    })
    .filter(Boolean)
}

// Group items by repository into one summary per registered repository:
// the repository's fields, its derived owner/repo (null when not a code host),
// its items, and its issue/PR counts. An item appears under every repository
// whose remote matches it.
export function groupItemsByRepository(repositories, items) {
  const summaries = (repositories || []).map((repository) => {
    const remote = remoteTarget(repository.remote_url)
    return {
      ...repository,
      owner: remote?.owner || null,
      repo: remote?.repo || null,
      items: [],
      issue_count: 0,
      pull_count: 0
    }
  })

  const byKey = new Map()
  for (const summary of summaries) {
    const remote = remoteTarget(summary.remote_url)
    if (!remote) continue
    const key = `${remote.provider}:${remote.host}:${remote.owner}/${remote.repo}`
    byKey.set(key, [...(byKey.get(key) || []), summary])
  }

  for (const item of items || []) {
    const parsed = itemTarget(item)
    if (!parsed) continue
    const key = `${parsed.provider}:${parsed.host}:${parsed.owner}/${parsed.repo}`
    const targets = byKey.get(key)
    if (!targets?.length) continue
    const kind = itemKind(item)
    if (kind !== 'issue' && kind !== 'pr') continue
    const view = { ...item, kind, number: itemNumber(item), repository_id: targets[0].id }
    for (const summary of targets) {
      summary.items.push(view)
      if (kind === 'pr') summary.pull_count += 1
      else summary.issue_count += 1
    }
  }

  for (const summary of summaries) summary.states = stateBreakdown(summary.items)
  return summaries
}

// Sort a repository's items for display: by number descending when known,
// unknown numbers last, ties broken by title.
export function sortItems(items) {
  return [...(items || [])].sort((a, b) => {
    const an = a.number ? Number(a.number) : -1
    const bn = b.number ? Number(b.number) : -1
    if (an !== bn) return bn - an
    return String(a.title || '').localeCompare(String(b.title || ''))
  })
}

// The metadata a live ghx listing supplies for a row, preferring it over what
// the stored item last recorded. Absent values are left out so they do not
// overwrite a state or author the stored item already carries.
function liveMetadata(ghx) {
  const meta = { is_draft: !!ghx.is_draft }
  if (ghx.state) meta.state = ghx.state
  if (ghx.merged_at) meta.merged_at = ghx.merged_at
  if (ghx.created_at) meta.created_at = ghx.created_at
  if (ghx.author) meta.author = ghx.author
  return meta
}

function rowKey(kind, number) {
  return `${kind}:${number}`
}

// A display row for one issue or PR: its live ghx data when the repository
// listing carries it, its stored item when it is associated to a task, or both.
// The row is shaped like an item (url, metadata_json, task_ids), so itemState,
// itemAuthor, and the change/task helpers work on it unchanged.
function makeRow(ghx, stored) {
  const kind = ghx ? ghx.kind : itemKind(stored)
  const number = ghx ? String(ghx.number) : itemNumber(stored)
  return {
    id: stored?.id || null,
    item: stored || null,
    live: !!ghx,
    linked: !!stored,
    kind,
    number,
    title: ghx?.title || stored?.title || '',
    url: ghx?.url || stored?.url || '',
    // Carried through so change matching (url or external id) still finds the
    // row's changes, exactly as it did on the stored item.
    external_id: stored?.external_id || null,
    metadata_json: { ...(stored?.metadata_json || {}), ...(ghx ? liveMetadata(ghx) : {}) },
    task_ids: stored?.task_ids || [],
    fetched_at: stored?.fetched_at || null
  }
}

// Merge a repository's live GitHub listing (ghx) with the stored items already
// associated to tasks, so every issue and PR the repository has appears once.
// A ghx row supplies the current state; a stored item supplies the task links
// and the item id. A stored item the listing does not carry (older than the
// listing window, or the listing unavailable) is kept, so task-linked work
// never drops off the view.
export function repositoryRows(ghxItems, storedItems) {
  const byKey = new Map()
  for (const item of storedItems || []) {
    const kind = itemKind(item)
    const number = itemNumber(item)
    if (!kind || !number) continue
    byKey.set(rowKey(kind, number), item)
  }

  const rows = []
  for (const ghx of ghxItems || []) {
    if (!ghx?.kind || ghx.number === null || ghx.number === undefined) continue
    const key = rowKey(ghx.kind, String(ghx.number))
    const stored = byKey.get(key) || null
    if (stored) byKey.delete(key)
    rows.push(makeRow(ghx, stored))
  }
  for (const stored of byKey.values()) rows.push(makeRow(null, stored))
  return rows
}
