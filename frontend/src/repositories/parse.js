// Issue/PR URL and git-remote parsing for the supported providers, and the item
// state helpers shared by the repositories views and the rest of the app.
// Everything here is pure.

export const PROVIDER_SOURCES = ['github', 'gitlab', 'gitea', 'bitbucket', 'azure_devops', 'jira', 'linear']

export function isProviderSource(source) {
  return PROVIDER_SOURCES.includes(String(source || '').toLowerCase())
}

// Hostnames configured in the backend (for example a GitHub Enterprise Server
// or self-hosted Gitea host) so a URL on an unfamiliar host still resolves to
// the right provider. Seeded from /api/providers when settings load.
let configuredProviderByHost = new Map()

export function setProviderHosts(providers) {
  const next = new Map()
  for (const provider of providers || []) {
    const name = String(provider?.name || '').toLowerCase()
    if (!name) continue
    for (const host of provider?.hosts || []) {
      const key = String(host || '')
        .trim()
        .toLowerCase()
      if (key) next.set(key, name)
    }
  }
  configuredProviderByHost = next
}

function configuredProvider(host) {
  return configuredProviderByHost.get(String(host || '').toLowerCase()) || null
}

function providerHint(host) {
  return configuredProvider(host)
}

function providerForRemoteHost(host) {
  const configured = providerHint(host)
  if (configured) return configured
  if (host === 'github.com' || host === 'www.github.com' || host.includes('github')) return 'github'
  if (host.includes('gitlab')) return 'gitlab'
  if (host.includes('gitea') || host.includes('forgejo') || host === 'codeberg.org') return 'gitea'
  if (host === 'bitbucket.org' || host.includes('bitbucket')) return 'bitbucket'
  if (host === 'dev.azure.com' || host.endsWith('.visualstudio.com') || host === 'ssh.dev.azure.com') {
    return 'azure_devops'
  }
  return null
}

function urlParts(url) {
  const text = String(url || '').trim()
  if (!text) return null
  let parsed
  try {
    parsed = new URL(text.includes('://') ? text : `https://${text}`)
  } catch {
    return null
  }
  const host = parsed.hostname.toLowerCase()
  const segments = parsed.pathname.split('/').filter(Boolean)
  return { host, segments }
}

