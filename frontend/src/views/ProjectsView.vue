<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { REQUIRED_STATUS_VALUES, statusValueFromLabel, uniqueStatusValue } from '../statuses'
import { store } from '../store'
import EntityCard from '../components/EntityCard.vue'
import ExecutorSelect from '../components/ExecutorSelect.vue'
import ModelSelect from '../components/ModelSelect.vue'
import RepositorySelect from '../components/RepositorySelect.vue'

const router = useRouter()

const draft = reactive({ name: '', description: '', harness_id: '', model: '', repository_ids: [] })
const createStatuses = ref([])
const editingId = ref('')
const editDraft = reactive({ name: '', description: '', harness_id: '', model: '', repository_ids: [] })
const editStatuses = ref([])
const busy = ref(false)
let statusSeq = 0

function statusDraft(status) {
  return {
    key: ++statusSeq,
    value: status.value,
    label: status.label,
    emoji: status.emoji || '',
    closed: Boolean(status.closed)
  }
}

function requiredStatus(status) {
  return REQUIRED_STATUS_VALUES.includes(status.value)
}

function moveStatus(list, index, delta) {
  const target = index + delta
  if (target < 0 || target >= list.length) return
  const next = [...list]
  const [row] = next.splice(index, 1)
  next.splice(target, 0, row)
  list.splice(0, list.length, ...next)
}

function addStatus(list) {
  list.push({ key: ++statusSeq, value: '', label: '', emoji: '🏷️', closed: false })
}

function removeStatus(list, index) {
  if (requiredStatus(list[index])) return
  list.splice(index, 1)
}

function serializedStatuses(list) {
  if (list.some((status) => !String(status.label || '').trim())) {
    store.notify('Every status needs a label', true)
    return null
  }
  const statuses = []
  const used = new Set(list.map((status) => status.value).filter(Boolean))
  for (const status of list) {
    let value = status.value
    if (!value) {
      value = uniqueStatusValue(
        statusValueFromLabel(status.label),
        [...used].map((item) => ({ value: item }))
      )
      used.add(value)
    }
    statuses.push({
      value,
      label: String(status.label).trim(),
      emoji: String(status.emoji || '').trim(),
      closed: Boolean(status.closed) || REQUIRED_STATUS_VALUES.includes(value)
    })
  }
  return statuses
}

async function load() {
  await store.loadProjects().catch((e) => store.notify(e.message, true))
}

function payloadFor(source, original, statuses) {
  const body = {
    name: source.name.trim(),
    description: source.description,
    task_statuses: statuses,
    repository_ids: [...(source.repository_ids || [])]
  }
  if (source.harness_id) body.harness_id = source.harness_id
  else if (original?.harness_id) body.harness_id = null
  if (source.model) body.model = source.model
  else if (original?.model) body.model = null
  return body
}

async function create() {
  if (!draft.name.trim() || busy.value) return
  const statuses = serializedStatuses(createStatuses.value)
  if (!statuses) return
  busy.value = true
  try {
    await api.projects.create(payloadFor(draft, null, statuses))
    draft.name = ''
    draft.description = ''
    draft.harness_id = ''
    draft.model = ''
    draft.repository_ids = []
    createStatuses.value = store.statuses.map(statusDraft)
    await load()
    store.notify('Project added')
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    busy.value = false
  }
}

function startEdit(project) {
  editingId.value = project.id
  editDraft.name = project.name
  editDraft.description = project.description || ''
  editDraft.harness_id = project.harness_id || ''
  editDraft.model = project.model || ''
  editDraft.repository_ids = [...(project.repository_ids || [])]
  const statuses = project.task_statuses?.length ? project.task_statuses : store.statuses
  editStatuses.value = statuses.map(statusDraft)
}

async function saveEdit(project) {
  if (!editDraft.name.trim()) {
    store.notify('Name is required', true)
    return
  }
  const statuses = serializedStatuses(editStatuses.value)
  if (!statuses) return
  try {
    await api.projects.update(project.id, payloadFor(editDraft, project, statuses))
    editingId.value = ''
    await load()
  } catch (e) {
    store.notify(e.message, true)
  }
}

async function remove(project) {
  const count = project.task_count || 0
  if (count) {
    store.notify(
      `Move or delete the ${count} task${count === 1 ? '' : 's'} in ${project.name} before deleting it`,
      true
    )
    return
  }
  if (!confirm(`Delete ${project.name}?`)) return
  try {
    await api.projects.remove(project.id)
    if (store.projectFilter.includes(project.id)) store.projectFilter = []
    await load()
  } catch (e) {
    store.notify(e.message, true)
  }
}

