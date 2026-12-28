import { describe, expect, it } from 'vitest'
import {
  parseGithubUrl,
  parseIssueUrl,
  parseRemote,
  parseRemoteInfo,
  setProviderHosts,
  remoteLabel,
  itemKind,
  itemNumber,
  itemState,
  itemStatus,
  itemAuthor,
  authoredByLogin,
  personForHandle,
  personLink
} from '../repositories/parse'

describe('remoteLabel', () => {
  it('names a supported remote in its own casing, for display', () => {
    expect(remoteLabel('git@github.com:TomzxCode/agentic.git')).toBe('TomzxCode/agentic')
    expect(remoteLabel('https://github.com/Acme/API')).toBe('Acme/API')
    expect(remoteLabel('https://gitlab.com/acme/api.git')).toBe('acme/api')
  })

  it('is null for a remote that is not a supported host', () => {
    expect(remoteLabel('https://example.com/acme/api.git')).toBeNull()
    expect(remoteLabel('')).toBeNull()
    expect(remoteLabel(undefined)).toBeNull()
  })
})

describe('parseIssueUrl', () => {
  it('parses a GitLab issue or merge request, including nested groups', () => {
    expect(parseIssueUrl('https://gitlab.com/group/proj/-/issues/12')).toEqual({
      provider: 'gitlab',
      host: 'gitlab.com',
      owner: 'group',
      repo: 'proj',
      kind: 'issue',
      number: '12'
    })
    expect(parseIssueUrl('https://gitlab.com/group/sub/proj/-/merge_requests/4')).toMatchObject({
      provider: 'gitlab',
      owner: 'group/sub',
      repo: 'proj',
      kind: 'pr',
      number: '4'
    })
  })

  it('parses a Gitea issue or pull request', () => {
    expect(parseIssueUrl('https://gitea.com/o/r/pulls/7')).toMatchObject({
      provider: 'gitea',
      owner: 'o',
      repo: 'r',
      kind: 'pr',
      number: '7'
    })
  })

  it('parses a Linear issue identifier', () => {
    expect(parseIssueUrl('https://linear.app/acme/issue/ENG-123/fix-the-parser')).toEqual({
      provider: 'linear',
      host: 'linear.app',
      owner: 'acme',
      repo: '',
      kind: 'issue',
      number: 'ENG-123'
    })
  })

  it('parses Bitbucket Cloud and Data Center URLs', () => {
    expect(parseIssueUrl('https://bitbucket.org/ws/repo/pull-requests/12')).toMatchObject({
      provider: 'bitbucket',
      owner: 'ws',
      repo: 'repo',
      kind: 'pr',
      number: '12'
    })
    expect(
      parseIssueUrl('https://bitbucket.example.com/projects/PROJ/repos/repo/pull-requests/9/overview')
    ).toMatchObject({
      provider: 'bitbucket',
      owner: 'proj',
      repo: 'repo',
      kind: 'pr',
      number: '9'
    })
  })

  it('parses Azure DevOps work items and pull requests', () => {
    expect(parseIssueUrl('https://dev.azure.com/acme/Platform/_workitems/edit/42')).toMatchObject({
      provider: 'azure_devops',
      host: 'dev.azure.com',
      owner: 'acme/platform',
      repo: '',
      kind: 'issue',
      number: '42'
    })
    expect(parseIssueUrl('https://acme.visualstudio.com/Platform/_git/api/pullrequest/7')).toMatchObject({
      provider: 'azure_devops',
      host: 'dev.azure.com',
      owner: 'acme/platform',
      repo: 'api',
      kind: 'pr',
      number: '7'
    })
  })

  it('parses Jira Cloud and self-hosted issue URLs', () => {
    expect(parseIssueUrl('https://acme.atlassian.net/browse/ENG-42')).toMatchObject({
      provider: 'jira',
      owner: 'acme',
      repo: '',
      kind: 'issue',
      number: 'ENG-42'
    })
    expect(parseIssueUrl('https://jira.example.com/browse/OPS-7')).toMatchObject({
      provider: 'jira',
      owner: '',
      kind: 'issue',
      number: 'OPS-7'
    })
    expect(parseIssueUrl('https://github.example.com/o/r/issues/5')).toMatchObject({ provider: 'github' })
    expect(parseIssueUrl('https://codeberg.org/o/r/pulls/3')).toMatchObject({ provider: 'gitea' })
  })

  it('uses configured provider hosts for unfamiliar hostnames', () => {
    setProviderHosts([
      { name: 'github', hosts: ['github.com', 'ghe.example.com'] },
      { name: 'jira', hosts: ['tickets.example.com'] }
    ])
    try {
      expect(parseIssueUrl('https://ghe.example.com/o/r/issues/5')).toMatchObject({ provider: 'github' })
      expect(parseIssueUrl('https://tickets.example.com/browse/OPS-7')).toMatchObject({ provider: 'jira' })
      expect(parseRemoteInfo('git@ghe.example.com:o/r.git')).toMatchObject({
        provider: 'github',
        host: 'ghe.example.com'
      })
    } finally {
      setProviderHosts([])
    }
  })
})

