<script setup>
import { computed } from 'vue'
import { store } from '../store'
import SearchSelect from './SearchSelect.vue'
import StatusIcon from './StatusIcon.vue'

// The editable status picker: the SearchSelect preset with the task statuses,
// so every place a task's status can be changed in place (task rows, the
// sidebar, the stack table, the gantt, the bulk bar) looks and behaves the same.
const statusOptions = computed(() =>
  store.statuses.map((status) => ({
    value: status.value,
    label: status.label,
    icon: StatusIcon,
    iconProps: { status: status.value, label: status.label }
  }))
)

defineProps({
  modelValue: { type: String, default: 'open' },
  title: { type: String, default: 'Change status' },
  disabled: { type: Boolean, default: false },
  // `icon` for a row's status icon, `field` or `inline` for a labeled picker.
  variant: { type: String, default: 'icon' },
  placeholder: { type: String, default: 'Status' }
})

defineEmits(['update:modelValue'])
</script>

<template>
  <SearchSelect
    class="task-status-select"
    :variant="variant"
    drawer
    :model-value="modelValue"
    :options="statusOptions"
    :sort="false"
    :title="title"
    :placeholder="placeholder"
    :disabled="disabled"
    @update:model-value="$emit('update:modelValue', $event)"
  />
</template>