function harnessName(id) {
  return store.harnesses.find((harness) => harness.id === id)?.name || id
}

function repoName(id) {
  return store.repositories.find((repository) => repository.id === id)?.name || id
}

function openTasks(project) {
  store.projectFilter = [project.id]
  router.push('/')
}

onMounted(async () => {
  await store.loadHarnesses().catch(() => {})
  await store.loadSettings().catch(() => {})
  await store.loadRepositories().catch(() => {})
  createStatuses.value = store.statuses.map(statusDraft)
  await load()
})
</script>

<template>
  <div>
    <div class="row" style="justify-content: space-between; align-items: baseline; margin-bottom: 12px">
      <h1 style="margin: 0">Projects</h1>
      <span class="faint">{{ store.projects.length }} project{{ store.projects.length === 1 ? '' : 's' }}</span>
    </div>

    <div class="row" style="gap: 8px; margin-bottom: 16px; flex-wrap: wrap">
      <input v-model="draft.name" class="input grow" placeholder="Add a project by name…" @keyup.enter="create" />
      <input
        v-model="draft.description"
        class="input grow"
        placeholder="Description (optional)"
        @keyup.enter="create"
      />
    </div>
    <div class="row" style="gap: 8px; margin-bottom: 16px; flex-wrap: wrap">
      <ExecutorSelect
        v-model="draft.harness_id"
        class="grow"
        variant="field"
        allow-empty
        empty-label="Default executor"
        placeholder="Default executor"
      />
      <ModelSelect
        v-model="draft.model"
        class="grow"
        variant="field"
        allow-empty
        empty-label="Executor default model"
        placeholder="Default model"
        :harness-id="draft.harness_id"
      />
      <button class="btn primary" :disabled="busy || !draft.name.trim()" @click="create">
        <span v-if="busy" class="spinner"></span> Add
      </button>
    </div>

    <div class="field project-repositories-new">
      <label>Repositories</label>
      <RepositorySelect
        v-model="draft.repository_ids"
        :repositories="store.repositories"
        empty-label="Add repositories in Settings first."
      />
    </div>

    <section class="panel project-statuses-new">
      <div class="panel-head">
        <h2>Task statuses for the new project</h2>
      </div>
      <p class="faint" style="margin-top: 0">
        Starts from the current task statuses. Edit, reorder, add, or remove statuses before creating the project; every
        status needs a label and Done and Archived stay closed.
      </p>
      <div v-for="(status, index) in createStatuses" :key="status.key" class="status-row row">
        <div class="status-order">
          <button
            class="btn sm ghost"
            type="button"
            title="Move up"
            :disabled="index === 0"
            @click="moveStatus(createStatuses, index, -1)"
          >
            ↑
          </button>
          <button
            class="btn sm ghost"
            type="button"
            title="Move down"
            :disabled="index === createStatuses.length - 1"
            @click="moveStatus(createStatuses, index, 1)"
          >
            ↓
          </button>
        </div>
        <input v-model="status.emoji" class="input status-emoji-input" placeholder="Emoji" aria-label="Emoji" />
        <input v-model="status.label" class="input grow" placeholder="Status name" aria-label="Status name" />
        <code v-if="status.value" class="faint status-value" :title="status.value">{{ status.value }}</code>
        <label class="row status-closed" :title="requiredStatus(status) ? 'Done and Archived are always closed' : ''">
          <input v-model="status.closed" type="checkbox" :disabled="requiredStatus(status)" />
          Closed
        </label>
        <button
          class="btn sm danger"
          type="button"
          title="Remove"
          :disabled="requiredStatus(status)"
          @click="removeStatus(createStatuses, index)"
        >
          ✕
        </button>
      </div>
      <button class="btn" type="button" @click="addStatus(createStatuses)">Add status</button>
    </section>

    <div v-if="!store.projects.length" class="empty">No projects yet.</div>

    <template v-for="project in store.projects" :key="project.id">
      <EntityCard v-if="editingId !== project.id">
        <template #title>
          <span class="title">{{ project.name }}</span>
        </template>
        <template #actions>
          <span v-if="project.harness_id" class="badge">{{ harnessName(project.harness_id) }}</span>
          <span v-if="project.model" class="badge mono">{{ project.model }}</span>
          <span v-if="project.repository_ids?.length" class="badge">
            {{ project.repository_ids.length }} repo{{ project.repository_ids.length === 1 ? '' : 's' }}
          </span>
          <span class="badge">{{ project.task_statuses?.length || store.statuses.length }} statuses</span>
          <span class="badge">{{ project.task_count || 0 }} task{{ project.task_count === 1 ? '' : 's' }}</span>
          <button class="btn sm ghost" @click="openTasks(project)">Tasks</button>
          <button class="btn sm" @click="startEdit(project)">Edit</button>
          <button class="btn sm danger" @click="remove(project)">Delete</button>
        </template>
        <div v-if="project.description" class="faint">{{ project.description }}</div>
        <template #meta>
          <div v-if="project.task_statuses?.length" class="faint project-status-summary">
            {{ project.task_statuses.map((status) => `${status.emoji || ''} ${status.label}`.trim()).join(' · ') }}
          </div>
          <div v-if="project.repository_ids?.length" class="faint mono project-repo-summary">
            {{ project.repository_ids.map(repoName).join(' · ') }}
          </div>
        </template>
      </EntityCard>

      <div v-else class="item">
        <div class="field"><label>Name</label><input v-model="editDraft.name" class="input" /></div>
        <div class="field"><label>Description</label><input v-model="editDraft.description" class="input" /></div>
        <div class="row" style="gap: 8px; flex-wrap: wrap">
          <ExecutorSelect
            v-model="editDraft.harness_id"
            class="grow"
            variant="field"
            allow-empty
            empty-label="Default executor"
          />
          <ModelSelect
            v-model="editDraft.model"
            class="grow"
            variant="field"
            allow-empty
            empty-label="Executor default model"
            :harness-id="editDraft.harness_id"
          />
        </div>
        <div class="field project-repositories-edit">
          <label>Repositories</label>
          <RepositorySelect
            v-model="editDraft.repository_ids"
            :repositories="store.repositories"
            empty-label="Add repositories in Settings first."
          />
        </div>
        <h2 class="project-statuses-heading">Task statuses</h2>
        <div v-for="(status, index) in editStatuses" :key="status.key" class="status-row row">
          <div class="status-order">
            <button
              class="btn sm ghost"
              type="button"
              title="Move up"
              :disabled="index === 0"
              @click="moveStatus(editStatuses, index, -1)"
            >
              ↑
            </button>
            <button
              class="btn sm ghost"
              type="button"
              title="Move down"
              :disabled="index === editStatuses.length - 1"
              @click="moveStatus(editStatuses, index, 1)"
            >
              ↓
            </button>
          </div>
          <input v-model="status.emoji" class="input status-emoji-input" placeholder="Emoji" aria-label="Emoji" />
          <input v-model="status.label" class="input grow" placeholder="Status name" aria-label="Status name" />
          <code v-if="status.value" class="faint status-value" :title="status.value">{{ status.value }}</code>
          <label class="row status-closed" :title="requiredStatus(status) ? 'Done and Archived are always closed' : ''">
            <input v-model="status.closed" type="checkbox" :disabled="requiredStatus(status)" />
            Closed
          </label>
          <button
            class="btn sm danger"
            type="button"
            title="Remove"
            :disabled="requiredStatus(status)"
            @click="removeStatus(editStatuses, index)"
          >
            ✕
          </button>
        </div>
        <button class="btn" type="button" @click="addStatus(editStatuses)">Add status</button>
        <div class="row" style="justify-content: flex-end; margin-top: 12px">
          <button class="btn ghost" @click="editingId = ''">Cancel</button>
          <button class="btn primary" @click="saveEdit(project)">Save</button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.status-row {
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  flex-wrap: wrap;
}
.status-order {
  display: flex;
  gap: 2px;
}
.status-order .btn {
  min-width: 30px;
  padding: 4px 6px;
}
.status-emoji-input {
  width: 66px;
  text-align: center;
}
.status-value {
  font-size: 11px;
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.status-closed {
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
  white-space: nowrap;
}
.project-statuses-new {
  margin-bottom: 16px;
}
.project-repositories-new,
.project-repositories-edit {
  margin-bottom: 16px;
}
.project-status-summary {
  white-space: normal;
}
.project-repo-summary {
  white-space: normal;
}
.project-statuses-heading {
  margin: 14px 0 4px;
  font-size: 14px;
}
</style>
