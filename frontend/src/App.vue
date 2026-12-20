<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from './api'
import { defaultStatusValue, isClosedStatus, statusesForProject, store, timeAgo } from './store'
import SearchSelect from './components/SearchSelect.vue'
import RepositorySelect from './components/RepositorySelect.vue'
import ExecutorSelect from './components/ExecutorSelect.vue'
import ModelSelect from './components/ModelSelect.vue'
import TagInput from './components/TagInput.vue'
import MentionTextarea from './components/MentionTextarea.vue'
import DeadlinePicker from './components/DeadlinePicker.vue'
import StatusSelect from './components/StatusSelect.vue'
import StatusIcon from './components/StatusIcon.vue'
import PriorityIcon from './components/PriorityIcon.vue'
import Icon from './components/Icon.vue'
import LoginScreen from './components/LoginScreen.vue'
import CommandPalette from './components/CommandPalette.vue'
import StatusBar from './components/StatusBar.vue'
import { useFocusHints } from './composables/useFocusHints'
import { useSidebar } from './composables/useSidebar'
import { buildPaletteItems } from './palette'
import { loadSidebarNav, SIDEBAR_NAV_ITEMS, sidebarNavColumns, visibleSidebarNav } from './sidebarNav'
import { loadSidebarLayout, SIDEBAR_RAIL_PX, sidebarIsRail, toggleSidebarLayout } from './sidebarLayout'
import { debugBarVisible } from './debugBar'

const { hintBadges, handleHintKey, hasHintTargets, stopHints } = useFocusHints()

const route = useRoute()
// Authentication is opt-in on the server. The app asks for its status once on
// load; an enabled server shows the sign-in screen until the session is valid.
const authReady = ref(false)
const authRequired = ref(false)
const authAuthenticated = ref(true)
const authUser = ref(null)
const authConfigured = ref(true)
const authMissing = ref([])
const AUTH_ERROR_MESSAGES = {
  state: 'Sign-in expired or started in another browser. Try again.',
  denied: 'Google sign-in was cancelled.',
  oauth: 'Could not complete Google sign-in. Try again.',
  email_unverified: 'Your Google account email is not verified.',
  not_allowed: 'That Google account is not allowed to use this app.'
}
const authError = computed(() => AUTH_ERROR_MESSAGES[String((route.query && route.query.auth_error) || '')] || '')
const loginNext = computed(() => {
  const full = route.fullPath || '/'
  if (typeof window === 'undefined' || !window.location) return full
  try {
    const url = new URL(full, window.location.origin)
    url.searchParams.delete('auth_error')
    return `${url.pathname}${url.search}${url.hash}`
  } catch {
    return '/'
  }
})
// The page's own nav icon, shown before the title. A detail route keeps the
// icon of the list it belongs to (a task page shows the Tasks icon).
const pageIcon = computed(() => SIDEBAR_NAV_ITEMS.find((item) => item.routeNames.includes(route.name))?.icon ?? '')
const paletteItems = computed(() =>
  buildPaletteItems({
    route,
    router,
    showNew,
    sidebarHidden,
    toggleSidebar,
    sidebarIsRail,
    toggleSidebarLayout
  })
)
const router = useRouter()
const showNew = ref(false)
const sidebarOpen = ref(false)
const paletteOpen = ref(false)
// Read the per-device nav choice before the first render, so a reordered or
// trimmed nav never flashes the default order.
loadSidebarNav()
loadSidebarLayout()
const {
  SIDEBAR_MIN_PX,
  SIDEBAR_MAX_PX,
  sidebarWidth,
  sidebarResizing,
  sidebarHidden,
  sidebarDragStyle,
  sidebarDragging,
  toggleSidebar,
  sidebarExpanded,
  sidebarToggleLabel,
  startResize,
  onResizerKeydown,
  resetSidebarWidth
} = useSidebar({ sidebarOpen, showNew, paletteOpen })
// The rail is a fixed-width column; the draggable width stays saved so switching
// back to the full sidebar restores the size the user chose.
const sidebarColumnWidth = computed(() => (sidebarIsRail.value ? SIDEBAR_RAIL_PX : sidebarWidth.value))
const defaultHarnessId = () => (store.harnesses.find((h) => h.is_default) || store.harnesses[0])?.id || ''
const firstProjectId = () => store.projects[0]?.id || ''
const draft = ref({
  title: '',
  description: '',
  status: defaultStatusValue(),
  priority: 2,
  harness_id: '',
  model: '',
  tags: [],
  deadline: null,
  repository_ids: [],
  project_id: firstProjectId(),
  group_id: '',
  github_url: '',
  slack_url: ''
})