describe('parseGithubUrl', () => {
  it('parses an issue URL', () => {
    expect(parseGithubUrl('https://github.com/Acme/API/issues/42')).toEqual({
      owner: 'acme',
      repo: 'api',
      kind: 'issue',
      number: '42'
    })
  })

  it('parses a pull URL, tolerating a trailing query', () => {
    expect(parseGithubUrl('https://github.com/acme/api/pull/128?diff=split')).toMatchObject({
      kind: 'pr',
      number: '128'
    })
  })

  it('returns null for a non issue/PR URL', () => {
    expect(parseGithubUrl('https://github.com/acme/api')).toBeNull()
    expect(parseGithubUrl('')).toBeNull()
  })
})

describe('parseRemote', () => {
  it('parses https and ssh remotes and strips .git', () => {
    expect(parseRemote('https://github.com/acme/api.git')).toEqual({ owner: 'acme', repo: 'api' })
    expect(parseRemote('git@github.com:Acme/Web.git')).toEqual({ owner: 'acme', repo: 'web' })
    expect(parseRemote('ssh://git@github.com/acme/api')).toEqual({ owner: 'acme', repo: 'api' })
  })

  it('parses a GitLab remote and reports its provider and host', () => {
    expect(parseRemote('https://gitlab.com/acme/api.git')).toEqual({ owner: 'acme', repo: 'api' })
    expect(parseRemoteInfo('https://gitlab.com/acme/api.git')).toEqual({
      provider: 'gitlab',
      host: 'gitlab.com',
      owner: 'acme',
      repo: 'api'
    })
    expect(parseRemote('https://example.com/acme/api.git')).toBeNull()
    expect(parseRemote(null)).toBeNull()
  })

  it('parses Bitbucket, Azure DevOps, Codeberg, and GitHub Enterprise remotes', () => {
    expect(parseRemoteInfo('https://bitbucket.org/ws/repo.git')).toEqual({
      provider: 'bitbucket',
      host: 'bitbucket.org',
      owner: 'ws',
      repo: 'repo'
    })
    expect(parseRemoteInfo('https://bitbucket.example.com/scm/PROJ/repo.git')).toMatchObject({
      provider: 'bitbucket',
      owner: 'proj',
      repo: 'repo'
    })
    expect(parseRemoteInfo('https://dev.azure.com/acme/Platform/_git/api')).toEqual({
      provider: 'azure_devops',
      host: 'dev.azure.com',
      owner: 'acme/platform',
      repo: 'api'
    })
    expect(parseRemoteInfo('https://acme.visualstudio.com/Platform/_git/api')).toEqual({
      provider: 'azure_devops',
      host: 'dev.azure.com',
      owner: 'acme/platform',
      repo: 'api'
    })
    expect(parseRemoteInfo('git@ssh.dev.azure.com:v3/acme/Platform/api')).toEqual({
      provider: 'azure_devops',
      host: 'dev.azure.com',
      owner: 'acme/platform',
      repo: 'api'
    })
    expect(parseRemoteInfo('https://codeberg.org/o/r.git')).toMatchObject({ provider: 'gitea' })
    expect(parseRemoteInfo('git@github.example.com:o/r.git')).toMatchObject({
      provider: 'github',
      host: 'github.example.com'
    })
  })
})

describe('itemKind', () => {
  it('prefers the URL path', () => {
    expect(itemKind({ url: 'https://github.com/a/b/pull/3', kind: 'issue' })).toBe('pr')
  })

  it('falls back to the stored kind', () => {
    expect(itemKind({ url: null, kind: 'pull_request' })).toBe('pr')
    expect(itemKind({ url: null, kind: 'issue' })).toBe('issue')
  })

  it('returns null for anything else', () => {
    expect(itemKind({ url: 'https://example.com', kind: 'doc' })).toBeNull()
  })
})

describe('itemNumber', () => {
  it('reads the number from the URL', () => {
    expect(itemNumber({ url: 'https://github.com/a/b/issues/7' })).toBe('7')
  })

  it('falls back to the external id suffix', () => {
    expect(itemNumber({ url: null, external_id: 'a/b#9' })).toBe('9')
  })

  it('returns null when neither carries a number', () => {
    expect(itemNumber({ url: 'https://github.com/a/b', external_id: null })).toBeNull()
  })
})

