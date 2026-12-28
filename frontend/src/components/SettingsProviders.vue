<script setup>
import { reactive, ref, watch } from 'vue'
import { api } from '../api'
import { store } from '../store'
import RefreshPolicyField from './RefreshPolicyField.vue'

// The "Issue providers" settings section: API credentials, self-hosted hosts,
// and refresh policies for GitLab, Gitea, and Linear. GitHub keeps its own
// section because its login, cache job, and review scan have their own fields.
const props = defineProps({
  overrides: { type: Object, default: () => ({}) },
  defaults: { type: Object, default: () => ({}) },
  active: { type: Boolean, default: false }
})

const PROVIDERS = [
  {
    id: 'gitlab',
    name: 'GitLab',
    tokenKey: 'gitlab_token',
    tokenPlaceholder: 'glpat-...',
    tokenHint: 'Access token for issues and merge requests.',
    hostsKey: 'gitlab_hosts',
    hostsPlaceholder: 'gitlab.com',
    policyKey: 'gitlab_refresh_policy',
    policyLabel: 'GitLab issues/MRs'
  },
  {
    id: 'gitea',
    name: 'Gitea',
    tokenKey: 'gitea_token',
    tokenPlaceholder: 'Gitea API token',
    tokenHint: 'Access token for issues and pull requests.',
    hostsKey: 'gitea_hosts',
    hostsPlaceholder: 'gitea.com',
    policyKey: 'gitea_refresh_policy',
    policyLabel: 'Gitea issues/PRs'
  },
  {
    id: 'linear',
    name: 'Linear',
    tokenKey: 'linear_token',
    tokenPlaceholder: 'lin_api_...',
    tokenHint: 'Personal API key for reading issues by URL.',
    hostsKey: null,
    policyKey: 'linear_refresh_policy',
    policyLabel: 'Linear issues'
  }
]

const form = reactive({
  gitlab_token: '',
  gitlab_hosts: '',
  gitea_token: '',
  gitea_hosts: '',
  linear_token: ''
})
const initial = reactive({ ...form })
const saving = ref('')
const saved = ref('')
let savedTimer

watch(
  () => props.overrides,
  (overrides) => {
    for (const key of Object.keys(form)) {
      const value = overrides[key] ?? ''
      form[key] = value
      initial[key] = value
    }
  },
  { immediate: true }
)

function changed(key) {
  return String(form[key] ?? '') !== String(initial[key] ?? '')
}

async function saveField(key) {
  if (!changed(key)) return
  saving.value = key
  try {
    const value = String(form[key] ?? '').trim()
    await api.settings.update({ [key]: value })
    form[key] = value
    initial[key] = value
    saved.value = key
    clearTimeout(savedTimer)
    savedTimer = setTimeout(() => (saved.value = ''), 1500)
    await store.loadSettings().catch(() => {})
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    saving.value = ''
  }
}
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>Issue providers</h2>
    </div>
    <p class="faint" style="margin-top: 0">
      Credentials, hosts, and refresh policies for GitLab, Gitea, and Linear. GitHub is configured under GitHub. Saved
      values override the environment; leave a field blank to fall back to it. List self-hosted hosts with
      comma-separated hostnames.
    </p>

    <div v-for="provider in PROVIDERS" :key="provider.id" style="margin-top: 20px">
      <h3>{{ provider.name }}</h3>
      <div class="field">
        <label>
          API token
          <span v-if="saving === provider.tokenKey" class="faint">saving…</span>
          <span v-else-if="saved === provider.tokenKey" class="faint">saved</span>
        </label>
        <input
          v-model="form[provider.tokenKey]"
          class="input"
          type="password"
          autocomplete="off"
          :placeholder="provider.tokenPlaceholder"
          :aria-label="`${provider.name} API token`"
          @blur="saveField(provider.tokenKey)"
        />
        <p class="faint" style="margin: 4px 0 0">{{ provider.tokenHint }}</p>
      </div>
      <div v-if="provider.hostsKey" class="field">
        <label>
          Hosts
          <span v-if="saving === provider.hostsKey" class="faint">saving…</span>
          <span v-else-if="saved === provider.hostsKey" class="faint">saved</span>
        </label>
        <input
          v-model="form[provider.hostsKey]"
          class="input"
          :placeholder="defaults[provider.hostsKey] || provider.hostsPlaceholder"
          :aria-label="`${provider.name} hosts`"
          @blur="saveField(provider.hostsKey)"
        />
        <p class="faint" style="margin: 4px 0 0">Comma-separated hostnames, including any self-hosted instances.</p>
      </div>

      <RefreshPolicyField
        :policy-key="provider.policyKey"
        :label="provider.policyLabel"
        :source="provider.id"
        :overrides="overrides"
        :defaults="defaults"
        :active="props.active"
      />
    </div>
  </section>
</template>