watch(
  () => store.projects,
  (projects) => {
    if (!draft.value.project_id || !projects.some((project) => project.id === draft.value.project_id)) {
      draft.value.project_id = projects[0]?.id || ''
    }
  },
  { deep: true }
)

watch(
  () => draft.value.harness_id,
  (id, previous) => {
    if (previous !== undefined && id !== previous) draft.value.model = ''
  }
)

// "Import from GitHub or Slack" state. One field accepts either source.
const importRepo = ref('')
const issues = ref([])
const loadingIssues = ref(false)
const issueFilter = ref('')
const pickedIssue = ref(null)
const importUrl = ref('')
const importKind = ref('') // '' | 'github' | 'slack'
const loadingIssue = ref(false)
// What a GitHub preview auto-filled, so switching source can undo it.
let importPrefill = { title: '', description: '' }

const draftStatuses = computed(() => statusesForProject(draft.value.project_id))
watch(
  () => [draft.value.project_id, store.statuses, store.projects],
  () => {
    if (!draftStatuses.value.some((status) => status.value === draft.value.status)) {
      draft.value.status = defaultStatusValue(draft.value.project_id)
    }
  },
  { deep: true }
)

watch(
  () => route.fullPath,
  () => {
    sidebarOpen.value = false
    store.hintMode = false
  }
)

const GITHUB_ISSUE_RE = /github\.com\/[^/\s]+\/[^/\s]+\/(?:issues|pull)\/\d+/i
const SLACK_URL_RE = /https?:\/\/[^./\s]+\.slack\.com\/archives\/[^/\s]+\/p\d+/i

const githubRepos = computed(() => store.repositories.filter((r) => (r.remote_url || '').includes('github.com')))

const priorityOptions = [
  { value: 0, label: 'Low', icon: PriorityIcon, iconProps: { priority: 0, label: 'Low' } },
  { value: 1, label: 'Medium', icon: PriorityIcon, iconProps: { priority: 1, label: 'Medium' } },
  { value: 2, label: 'High', icon: PriorityIcon, iconProps: { priority: 2, label: 'High' } },
  { value: 3, label: 'Urgent', icon: PriorityIcon, iconProps: { priority: 3, label: 'Urgent' } }
]
const statusOptions = computed(() =>
  draftStatuses.value.map((status) => ({
    value: status.value,
    label: status.label,
    icon: StatusIcon,
    iconProps: { status: status.value, label: status.label, projectId: draft.value.project_id || '' }
  }))
)
// Repositories of the most recently created task, offered as quick picks.
const lastUsedRepositories = computed(() => {
  const last = [...store.tasks].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))[0]
  if (!last) return []
  return (last.repository_ids || [])
    .filter((id) => !(draft.value.repository_ids || []).includes(id))
    .map((id) => store.repositories.find((r) => r.id === id))
    .filter(Boolean)
    .sort((a, b) => a.name.localeCompare(b.name))
})
const groupOptions = computed(() => [
  { value: '', label: 'None' },
  ...store.groups.map((g) => ({ value: g.id, label: g.name }))
])
const projectOptions = computed(() => store.projects.map((project) => ({ value: project.id, label: project.name })))
const draftProject = computed(() => store.projects.find((project) => project.id === draft.value.project_id) || null)
const draftEffectiveHarnessId = computed(() => {
  if (draft.value.harness_id) return draft.value.harness_id
  if (draftProject.value?.harness_id) return draftProject.value.harness_id
  return defaultHarnessId()
})
const draftExecutorLabel = computed(() => {
  const project = draftProject.value
  if (!project) return 'Default executor'
  const harness = store.harnesses.find((entry) => entry.id === project.harness_id)
  return project.harness_id ? `Inherit from project (${harness?.name || project.harness_id})` : 'Inherit from project'
})
const draftModelLabel = computed(() => {
  const project = draftProject.value
  if (!project) return 'Executor default model'
  return project.model ? `Inherit from project (${project.model})` : 'Inherit from project'
})
// Picking a group fills the repository list with that group's repositories.
watch(
  () => draft.value.group_id,
  (id) => {
    const group = store.groups.find((g) => g.id === id)
    if (group) draft.value.repository_ids = [...(group.repository_ids || [])]
  }
)
const importRepoOptions = computed(() => githubRepos.value.map((r) => ({ value: r.id, label: r.name })))

