<script setup>
import { computed } from 'vue'
import { deadlineInfo, formatDeadline, snoozeInfo, store, timeAgo, waitingInfo } from '../store'
import { TASK_COLUMNS } from '../taskColumns'
import PrioritySelect from './PrioritySelect.vue'
import StatusSelect from './StatusSelect.vue'

// One task as a table row. The columns prop carries the ordered field ids the
// user chose in the display options, so a row renders exactly the same fields
// and order as its table header.
const props = defineProps({
  task: { type: Object, required: true },
  columns: { type: Array, default: () => [] },
  people: { type: Array, default: () => [] },
  selected: { type: Boolean, default: false }
})

defineEmits(['change-status', 'change-priority', 'toggle'])

const labels = Object.fromEntries(TASK_COLUMNS.map((column) => [column.id, column.label]))
const columnLabel = (id) => labels[id] || id

const peopleById = computed(() => Object.fromEntries(props.people.map((person) => [person.id, person])))
const linkedPeople = computed(() => (props.task.person_ids || []).map((id) => peopleById.value[id]).filter(Boolean))
const executorName = computed(
  () => store.harnesses.find((harness) => harness.id === props.task.harness_id)?.name || props.task.harness_id || ''
)
const deadline = computed(() => deadlineInfo(props.task.deadline))
const snooze = computed(() => snoozeInfo(props.task))
const waiting = computed(() => waitingInfo(props.task))
const waitingName = computed(() => waiting.value?.name || peopleById.value[waiting.value?.personId]?.name || 'someone')
const nextItem = computed(() => props.task.next_checklist_item)
const age = computed(() => {
  const created = timeAgo(props.task.created_at)
  const updated = timeAgo(props.task.updated_at)
  if (created && updated && created !== updated) return `created ${created} · updated ${updated}`
  if (created) return `created ${created}`
  return updated ? `updated ${updated}` : ''
})
</script>

<template>
  <tr class="task-row select-item" :class="{ selected }">
    <td class="task-col-select">
      <input
        type="checkbox"
        class="row-check"
        :checked="selected"
        :aria-label="`Select ${task.title}`"
        @change="$emit('toggle', task.id)"
      />
    </td>
    <td v-for="column in columns" :key="column" :class="`task-col-${column}`" :data-label="columnLabel(column)">
      <template v-if="column === 'status'">
        <StatusSelect :model-value="task.status" @update:model-value="(value) => $emit('change-status', task, value)" />
      </template>
      <template v-else-if="column === 'priority'">
        <PrioritySelect
          :model-value="task.priority"
          title="Change priority"
          @update:model-value="(value) => $emit('change-priority', task, Number(value))"
        />
      </template>
      <template v-else-if="column === 'title'">
        <router-link :to="`/task/${task.id}`" class="title">{{ task.title }}</router-link>
      </template>
      <template v-else-if="column === 'executor'">
        <span v-if="executorName" class="faint">{{ executorName }}</span>
      </template>
      <template v-else-if="column === 'model'">
        <span v-if="task.model" class="faint mono">{{ task.model }}</span>
      </template>
      <template v-else-if="column === 'people'">
        <span v-if="linkedPeople.length" class="task-people">
          <button
            v-for="person in linkedPeople"
            :key="person.id"
            type="button"
            class="person-chip"
            :class="{ active: store.personFilter.includes(person.id) }"
            :title="`Filter by ${person.name}`"
            @click="store.togglePersonFilter(person.id)"
          >
            {{ person.name }}
          </button>
        </span>
      </template>
      <template v-else-if="column === 'deadline'">
        <span
          v-if="deadline"
          class="badge"
          :class="deadline.tone"
          :title="`Deadline: ${formatDeadline(task.deadline)}`"
        >
          {{ deadline.label }}
        </span>
      </template>
      <template v-else-if="column === 'state'">
        <span v-if="snooze || waiting" class="task-state">
          <span v-if="snooze" class="badge" :title="`Snoozed until ${formatDeadline(snooze.until)}`">
            {{ snooze.label }}
          </span>
          <span
            v-if="waiting"
            class="badge"
            :class="waiting.due ? 'danger' : 'warn'"
            :title="
              waiting.followUpAt
                ? `Waiting on ${waitingName}, check back ${formatDeadline(waiting.followUpAt)}`
                : `Waiting on ${waitingName}`
            "
          >
            Waiting on {{ waitingName }}
          </span>
          <span v-if="waiting?.followUpAt" class="faint"> check back {{ formatDeadline(waiting.followUpAt) }} </span>
        </span>
      </template>
      <template v-else-if="column === 'age'">
        <span v-if="age" class="faint">{{ age }}</span>
      </template>
      <template v-else-if="column === 'next'">
        <span v-if="nextItem" class="faint">Next: {{ nextItem }}</span>
      </template>
      <template v-else-if="column === 'tags'">
        <span v-if="task.tags?.length" class="task-tags">
          <button
            v-for="tag in task.tags"
            :key="tag"
            type="button"
            class="tag-chip"
            :class="{ active: store.tagFilter.includes(tag) }"
            :title="`Filter by ${tag}`"
            @click="store.toggleTagFilter(tag)"
          >
            {{ tag }}
          </button>
        </span>
      </template>
    </td>
  </tr>
</template>