// Parse an issue/PR URL from any supported provider into
// {provider, host, owner, repo, kind, number}, or null.
// owner and repo are lowercased so matching is case-insensitive.
export function parseIssueUrl(url) {
  const parts = urlParts(url)
  if (!parts) return null
  const { host, segments } = parts
  const hint = providerHint(host)

  if (hint === 'github' || host === 'github.com' || host === 'www.github.com' || host.includes('github')) {
    if (segments.length < 4) return null
    const [owner, repo, pathKind, number] = segments
    if ((pathKind !== 'issues' && pathKind !== 'pull') || !/^\d+$/.test(number)) return null
    return {
      provider: 'github',
      host,
      owner: owner.toLowerCase(),
      repo: repo.toLowerCase(),
      kind: pathKind === 'pull' ? 'pr' : 'issue',
      number
    }
  }

  // GitLab uses /-/issues/<n> and /-/merge_requests/<n> under the project path.
  const dash = segments.indexOf('-')
  if ((hint === 'gitlab' || !hint) && dash >= 2) {
    const pathKind = segments[dash + 1]
    const number = segments[dash + 2]
    if ((pathKind === 'issues' || pathKind === 'merge_requests') && /^\d+$/.test(number || '')) {
      const project = segments.slice(0, dash)
      return {
        provider: 'gitlab',
        host,
        owner: project.slice(0, -1).join('/').toLowerCase(),
        repo: project[project.length - 1].toLowerCase(),
        kind: pathKind === 'merge_requests' ? 'pr' : 'issue',
        number
      }
    }
  }

  // Jira Cloud and Data Center issue pages use /browse/KEY-123.
  const browse = segments.indexOf('browse')
  if (browse >= 0 && browse + 1 < segments.length) {
    const identifier = segments[browse + 1].toUpperCase()
    if (
      /^[A-Z][A-Z0-9_]*-\d+$/.test(identifier) &&
      (hint === 'jira' || host.endsWith('.atlassian.net') || host.includes('jira'))
    ) {
      return {
        provider: 'jira',
        host,
        owner: host.endsWith('.atlassian.net') ? host.split('.')[0].toLowerCase() : '',
        repo: '',
        kind: 'issue',
        number: identifier
      }
    }
  }

  if (
    host === 'bitbucket.org' ||
    (hint === 'bitbucket' && host !== 'bitbucket.org' && segments[0].toLowerCase() !== 'projects')
  ) {
    if (segments.length < 4) return null
    const [owner, repo, pathKind, number] = segments
    if ((pathKind !== 'pull-requests' && pathKind !== 'issues') || !/^\d+$/.test(number)) return null
    return {
      provider: 'bitbucket',
      host,
      owner: owner.toLowerCase(),
      repo: repo.toLowerCase(),
      kind: pathKind === 'pull-requests' ? 'pr' : 'issue',
      number
    }
  }
  if (hint === 'bitbucket' || host.includes('bitbucket')) {
    if (
      segments.length >= 6 &&
      segments[0].toLowerCase() === 'projects' &&
      segments[2].toLowerCase() === 'repos' &&
      segments[4].toLowerCase() === 'pull-requests' &&
      /^\d+$/.test(segments[5])
    ) {
      return {
        provider: 'bitbucket',
        host,
        owner: segments[1].toLowerCase(),
        repo: segments[3].toLowerCase(),
        kind: 'pr',
        number: segments[5]
      }
    }
  }

  if (hint === 'azure_devops' || host === 'dev.azure.com' || host.endsWith('.visualstudio.com')) {
    const isVisual = host.endsWith('.visualstudio.com')
    const org = isVisual ? host.split('.')[0] : segments[0]?.toLowerCase() || ''
    const projectOffset = isVisual ? 0 : 1
    const project = segments[projectOffset]?.toLowerCase() || ''
    if (project && segments[projectOffset + 1] === '_git') {
      const repo = segments[projectOffset + 2]
      if (segments[projectOffset + 3] === 'pullrequest' && /^\d+$/.test(segments[projectOffset + 4] || '')) {
        return {
          provider: 'azure_devops',
          host: 'dev.azure.com',
          owner: `${org}/${project}`,
          repo: repo.toLowerCase(),
          kind: 'pr',
          number: segments[projectOffset + 4]
        }
      }
    }
    if (project && segments[projectOffset + 1] === '_workitems' && segments[projectOffset + 2] === 'edit') {
      if (/^\d+$/.test(segments[projectOffset + 3] || '')) {
        return {
          provider: 'azure_devops',
          host: 'dev.azure.com',
          owner: `${org}/${project}`,
          repo: '',
          kind: 'issue',
          number: segments[projectOffset + 3]
        }
      }
    }
    return null
  }

  if (segments.length >= 4) {
    const [owner, repo, pathKind, number] = segments
    if ((pathKind === 'issues' || pathKind === 'pulls') && /^\d+$/.test(number)) {
      const provider = hint === 'gitea' || hint === 'gitlab' ? hint : host.includes('gitlab') ? 'gitlab' : 'gitea'
      return {
        provider,
        host,
        owner: owner.toLowerCase(),
        repo: repo.toLowerCase(),
        kind: pathKind === 'pulls' ? 'pr' : 'issue',
        number
      }
    }
  }

  if (host === 'linear.app' || host.endsWith('.linear.app')) {
    const index = segments.indexOf('issue')
    const identifier = index >= 0 ? segments[index + 1] : ''
    if (index >= 0 && /^[A-Za-z][A-Za-z0-9_]*-\d+$/.test(identifier || '')) {
      return {
        provider: 'linear',
        host: 'linear.app',
        owner: index > 0 ? segments[index - 1].toLowerCase() : '',
        repo: '',
        kind: 'issue',
        number: identifier
      }
    }
  }
  return null
}

// Parse a GitHub issue/PR URL, kept for callers that only deal with GitHub.
export function parseGithubUrl(url) {
  const parsed = parseIssueUrl(url)
  if (!parsed || parsed.provider !== 'github') return null
  return { owner: parsed.owner, repo: parsed.repo, kind: parsed.kind, number: parsed.number }
}