// The sidebar is for work in flight: hide finished and abandoned tasks.
const sidebarTasks = computed(() => store.tasks.filter((p) => !isClosedStatus(p.status)))

function runPaletteItem(item) {
  item.run?.()
}

function isTyping(target) {
  return !!target && (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable)
}

function onGlobalKeydown(event) {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    paletteOpen.value = !paletteOpen.value
    return
  }

  // Cmd/Ctrl+B hides or shows the sidebar (Shift is left to the browser).
  if ((event.metaKey || event.ctrlKey) && !event.shiftKey && event.key.toLowerCase() === 'b') {
    event.preventDefault()
    toggleSidebar()
    return
  }

  // Cmd/Ctrl+N opens the new-task modal (and must beat the browser's own).
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'n') {
    event.preventDefault()
    showNew.value = true
    return
  }

  if (store.hintMode && handleHintKey(event)) return

  if (event.key === 'Escape') {
    if (paletteOpen.value) paletteOpen.value = false
    else if (showNew.value) showNew.value = false
    return
  }

  if (
    event.key.toLowerCase() === 'f' &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.altKey &&
    !isTyping(event.target) &&
    !paletteOpen.value &&
    !showNew.value &&
    hasHintTargets()
  ) {
    event.preventDefault()
    store.hintMode = true
  }
}

// Newest issues first (by number), with a text filter.
const sortedIssues = computed(() => {
  const q = issueFilter.value.trim().toLowerCase()
  const list = [...issues.value].sort((a, b) => (b.number ?? 0) - (a.number ?? 0))
  if (!q) return list
  return list.filter((i) => i.title.toLowerCase().includes(q) || String(i.number).includes(q))
})

async function refresh() {
  store.loading = true
  try {
    await store.loadTasks()
    await store.loadTags()
    // The inbox badge in the nav tracks the same state the tasks do.
    await store.loadInbox().catch(() => {})
    // Drop filters whose tags no longer exist on any task.
    if (store.tagFilter.length) {
      const known = new Set(store.tags.map((tag) => tag.name))
      const kept = store.tagFilter.filter((name) => known.has(name))
      if (kept.length !== store.tagFilter.length) store.tagFilter = kept
    }
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    store.loading = false
  }
}

function resetDraft() {
  draft.value = {
    title: '',
    description: '',
    status: defaultStatusValue(),
    priority: 2,
    harness_id: '',
    model: '',
    tags: [],
    deadline: null,
    repository_ids: [],
    project_id: firstProjectId(),
    group_id: '',
    github_url: '',
    slack_url: ''
  }
  importRepo.value = ''
  issues.value = []
  issueFilter.value = ''
  pickedIssue.value = null
  importUrl.value = ''
  importKind.value = ''
  importPrefill = { title: '', description: '' }
}

function addRepository(id) {
  if (!id) return
  draft.value.repository_ids = [...draft.value.repository_ids, id]
}

// Change a task's status straight from the sidebar list.
async function changeStatus(task, status) {
  if (status === task.status) return
  const previous = task.status
  task.status = status
  try {
    await api.tasks.update(task.id, { status })
  } catch (e) {
    task.status = previous
    store.notify(e.message, true)
  }
}

async function loadIssues() {
  if (!importRepo.value) return
  loadingIssues.value = true
  try {
    issues.value = await api.github.issues({ repository_id: importRepo.value, limit: 25 })
    if (!issues.value.length) store.notify('No open issues in that repository')
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    loadingIssues.value = false
  }
}

