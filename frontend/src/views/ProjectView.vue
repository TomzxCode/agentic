<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { REQUIRED_STATUS_VALUES, statusValueFromLabel, uniqueStatusValue } from '../statuses'
import { store } from '../store'
import ExecutorSelect from '../components/ExecutorSelect.vue'
import ModelSelect from '../components/ModelSelect.vue'
import RepositorySelect from '../components/RepositorySelect.vue'

const props = defineProps({ id: { type: String, required: true } })
const router = useRouter()

const project = ref(null)
const loading = ref(true)
const notFound = ref(false)
const busy = ref(false)
const draft = reactive({ name: '', description: '', harness_id: '', model: '', repository_ids: [] })
const statuses = ref([])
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

function moveStatus(index, delta) {
  const target = index + delta
  if (target < 0 || target >= statuses.value.length) return
  const next = [...statuses.value]
  const [row] = next.splice(index, 1)
  next.splice(target, 0, row)
  statuses.value = next
}

function addStatus() {
  statuses.value = [...statuses.value, { key: ++statusSeq, value: '', label: '', emoji: '🏷️', closed: false }]
}

function removeStatus(index) {
  if (requiredStatus(statuses.value[index])) return
  statuses.value = statuses.value.filter((_, position) => position !== index)
}

function serializedStatuses() {
  if (statuses.value.some((status) => !String(status.label || '').trim())) {
    store.notify('Every status needs a label', true)
    return null
  }
  const result = []
  const used = new Set(statuses.value.map((status) => status.value).filter(Boolean))
  for (const status of statuses.value) {
    let value = status.value
    if (!value) {
      value = uniqueStatusValue(
        statusValueFromLabel(status.label),
        [...used].map((item) => ({ value: item }))
      )
      used.add(value)
    }
    result.push({
      value,
      label: String(status.label).trim(),
      emoji: String(status.emoji || '').trim(),
      closed: Boolean(status.closed) || REQUIRED_STATUS_VALUES.includes(value)
    })
  }
  return result
}

function payload() {
  const statusesValue = serializedStatuses()
  if (!statusesValue) return null
  const body = {
    name: draft.name.trim(),
    description: draft.description,
    task_statuses: statusesValue,
    repository_ids: [...(draft.repository_ids || [])]
  }
  if (draft.harness_id) body.harness_id = draft.harness_id
  else if (project.value?.harness_id) body.harness_id = null
  if (draft.model) body.model = draft.model
  else if (project.value?.model) body.model = null
  return body
}

function applyProject(data) {
  project.value = data
  draft.name = data.name
  draft.description = data.description || ''
  draft.harness_id = data.harness_id || ''
  draft.model = data.model || ''
  draft.repository_ids = [...(data.repository_ids || [])]
  const list = data.task_statuses?.length ? data.task_statuses : store.statuses
  statuses.value = list.map(statusDraft)
}

async function load() {
  try {
    applyProject(await api.projects.get(props.id))
  } catch {
    notFound.value = true
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!draft.name.trim()) {
    store.notify('Name is required', true)
    return
  }
  if (busy.value) return
  const body = payload()
  if (!body) return
  busy.value = true
  try {
    await api.projects.update(props.id, body)
    await store.loadProjects().catch(() => {})
    store.notify('Project updated')
    router.push('/projects')
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    busy.value = false
  }
}

function cancel() {
  router.push('/projects')
}

onMounted(async () => {
  await store.loadHarnesses().catch(() => {})
  await store.loadSettings().catch(() => {})
  await store.loadRepositories().catch(() => {})
  await load()
})
</script>

<template>
  <div>
    <router-link class="btn sm ghost" to="/projects" style="margin-bottom: 12px">← Projects</router-link>

    <div v-if="loading" class="empty"><span class="spinner"></span></div>
    <div v-else-if="notFound" class="empty">
      Project not found.
      <router-link to="/projects">Back to projects</router-link>
    </div>
    <template v-else>
      <h1 style="margin: 0 0 12px">Edit project</h1>

      <div class="field"><label>Name</label><input v-model="draft.name" class="input" /></div>
      <div class="field"><label>Description</label><input v-model="draft.description" class="input" /></div>
      <div class="row project-defaults">
        <ExecutorSelect
          v-model="draft.harness_id"
          class="grow"
          variant="field"
          allow-empty
          empty-label="Default executor"
        />
        <ModelSelect
          v-model="draft.model"
          class="grow"
          variant="field"
          allow-empty
          empty-label="Executor default model"
          :harness-id="draft.harness_id"
        />
      </div>
      <div class="field project-repositories-edit">
        <label>Repositories</label>
        <RepositorySelect
          v-model="draft.repository_ids"
          :repositories="store.repositories"
          empty-label="Add repositories in Settings first."
        />
      </div>
      <h2 class="project-statuses-heading">Task statuses</h2>
      <div v-for="(status, index) in statuses" :key="status.key" class="status-row row">
        <div class="status-order">
          <button
            class="btn sm ghost"
            type="button"
            title="Move up"
            :disabled="index === 0"
            @click="moveStatus(index, -1)"
          >
            ↑
          </button>
          <button
            class="btn sm ghost"
            type="button"
            title="Move down"
            :disabled="index === statuses.length - 1"
            @click="moveStatus(index, 1)"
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
          @click="removeStatus(index)"
        >
          ✕
        </button>
      </div>
      <button class="btn project-add-status" type="button" @click="addStatus">Add status</button>
      <div class="row project-form-actions">
        <button class="btn ghost" type="button" @click="cancel">Cancel</button>
        <button class="btn primary" type="button" :disabled="busy" @click="save">
          <span v-if="busy" class="spinner"></span>
          Save
        </button>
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
.project-repositories-edit {
  margin-bottom: 16px;
}
.project-statuses-heading {
  margin: 14px 0 4px;
  font-size: 14px;
}
.project-form-actions {
  justify-content: flex-end;
  margin-top: 12px;
}

@media (max-width: 760px) {
  .project-defaults {
    flex-direction: column;
    align-items: stretch;
  }
  .project-defaults > * {
    width: 100%;
  }
  .status-row {
    display: grid;
    grid-template-columns: 72px minmax(0, 1fr) auto;
    grid-template-areas:
      'order order remove'
      'emoji label label'
      'closed closed value';
    gap: 8px;
    margin-top: 10px;
    padding: 10px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--bg-2);
  }
  .status-row > .status-order {
    grid-area: order;
  }
  .status-row > .status-emoji-input {
    grid-area: emoji;
    width: 100%;
  }
  .status-row > input.grow {
    grid-area: label;
  }
  .status-row > .status-value {
    grid-area: value;
    justify-self: end;
  }
  .status-row > .status-closed {
    grid-area: closed;
  }
  .status-row > .btn.danger {
    grid-area: remove;
    justify-self: end;
    min-width: 44px;
  }
  .status-order .btn {
    min-width: 40px;
  }
  .project-add-status {
    width: 100%;
    margin-top: 10px;
  }
  .project-form-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .project-form-actions .btn {
    width: 100%;
  }
}
</style>
