<script setup>
import { computed, ref } from 'vue'
import { store } from '../store'
import SearchSelect from './SearchSelect.vue'

// The task's executor picker: the configured ACP harnesses, shown as the
// executor that will run the task's work.
const props = defineProps({
  modelValue: { type: String, default: '' },
  variant: { type: String, default: 'inline' },
  placeholder: { type: String, default: 'Executor' },
  // Offer an empty value so a project task can go back to inheriting its
  // executor from the project.
  allowEmpty: { type: Boolean, default: false },
  emptyLabel: { type: String, default: 'Inherit from project' }
})
defineEmits(['update:modelValue'])

const select = ref(null)
defineExpose({ activate: () => select.value?.activate?.() })

const options = computed(() => {
  const list = store.harnesses.map((harness) => ({
    value: harness.id,
    label: `${harness.name}${harness.available === false ? ' (unavailable)' : ''}`
  }))
  if (props.allowEmpty) list.unshift({ value: '', label: props.emptyLabel })
  return list
})
</script>

<template>
  <SearchSelect
    ref="select"
    class="executor-select"
    :variant="variant"
    :model-value="props.modelValue"
    :options="options"
    :placeholder="placeholder"
    title="Executor"
    @update:model-value="$emit('update:modelValue', $event)"
  />
</template>