// Paste an issue/PR or Slack thread URL into one field; the source is detected.
let urlTimer
function onImportInput() {
  clearTimeout(urlTimer)
  const url = importUrl.value.trim()
  if (!url) {
    resetImport()
    return
  }
  if (SLACK_URL_RE.test(url)) {
    applySlackImport(url)
    return
  }
  if (GITHUB_ISSUE_RE.test(url)) {
    urlTimer = setTimeout(previewFromUrl, 500)
  }
}

async function previewFromUrl() {
  const url = importUrl.value.trim()
  if (!GITHUB_ISSUE_RE.test(url)) return
  loadingIssue.value = true
  try {
    applyIssue(await api.github.issue(url))
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    loadingIssue.value = false
  }
}

function applyIssue(issue) {
  importKind.value = 'github'
  pickedIssue.value = issue.number
  importUrl.value = issue.url || importUrl.value
  draft.value.slack_url = ''
  draft.value.title = issue.title
  draft.value.description = issue.body
  draft.value.github_url = issue.url
  importPrefill = { title: issue.title, description: issue.body }
}

function applySlackImport(url) {
  if (importKind.value === 'github') undoGithubPrefill()
  importKind.value = 'slack'
  pickedIssue.value = null
  draft.value.github_url = ''
  draft.value.slack_url = url
}

// Undo the fields a GitHub preview filled, but only where the user has not edited them.
function undoGithubPrefill() {
  if (draft.value.title === importPrefill.title) draft.value.title = ''
  if (draft.value.description === importPrefill.description) draft.value.description = ''
  importPrefill = { title: '', description: '' }
}

function resetImport() {
  if (importKind.value === 'github') undoGithubPrefill()
  importKind.value = ''
  pickedIssue.value = null
  draft.value.github_url = ''
  draft.value.slack_url = ''
}

function pickIssue(issue) {
  applyIssue(issue)
}

function clearImport() {
  resetImport()
  importUrl.value = ''
}

async function createTask() {
  if (
    !draft.value.project_id ||
    (!draft.value.title.trim() && !draft.value.github_url && !draft.value.slack_url.trim())
  )
    return
  try {
    const task = await api.tasks.create({
      ...draft.value,
      priority: Number(draft.value.priority),
      repository_ids: [...draft.value.repository_ids],
      project_id: draft.value.project_id,
      harness_id: draft.value.harness_id || (draft.value.project_id ? null : defaultHarnessId() || null),
      model: draft.value.model || (draft.value.project_id ? null : ''),
      group_id: draft.value.group_id || null,
      github_url: draft.value.github_url || null,
      slack_url: draft.value.slack_url.trim() || null
    })
    showNew.value = false
    resetDraft()
    await store.loadTasks().catch(() => {})
    store.loadInbox().catch(() => {})
    router.push(`/task/${task.id}`)
  } catch (e) {
    store.notify(e.message, true)
  }
}

async function checkAuth() {
  try {
    const status = await api.auth.status()
    authRequired.value = Boolean(status.auth_enabled)
    authAuthenticated.value = status.authenticated !== false
    authUser.value = status.user || null
    authConfigured.value = status.configured !== false
    authMissing.value = status.missing || []
  } catch (e) {
    authRequired.value = false
    authAuthenticated.value = true
    store.notify(e.message, true)
  } finally {
    authReady.value = true
  }
}

async function signOut() {
  try {
    await api.auth.logout()
  } catch (e) {
    store.notify(e.message, true)
  }
  authAuthenticated.value = false
  authUser.value = null
}

function onUnauthorized() {
  if (!authRequired.value) return
  authAuthenticated.value = false
  authUser.value = null
}

async function loadAppData() {
  await refresh()
  await store.loadGroups().catch(() => {})
  await store.loadProjects().catch(() => {})
  await store.loadRepositories().catch(() => {})
  await store.loadPeople().catch(() => {})
  await store.loadItems().catch(() => {})
  await store.loadHarnesses().catch(() => {})
  await store.loadSettings().catch(() => {})
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('agentic:unauthorized', onUnauthorized)
  await checkAuth()
  if (authRequired.value && !authAuthenticated.value) return
  await loadAppData()
})
onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('agentic:unauthorized', onUnauthorized)
  stopHints()
})
</script>

