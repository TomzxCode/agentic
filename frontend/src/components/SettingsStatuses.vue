<script setup>
import { ref, watch } from 'vue'
import { api } from '../api'
import { store } from '../store'
import {
  DEFAULT_TASK_STATUSES,
  REQUIRED_STATUS_VALUES,
  parseTaskStatuses,
  statusValueFromLabel,
  uniqueStatusValue
} from '../statuses'

// The "Task statuses" settings section: the ordered status vocabulary, saved as
// one JSON string. The page shell supplies the raw overrides/defaults; this
// component seeds its draft from them.
const props = defineProps({
  overrides: { type: Object, default: () => ({}) },
  defaults: { type: Object, default: () => ({}) }
})
const emit = defineEmits(['changed'])

const drafts = ref([])
const saving = ref(false)
const saved = ref(false)
let savedTimer
let seq = 0

function draft(status) {
  seq += 1
  return {
    key: seq,
    value: status.value,
    label: status.label,
    emoji: status.emoji || '',
    closed: Boolean(status.closed)
  }
}

watch(
  () => props.overrides.task_statuses ?? props.defaults.task_statuses,
  (raw) => {
    drafts.value = parseTaskStatuses(raw).map(draft)
  },
  { immediate: true }
)

function required(status) {
  return REQUIRED_STATUS_VALUES.includes(status.value)
}

function move(index, delta) {
  const target = index + delta
  if (target < 0 || target >= drafts.value.length) return
  const rows = [...drafts.value]
  const [row] = rows.splice(index, 1)
  rows.splice(target, 0, row)
  drafts.value = rows
}

function add() {
  drafts.value.push({ key: ++seq, value: '', label: '', emoji: '🏷️', closed: false })
}

function remove(index) {
  if (required(drafts.value[index])) return
  drafts.value.splice(index, 1)
}

async function save() {
  const missing = drafts.value.find((status) => !status.label.trim())
  if (missing) {
    store.notify('Every status needs a label', true)
    return
  }
  const statuses = []
  const used = new Set(drafts.value.map((status) => status.value).filter(Boolean))
  for (const status of drafts.value) {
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
      label: status.label.trim(),
      emoji: status.emoji.trim(),
      closed: Boolean(status.closed) || required(status)
    })
  }
  saving.value = true
  try {
    await api.settings.update({ task_statuses: JSON.stringify(statuses) })
    await store.loadSettings()
    drafts.value = store.statuses.map(draft)
    emit('changed')
    saved.value = true
    clearTimeout(savedTimer)
    savedTimer = setTimeout(() => (saved.value = false), 1500)
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    saving.value = false
  }
}

async function reset() {
  drafts.value = DEFAULT_TASK_STATUSES.map(draft)
  await save()
}
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>Task statuses</h2>
      <span v-if="saving" class="faint">saving…</span>
      <span v-else-if="saved" class="faint">saved</span>
    </div>
    <p class="faint" style="margin-top: 0">
      The statuses a task can be in, in the order pickers and badges show them. The emoji is the status icon. A closed
      status leaves the focus stack and is hidden from the in-flight list.
    </p>
    <div v-for="(status, index) in drafts" :key="status.key" class="status-row row">
      <div class="status-order">
        <button class="btn sm ghost" type="button" title="Move up" :disabled="index === 0" @click="move(index, -1)">
          ↑
        </button>
        <button
          class="btn sm ghost"
          type="button"
          title="Move down"
          :disabled="index === drafts.length - 1"
          @click="move(index, 1)"
        >
          ↓
        </button>
      </div>
      <input v-model="status.emoji" class="input status-emoji-input" placeholder="Emoji" aria-label="Emoji" />
      <input v-model="status.label" class="input grow" placeholder="Status name" aria-label="Status name" />
      <code v-if="status.value" class="faint status-value" :title="status.value">{{ status.value }}</code>
      <label class="row status-closed" :title="required(status) ? 'Done and Archived are always closed' : ''">
        <input v-model="status.closed" type="checkbox" :disabled="required(status)" />
        Closed
      </label>
      <button class="btn sm danger" type="button" title="Remove" :disabled="required(status)" @click="remove(index)">
        ✕
      </button>
    </div>
    <p v-if="!drafts.length" class="faint" style="margin-top: 8px">No statuses configured.</p>
    <p class="faint" style="margin: 10px 0 0">
      Done and Archived are required because the stack, the process view, and the cycle-time metrics depend on them. A
      status that tasks still use cannot be removed; move those tasks first.
    </p>
    <div class="row" style="margin-top: 10px">
      <button class="btn" type="button" @click="add">Add status</button>
      <button class="btn primary" type="button" :disabled="saving" @click="save">Save statuses</button>
      <button class="btn ghost" type="button" @click="reset">Reset to defaults</button>
    </div>
  </section>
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
</style>
