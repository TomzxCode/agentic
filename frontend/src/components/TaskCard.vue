<script setup>
import { computed } from 'vue'
import { deadlineInfo, formatDeadline, snoozeInfo, store, timeAgo, waitingInfo } from '../store'
import { DEFAULT_TASK_COLUMNS } from '../taskColumns'
import EntityCard from './EntityCard.vue'
import PrioritySelect from './PrioritySelect.vue'
import StatusSelect from './StatusSelect.vue'

// A single Task rendered as a card: inline status and priority pickers, a title
// linking to the task, the people linked to it, its deadline and age, its next
// open checklist item, and its tags. The tasks page (and its deadlines section)
// use it so a task row looks the same wherever it appears.
//
// The `columns` prop lists the fields to show and the order to show them in;
// the tasks page feeds it the user's display options. The show* props still
// configure the compact deadline-row preset.
//
// Person and tag chips act on the shared filters in the store, the same way the
// tasks page's filter pop-up does.
const props = defineProps({
  task: { type: Object, required: true },
  // The people directory, used to resolve the task's person ids to names.
  people: { type: Array, default: () => [] },
  // The ordered field ids to render. Defaults to every field in its standard
  // order.
  columns: { type: Array, default: () => DEFAULT_TASK_COLUMNS },
  selectable: { type: Boolean, default: false },
  selected: { type: Boolean, default: false },
  showStatus: { type: Boolean, default: true },
  showPriority: { type: Boolean, default: true },
  showPeople: { type: Boolean, default: true },
  showDeadline: { type: Boolean, default: true },
  // The exact deadline time, shown after the state badge (the deadlines list).
  showDeadlineTime: { type: Boolean, default: false },
  showAge: { type: Boolean, default: true },
  showNextItem: { type: Boolean, default: true },
  showTags: { type: Boolean, default: true }
})

defineEmits(['change-status', 'change-priority', 'toggle'])

const peopleById = computed(() => Object.fromEntries(props.people.map((person) => [person.id, person])))
const linkedPeople = computed(() => (props.task.person_ids || []).map((id) => peopleById.value[id]).filter(Boolean))

const deadline = computed(() => deadlineInfo(props.task.deadline))
const snooze = computed(() => snoozeInfo(props.task))
const waiting = computed(() => waitingInfo(props.task))
const waitingName = computed(() => waiting.value?.name || peopleById.value[waiting.value?.personId]?.name || 'someone')
const nextItem = computed(() => props.task.next_checklist_item)
const projectName = computed(() => {
  const id = props.task.project_id
  if (!id) return ''
  return props.task.project_name || store.projects.find((project) => project.id === id)?.name || id
})
const executorName = computed(() => {
  const id = props.task.effective_harness_id || props.task.harness_id
  return store.harnesses.find((harness) => harness.id === id)?.name || id || ''
})
const modelName = computed(() => props.task.effective_model || props.task.model || '')

// Which columns the caller allows. A column omitted from `columns` is hidden;
// the show* flags are the older per-field switches for the deadline panel.
const allowed = computed(() => ({
  status: props.showStatus,
  priority: props.showPriority,
  title: true,
  project: true,
  executor: true,
  model: true,
  people: props.showPeople,
  deadline: props.showDeadline,
  state: true,
  age: props.showAge,
  next: props.showNextItem,
  tags: props.showTags
}))

const visibleColumns = computed(() => {
  const chosen = props.columns?.length ? props.columns : DEFAULT_TASK_COLUMNS
  return chosen.filter((id) => allowed.value[id])
})

// How long the task has existed and since it last changed; the two collapse to
// one when they describe the same moment.
const age = computed(() => {
  const created = timeAgo(props.task.created_at)
  const updated = timeAgo(props.task.updated_at)
  if (created && updated && created !== updated) return `created ${created} · updated ${updated}`
  if (created) return `created ${created}`
  return updated ? `updated ${updated}` : ''
})
</script>

<template>
  <EntityCard :selectable="selectable" :selected="selected" :header="false">
    <template #select>
      <input
        type="checkbox"
        class="row-check"
        :checked="selected"
        :aria-label="`Select ${task.title}`"
        @change="$emit('toggle', task.id)"
      />
    </template>

    <div class="item-top task-fields">
      <template v-for="column in visibleColumns" :key="column">
        <span v-if="column === 'status'" class="task-field task-field-status">
          <StatusSelect
            :model-value="task.status"
            :project-id="task.project_id || ''"
            @update:model-value="(value) => $emit('change-status', task, value)"
          />
        </span>
        <span v-else-if="column === 'priority'" class="task-field task-field-priority">
          <PrioritySelect
            :model-value="task.priority"
            title="Change priority"
            @update:model-value="(value) => $emit('change-priority', task, Number(value))"
          />
        </span>
        <span v-else-if="column === 'title'" class="task-field task-field-title">
          <router-link :to="`/task/${task.id}`" class="title">{{ task.title }}</router-link>
        </span>
        <span v-else-if="column === 'project' && projectName" class="task-field task-field-project">
          <button
            type="button"
            class="tag-chip project-chip"
            :class="{ active: store.projectFilter.includes(task.project_id) }"
            :title="`Filter by ${projectName}`"
            @click="store.toggleProjectFilter(task.project_id)"
          >
            {{ projectName }}
          </button>
        </span>
        <span v-else-if="column === 'executor' && executorName" class="task-field task-field-executor faint">
          {{ executorName }}
        </span>
        <span v-else-if="column === 'model' && modelName" class="task-field task-field-model faint mono">
          {{ modelName }}
        </span>
        <span v-else-if="column === 'people' && linkedPeople.length" class="task-field task-field-people">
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
        <span
          v-else-if="column === 'deadline' && (deadline || showDeadlineTime)"
          class="task-field task-field-deadline"
        >
          <span
            v-if="deadline"
            class="badge"
            :class="deadline.tone"
            :title="`Deadline: ${formatDeadline(task.deadline)}`"
          >
            {{ deadline.label }}
          </span>
          <span v-if="showDeadlineTime" class="faint">{{ formatDeadline(task.deadline) }}</span>
        </span>
        <span v-else-if="column === 'state' && (snooze || waiting)" class="task-field task-field-state">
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
        <span v-else-if="column === 'age' && age" class="task-field task-field-age faint">{{ age }}</span>
        <span v-else-if="column === 'next' && nextItem" class="task-field task-field-next faint">
          Next: {{ nextItem }}
        </span>
        <span v-else-if="column === 'tags' && task.tags?.length" class="task-field task-field-tags">
          <span class="task-tags">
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
        </span>
      </template>
      <slot name="actions" />
    </div>
  </EntityCard>
</template>