<template>
  <div v-if="!authReady" class="auth-boot"><span class="spinner"></span></div>
  <LoginScreen
    v-else-if="authRequired && !authAuthenticated"
    :next="loginNext"
    :error="authError"
    :configured="authConfigured"
    :missing="authMissing"
  />
  <div
    v-else
    class="app"
    :class="{
      'sidebar-open': sidebarOpen,
      'sidebar-dragging': sidebarDragging,
      'sidebar-resizing': sidebarResizing,
      'sidebar-hidden': sidebarHidden,
      'sidebar-rail': sidebarIsRail,
      'debug-bar-hidden': !debugBarVisible
    }"
    :style="{ '--sidebar-width': `${sidebarColumnWidth}px` }"
  >
    <aside class="sidebar" :style="sidebarDragStyle">
      <div class="side-brand">
        <router-link to="/" class="brand">
          <svg viewBox="0 0 512 512" aria-hidden="true">
            <path
              d="M124 380 Q112 380 117 368 L226 136 Q233 120 248 120 H268
                   Q281 120 288 136 L340 248 H276 L258 208 L184 368
                   Q179 380 166 380 Z"
              fill="#6ee7b7"
            />
            <path
              d="M244 280 H354 L395 368 Q401 380 388 380 H350
                   Q338 380 333 368 L316 332 H220 Z"
              fill="#eef2f6"
            />
          </svg>
          <span>Agentic</span>
        </router-link>
        <button class="btn sm sidebar-close" aria-label="Close task list" @click="sidebarOpen = false">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none" />
          </svg>
        </button>
      </div>
      <div class="side-scroll">
        <div v-if="store.loading && !store.tasks.length" class="empty"><span class="spinner"></span></div>
        <div v-else-if="!sidebarTasks.length" class="empty">
          {{ store.tasks.length ? 'All caught up.' : 'No tasks yet.' }}
        </div>
        <div v-for="p in sidebarTasks" :key="p.id" class="task-card" :class="{ active: route.params.id === p.id }">
          <StatusSelect
            :model-value="p.status"
            :project-id="p.project_id || ''"
            @update:model-value="(value) => changeStatus(p, value)"
          />
          <router-link :to="`/task/${p.id}`" class="task-link" @click="sidebarOpen = false">
            <span class="t">{{ p.title }}</span>
            <span v-if="p.checklist_open" class="badge checklist" :title="`${p.checklist_open} open checklist items`">{{
              p.checklist_open
            }}</span>
            <span class="faint when">{{ timeAgo(p.updated_at) }}</span>
          </router-link>
        </div>
      </div>

      <nav class="sidebar-nav" aria-label="Primary">
        <div class="sidebar-nav-actions">
          <button
            class="palette-trigger"
            title="Command palette (Ctrl/Cmd+K)"
            aria-label="Open command palette"
            @click="paletteOpen = true"
          >
            <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
              <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2" />
              <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
            </svg>
            <span class="palette-label">Search</span>
            <kbd class="palette-kbd">⌘K</kbd>
          </button>
          <button
            class="btn primary new-task"
            title="New task (Ctrl/Cmd+N)"
            aria-label="New task"
            @click="showNew = true"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
              <path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none" />
            </svg>
            <span class="new-task-label">New task</span>
          </button>
        </div>
        <div v-if="visibleSidebarNav.length" class="sidebar-nav-links" :style="{ '--nav-cols': sidebarNavColumns }">
          <router-link
            v-for="item in visibleSidebarNav"
            :key="item.id"
            :to="item.to"
            class="nav-link"
            :class="{ active: item.routeNames.includes(route.name) }"
            :title="item.label"
            :aria-label="item.label"
            @click="sidebarOpen = false"
          >
            <Icon :name="item.icon" :size="20" />
            <span v-if="item.badge === 'inbox' && store.inboxCount" class="nav-badge" aria-hidden="true">{{
              store.inboxCount
            }}</span>
          </router-link>
        </div>
      </nav>
      <div v-if="authRequired" class="sidebar-account">
        <img
          v-if="authUser && authUser.picture_url"
          class="sidebar-account-avatar"
          :src="authUser.picture_url"
          :alt="authUser.name || authUser.email"
          referrerpolicy="no-referrer"
        />
        <span v-else class="sidebar-account-avatar sidebar-account-initial" aria-hidden="true">{{
          ((authUser && (authUser.name || authUser.email)) || '?').slice(0, 1).toUpperCase()
        }}</span>
        <span class="sidebar-account-name" :title="(authUser && authUser.email) || ''">{{
          (authUser && (authUser.name || authUser.email)) || 'Signed in'
        }}</span>
        <button
          type="button"
          class="btn sm ghost sidebar-signout"
          title="Sign out"
          aria-label="Sign out"
          @click="signOut"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
            <path
              d="M10 5H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h4M15 8l4 4-4 4M19 12H9"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <span class="sidebar-signout-label">Sign out</span>
        </button>
      </div>
      <div
        class="sidebar-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize task list"
        :aria-valuenow="sidebarWidth"
        :aria-valuemin="SIDEBAR_MIN_PX"
        :aria-valuemax="SIDEBAR_MAX_PX"
        tabindex="0"
        title="Drag to resize, double-click to reset"
        @pointerdown="startResize"
        @keydown="onResizerKeydown"
        @dblclick="resetSidebarWidth"
      ></div>
    </aside>

    <div v-if="sidebarOpen || sidebarDragging" class="sidebar-backdrop" @click="sidebarOpen = false"></div>

    <main class="main">
      <button
        class="btn menu-btn"
        data-no-hint
        :title="sidebarToggleLabel()"
        :aria-label="sidebarToggleLabel()"
        :aria-expanded="sidebarExpanded()"
        @click="toggleSidebar"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <rect x="3" y="4.5" width="18" height="15" rx="2.6" fill="none" stroke="currentColor" stroke-width="1.7" />
          <path d="M9.1 5.4v13.2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" fill="none" />
        </svg>
      </button>
      <span v-if="pageIcon" class="page-icon" aria-hidden="true">
        <Icon :name="pageIcon" :size="20" />
      </span>
      <router-view :key="route.fullPath" @changed="refresh" />
    </main>

    <div v-if="showNew" class="modal-backdrop" @click.self="showNew = false">
      <div class="modal">
        <h1 style="margin-bottom: 14px">New task</h1>

        <div class="field">
          <label>Import from GitHub or Slack (optional)</label>
          <input
            v-model="importUrl"
            class="input"
            placeholder="Paste an issue, PR, or Slack thread URL…"
            @input="onImportInput"
            @keyup.enter="previewFromUrl"
          />
          <p v-if="loadingIssue" class="faint" style="margin: 6px 0 0"><span class="spinner"></span> Loading issue…</p>
          <p v-else-if="pickedIssue" class="faint" style="margin: 6px 0 0">
            Importing <a :href="draft.github_url" target="_blank">#{{ pickedIssue }}</a>
            <button class="btn sm ghost" @click="clearImport">clear</button>
          </p>
          <p v-else-if="draft.slack_url" class="faint" style="margin: 6px 0 0">
            Importing the Slack thread; an agent names the task and summarizes the discussion.
            <button class="btn sm ghost" @click="clearImport">clear</button>
          </p>

          <details style="margin-top: 8px">
            <summary class="faint" style="cursor: pointer">or pick from a repository</summary>
            <div class="row" style="margin-top: 8px">
              <SearchSelect
                v-model="importRepo"
                class="grow"
                :options="importRepoOptions"
                placeholder="Choose a repository…"
              />
              <button class="btn" :disabled="!importRepo || loadingIssues" @click="loadIssues">
                <span v-if="loadingIssues" class="spinner"></span> Load issues
              </button>
            </div>
            <input
              v-if="issues.length"
              v-model="issueFilter"
              class="input"
              style="margin-top: 8px"
              placeholder="Filter issues…"
            />
            <div v-if="issues.length" class="issue-list">
              <button v-for="issue in sortedIssues" :key="issue.number" class="issue-row" @click="pickIssue(issue)">
                <span class="badge ok">{{ issue.state.toLowerCase() }}</span>
                <span class="grow">#{{ issue.number }} {{ issue.title }}</span>
                <span v-if="issue.author" class="faint">{{ issue.author }}</span>
              </button>
            </div>
            <p v-if="!githubRepos.length" class="faint" style="margin: 6px 0 0">
              No GitHub repositories registered. Add one in <router-link to="/repositories">Repositories</router-link>.
            </p>
          </details>
        </div>

        <div class="field">
          <label>Title</label>
          <input v-model="draft.title" class="input" placeholder="What needs to be solved?" @keyup.enter="createTask" />
        </div>
        <div class="field">
          <label>Description</label>
          <MentionTextarea
            v-model="draft.description"
            class="textarea"
            placeholder="Context, links, anything… Use @ to mention a person, an item, a task, or a date."
          />
        </div>
        <div class="field">
          <label>Status</label>
          <SearchSelect v-model="draft.status" :options="statusOptions" :sort="false" placeholder="Status" />
        </div>
        <div class="field">
          <label>Priority</label>
          <SearchSelect v-model="draft.priority" :options="priorityOptions" :sort="false" placeholder="Priority" />
        </div>
        <div class="field">
          <label>Project</label>
          <SearchSelect v-model="draft.project_id" :options="projectOptions" placeholder="Choose a project" />
          <p v-if="!store.projects.length" class="faint" style="margin: 6px 0 0">
            Create a project first on the <router-link to="/projects">Projects</router-link> page.
          </p>
        </div>
        <div class="field">
          <label>Executor</label>
          <ExecutorSelect v-model="draft.harness_id" variant="field" allow-empty :empty-label="draftExecutorLabel" />
        </div>
        <div class="field">
          <label>Model</label>
          <ModelSelect
            v-model="draft.model"
            :harness-id="draftEffectiveHarnessId"
            variant="field"
            allow-empty
            :empty-label="draftModelLabel"
          />
        </div>
        <div class="field">
          <label>Deadline (optional)</label>
          <DeadlinePicker v-model="draft.deadline" />
        </div>
        <div class="field">
          <label>Tags (optional)</label>
          <TagInput v-model="draft.tags" :suggestions="store.tags" placeholder="+ Add tag" />
        </div>
        <div class="field">
          <label>Repository group (optional)</label>
          <SearchSelect v-model="draft.group_id" :options="groupOptions" placeholder="None" />
          <p class="faint" style="margin: 6px 0 0">Picking a group fills in its repositories below.</p>
        </div>
        <div class="field">
          <label>Repositories (optional)</label>
          <RepositorySelect
            v-model="draft.repository_ids"
            :repositories="store.repositories"
            empty-label="none registered"
          />
          <div v-if="lastUsedRepositories.length" class="row" style="margin-top: 6px">
            <span class="faint">last used:</span>
            <button
              v-for="repo in lastUsedRepositories"
              :key="repo.id"
              class="chip chip-add"
              title="Add this repository"
              @click="addRepository(repo.id)"
            >
              + {{ repo.name }}
            </button>
          </div>
        </div>
        <div class="row" style="justify-content: flex-end">
          <button class="btn ghost" @click="showNew = false">Cancel</button>
          <button
            class="btn primary"
            :disabled="!draft.project_id || (!draft.title.trim() && !draft.github_url && !draft.slack_url.trim())"
            @click="createTask"
          >
            Create
          </button>
        </div>
      </div>
    </div>

    <div v-if="store.toast" class="toast" :class="{ err: store.toast.isError }">{{ store.toast.message }}</div>

    <div v-if="store.hintMode" class="hint-banner">
      Type the label over a control to focus it · <span class="mono">Enter</span> to confirm a shorter label ·
      <span class="mono">Backspace</span> to undo · <span class="mono">Esc</span> to exit
    </div>

    <span
      v-for="badge in hintBadges"
      v-show="!badge.hidden"
      :key="badge.key"
      class="hint-badge"
      :class="{ dimmed: badge.dimmed }"
      :style="{ left: badge.left + 'px', top: badge.top + 'px' }"
      >{{ badge.key }}</span
    >

    <CommandPalette v-if="paletteOpen" :items="paletteItems" @select="runPaletteItem" @close="paletteOpen = false" />
    <StatusBar v-if="debugBarVisible" />
  </div>
</template>
