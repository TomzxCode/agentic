<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import SearchSelect from './SearchSelect.vue'

// The task's model picker: the models the selected executor offers, read from
// its ACP session. The current value stays listed even when the executor no
// longer names it, so an existing task always shows what it runs with.
const props = defineProps({
  harnessId: { type: String, default: '' },
  modelValue: { type: String, default: '' },
  variant: { type: String, default: 'inline' },
  placeholder: { type: String, default: 'Model' },
  // Offer an empty value so a project task can go back to inheriting its model.
  allowEmpty: { type: Boolean, default: false },
  emptyLabel: { type: String, default: 'Inherit from project' }
})
defineEmits(['update:modelValue'])

const select = ref(null)
defineExpose({ activate: () => select.value?.activate?.() })

const choices = ref([])
const loading = ref(false)
let requestId = 0

async function load(harnessId) {
  const current = ++requestId
  choices.value = []
  if (!harnessId || !api.harnesses?.models) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const result = await api.harnesses.models(harnessId)
    if (current === requestId) choices.value = result.models || []
  } catch {
    if (current === requestId) choices.value = []
  } finally {
    if (current === requestId) loading.value = false
  }
}

watch(() => props.harnessId, load, { immediate: true })

const options = computed(() => {
  const list = choices.value.map((choice) => ({ value: choice.value, label: choice.name }))
  const value = String(props.modelValue || '')
  if (value && !list.some((option) => option.value === value)) list.unshift({ value, label: value })
  if (props.allowEmpty) list.unshift({ value: '', label: props.emptyLabel })
  return list
})
</script>

<template>
  <SearchSelect
    ref="select"
    class="model-select"
    :variant="variant"
    :model-value="props.modelValue"
    :options="options"
    :sort="false"
    :disabled="loading"
    :placeholder="placeholder"
    title="Model"
    @update:model-value="$emit('update:modelValue', $event)"
  />
</template>