describe('itemState', () => {
  it('normalizes the stored GitHub state', () => {
    expect(itemState({ metadata_json: { state: 'OPEN' } })).toBe('open')
    expect(itemState({ metadata_json: { state: 'MERGED' } })).toBe('merged')
    expect(itemState({ metadata_json: { state: 'CLOSED' } })).toBe('closed')
  })

  it('reports an open draft PR as a draft', () => {
    expect(itemState({ metadata_json: { state: 'OPEN', is_draft: true } })).toBe('draft')
  })

  it('returns null when no state is stored', () => {
    expect(itemState({ metadata_json: {} })).toBeNull()
    expect(itemState({})).toBeNull()
    expect(itemState(null)).toBeNull()
  })
})

describe('itemStatus', () => {
  it('maps a stored state to a label and badge class', () => {
    expect(itemStatus({ metadata_json: { state: 'OPEN' } })).toEqual({
      state: 'open',
      label: 'Open',
      className: 'st-open'
    })
    expect(itemStatus({ metadata_json: { state: 'CLOSED' } })).toEqual({
      state: 'closed',
      label: 'Closed',
      className: 'st-closed'
    })
    expect(itemStatus({ metadata_json: { state: 'OPEN', is_draft: true } })).toEqual({
      state: 'draft',
      label: 'Draft',
      className: 'st-draft'
    })
    expect(itemStatus({ metadata_json: { state: 'MERGED' } })).toEqual({
      state: 'merged',
      label: 'Merged',
      className: 'st-merged'
    })
  })

  it('covers issues as well as PRs', () => {
    expect(itemStatus({ kind: 'issue', metadata_json: { state: 'OPEN' } })?.label).toBe('Open')
  })

  it('returns null when no state is stored', () => {
    expect(itemStatus({ metadata_json: {} })).toBeNull()
    expect(itemStatus(null)).toBeNull()
  })
})

describe('itemAuthor', () => {
  it('reads the stored author login', () => {
    expect(itemAuthor({ metadata_json: { author: 'tom' } })).toBe('tom')
  })

  it('returns null when no author is stored', () => {
    expect(itemAuthor({ metadata_json: {} })).toBeNull()
    expect(itemAuthor({})).toBeNull()
    expect(itemAuthor(null)).toBeNull()
  })
})

describe('authoredByLogin', () => {
  const item = { metadata_json: { author: 'Tom' } }

  it('matches the author to the login case-insensitively', () => {
    expect(authoredByLogin(item, 'tom')).toBe(true)
    expect(authoredByLogin(item, ' TOM ')).toBe(true)
  })

  it('does not match another author or a missing one', () => {
    expect(authoredByLogin(item, 'alice')).toBe(false)
    expect(authoredByLogin({ metadata_json: {} }, 'tom')).toBe(false)
  })

  it('keeps everything when no login bounds authorship', () => {
    expect(authoredByLogin(item, '')).toBe(true)
    expect(authoredByLogin({ metadata_json: {} }, undefined)).toBe(true)
  })
})

describe('personForHandle', () => {
  const people = [
    { id: 'p1', name: 'Alice', aliases: ['alice', 'alice@example.com'] },
    { id: 'p2', name: 'Bob', aliases: ['bob'] }
  ]

  it('finds the person carrying the handle as an alias, case-insensitively', () => {
    expect(personForHandle(people, 'alice')?.id).toBe('p1')
    expect(personForHandle(people, 'ALICE')?.id).toBe('p1')
    expect(personForHandle(people, 'alice@example.com')?.id).toBe('p1')
  })

  it('returns null when nobody carries the handle', () => {
    expect(personForHandle(people, 'ghost')).toBeNull()
    expect(personForHandle(people, '')).toBeNull()
    expect(personForHandle(people, null)).toBeNull()
    expect(personForHandle(null, 'alice')).toBeNull()
  })
})

describe('personLink', () => {
  const people = [{ id: 'p1', name: 'Alice', aliases: ['alice'] }]

  it('points at the person carrying the handle', () => {
    expect(personLink(people, 'alice')).toEqual({ path: '/person/p1', missing: false })
  })

  it('points at the prefilled creation page when nobody carries the handle', () => {
    expect(personLink(people, 'ghost')).toEqual({
      path: '/person/new?name=ghost&alias=ghost',
      missing: true
    })
  })

  it('encodes a handle that needs it', () => {
    expect(personLink(people, 'ghost user')).toEqual({
      path: '/person/new?name=ghost%20user&alias=ghost%20user',
      missing: true
    })
  })

  it('is null for an empty handle', () => {
    expect(personLink(people, '')).toBeNull()
    expect(personLink(people, '   ')).toBeNull()
    expect(personLink(people, null)).toBeNull()
  })
})