function remoteParts(remote) {
  const text = String(remote || '').trim()
  if (!text) return null
  let host
  let rawPath
  if (text.includes('://')) {
    try {
      const parsed = new URL(text)
      host = parsed.hostname.toLowerCase()
      rawPath = parsed.pathname
    } catch {
      return null
    }
  } else {
    const match = /^(?:[^@/\s]+@)?([^:/\s]+):(.+)$/.exec(text)
    if (!match) return null
    host = match[1].toLowerCase()
    rawPath = match[2]
  }
  const path = rawPath
    .split(/[?#]/)[0]
    .replace(/^\/+|\/+$/g, '')
    .replace(/\.git$/i, '')
  const segments = path.split('/').filter(Boolean)
  if (!host || segments.length < 2) return null
  const provider = providerForRemoteHost(host)
  if (provider === 'github') {
    return { provider: 'github', host, owner: segments[0], repo: segments[1] }
  }
  if (provider === 'gitlab') {
    return { provider: 'gitlab', host, owner: segments.slice(0, -1).join('/'), repo: segments[segments.length - 1] }
  }
  if (provider === 'gitea') {
    return { provider: 'gitea', host, owner: segments[0], repo: segments[1] }
  }
  if (provider === 'bitbucket') {
    if (host === 'bitbucket.org') {
      return { provider: 'bitbucket', host, owner: segments[0], repo: segments[1] }
    }
    if (segments[0].toLowerCase() === 'scm' && segments.length >= 3) {
      return { provider: 'bitbucket', host, owner: segments[1], repo: segments[2] }
    }
    return { provider: 'bitbucket', host, owner: segments[0], repo: segments[1] }
  }
  if (provider === 'azure_devops') {
    if (host === 'ssh.dev.azure.com') {
      if (segments.length >= 4 && segments[0].toLowerCase() === 'v3') {
        return {
          provider: 'azure_devops',
          host: 'dev.azure.com',
          owner: `${segments[1]}/${segments[2]}`,
          repo: segments[3]
        }
      }
      return null
    }
    const gitIndex = segments.findIndex((segment) => segment.toLowerCase() === '_git')
    if (gitIndex < 1 || gitIndex + 1 >= segments.length) return null
    const repo = segments[gitIndex + 1]
    if (host.endsWith('.visualstudio.com')) {
      const org = host.split('.')[0]
      return {
        provider: 'azure_devops',
        host: 'dev.azure.com',
        owner: `${org}/${segments.slice(0, gitIndex).join('/')}`,
        repo
      }
    }
    return { provider: 'azure_devops', host: 'dev.azure.com', owner: segments.slice(0, gitIndex).join('/'), repo }
  }
  return null
}

// Parse a git remote (https, http, ssh://, or git@) into {provider, host,
// owner, repo} with lowercased coordinates, or null for an unsupported host.
export function parseRemoteInfo(remote) {
  const parts = remoteParts(remote)
  if (!parts) return null
  return {
    provider: parts.provider,
    host: parts.host,
    owner: parts.owner.toLowerCase(),
    repo: parts.repo.toLowerCase()
  }
}

// Parse a git remote into {owner, repo}, or null when it is not a supported
// code host. The provider/host form is parseRemoteInfo.
export function parseRemote(remote) {
  const parts = parseRemoteInfo(remote)
  return parts ? { owner: parts.owner, repo: parts.repo } : null
}

// The "owner/repo" a remote names, in the remote's own casing, for display;
// null when it is not a supported remote. Unlike parseRemote this does not
// lowercase, since it is for showing an identifier rather than matching.
export function remoteLabel(remote) {
  const parts = remoteParts(remote)
  return parts ? `${parts.owner}/${parts.repo}` : null
}

// An item's kind as "issue" or "pr", preferring the URL path and falling back
// to the stored kind. Anything else is null (and excluded from the views).
export function itemKind(item) {
  const parsed = parseIssueUrl(item?.url)
  if (parsed) return parsed.kind
  const kind = String(item?.kind || '').toLowerCase()
  if (kind === 'pr' || kind === 'pull' || kind === 'pull_request') return 'pr'
  if (kind === 'issue') return 'issue'
  return null
}

// An item's issue/PR number, from the URL or the "#<n>" suffix of its external
// id. Returns null when neither carries one.
export function itemNumber(item) {
  const parsed = parseIssueUrl(item?.url)
  if (parsed?.number) return parsed.number
  const match = /#(\d+)$/.exec(String(item?.external_id || ''))
  return match ? match[1] : null
}

// The states an item can be in, in display order, and their labels.
export const STATE_ORDER = ['open', 'draft', 'merged', 'closed']
export const STATE_LABELS = { open: 'Open', draft: 'Draft', merged: 'Merged', closed: 'Closed' }

// An item's GitHub state, normalized for filtering and display: "open",
// "draft", "merged", or "closed", or null when nothing was stored. ghx reports
// OPEN / CLOSED / MERGED and flags a draft PR separately, so an open draft
// reads as "draft". State is stored on the item's metadata; no GitHub call is
// involved.
export function itemState(item) {
  const meta = item?.metadata_json || {}
  const state = String(meta.state || '').toUpperCase()
  if (state === 'MERGED') return 'merged'
  if (state === 'CLOSED') return 'closed'
  if (state === 'OPEN') return meta.is_draft ? 'draft' : 'open'
  return null
}

// An item's state ready for display: its state, label, and badge class, or
// null when no state is stored. Covers issues (open or closed) and PRs (all
// four states).
export function itemStatus(item) {
  const state = itemState(item)
  if (!state) return null
  return { state, label: STATE_LABELS[state], className: `st-${state}` }
}

// An item's GitHub author login from its stored metadata, or null when the
// item was never fetched or its source named no author.
export function itemAuthor(item) {
  const login = item?.metadata_json?.author
  return login ? String(login) : null
}

// Whether an item counts as the viewer's, by matching its GitHub author to the
// configured login (case-insensitive). With no login known (never set and `gh`
// could not detect one) authorship cannot be attributed, so nothing is filtered.
export function authoredByLogin(item, login) {
  const mine = String(login || '')
    .trim()
    .toLowerCase()
  if (!mine) return true
  return (
    String(itemAuthor(item) || '')
      .trim()
      .toLowerCase() === mine
  )
}

// The person who carries a handle (a GitHub login) as one of their aliases,
// matched case-insensitively, or null when nobody does. Aliases are the
// identities used to de-duplicate people across sources.
export function personForHandle(people, handle) {
  const needle = String(handle || '')
    .trim()
    .toLowerCase()
  if (!needle) return null
  return (
    (people || []).find((person) =>
      (person?.aliases || []).some(
        (alias) =>
          String(alias || '')
            .trim()
            .toLowerCase() === needle
      )
    ) || null
  )
}

// The app path for a repository's detail view: a friendly owner/repo URL for a
// GitHub repository, and the repository's id otherwise.
export function repositoryPath(repository) {
  const remote = parseRemote(repository?.remote_url)
  if (remote && !remote.owner.includes('/')) return `/repositories/${remote.owner}/${remote.repo}`
  return repository?.id ? `/repositories/${repository.id}` : '/repositories'
}

// Where a handle's person lives: the person who carries it, or the page that
// creates that person when nobody does yet, prefilled with the handle as the
// name and alias. Returns { path, missing }, or null for an empty handle, so a
// caller can render an unresolved handle as a grey link to the creation page.
export function personLink(people, handle) {
  const value = String(handle || '').trim()
  if (!value) return null
  const person = personForHandle(people, value)
  if (person) return { path: `/person/${person.id}`, missing: false }
  const query = `name=${encodeURIComponent(value)}&alias=${encodeURIComponent(value)}`
  return { path: `/person/new?${query}`, missing: true }
}

// The state breakdown of a set of items: one entry per state present, in
// display order, with its value, label, and count. Items with no stored state
// are not counted.
export function stateBreakdown(items) {
  const counts = {}
  for (const item of items || []) {
    const state = itemState(item)
    if (state) counts[state] = (counts[state] || 0) + 1
  }
  return STATE_ORDER.filter((state) => counts[state]).map((state) => ({
    value: state,
    label: STATE_LABELS[state],
    count: counts[state]
  }))
}
