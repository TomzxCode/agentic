<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api'
import { store } from '../store'
import RefreshPolicyField from './RefreshPolicyField.vue'

// The "Issue providers" settings section: API credentials, self-hosted hosts,
// and refresh policies for every provider beyond GitHub. GitHub keeps its own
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
    fields: [
      {
        key: 'gitlab_token',
        label: 'API token',
        secret: true,
        placeholder: 'glpat-...',
        hint: 'Access token for issues and merge requests.'
      },
      {
        key: 'gitlab_hosts',
        label: 'Hosts',
        placeholder: 'gitlab.com',
        hint: 'Comma-separated hostnames, including self-hosted instances.'
      }
    ],
    policyKey: 'gitlab_refresh_policy',
    policyLabel: 'GitLab issues/MRs'
  },
  {
    id: 'gitea',
    name: 'Gitea / Forgejo',
    fields: [
      {
        key: 'gitea_token',
        label: 'API token',
        secret: true,
        placeholder: 'Gitea API token',
        hint: 'Access token for issues and pull requests.'
      },
      {
        key: 'gitea_hosts',
        label: 'Hosts',
        placeholder: 'gitea.com,codeberg.org',
        hint: 'Comma-separated Gitea, Forgejo, and Codeberg hosts.'
      }
    ],
    policyKey: 'gitea_refresh_policy',
    policyLabel: 'Gitea issues/PRs'
  },
  {
    id: 'bitbucket',
    name: 'Bitbucket',
    fields: [
      {
        key: 'bitbucket_username',
        label: 'Username',
        placeholder: 'you@example.com',
        hint: 'Cloud username for an app password; leave blank for access tokens and Data Center PATs.'
      },
      {
        key: 'bitbucket_token',
        label: 'API token',
        secret: true,
        placeholder: 'Access token or app password',
        hint: 'Cloud access token or app password; Data Center personal access token.'
      },
      {
        key: 'bitbucket_hosts',
        label: 'Hosts',
        placeholder: 'bitbucket.org',
        hint: 'bitbucket.org for Cloud; list Data Center hostnames too.'
      }
    ],
    policyKey: 'bitbucket_refresh_policy',
    policyLabel: 'Bitbucket issues/PRs'
  },
  {
    id: 'azure_devops',
    name: 'Azure DevOps',
    fields: [
      {
        key: 'azure_devops_token',
        label: 'Personal access token',
        secret: true,
        placeholder: 'Azure DevOps PAT',
        hint: 'Token with work item read/write and code read/write scopes.'
      },
      {
        key: 'azure_devops_hosts',
        label: 'Hosts',
        placeholder: 'dev.azure.com',
        hint: 'dev.azure.com plus any listed hosts; *.visualstudio.com URLs are also recognized.'
      }
    ],
    policyKey: 'azure_devops_refresh_policy',
    policyLabel: 'Azure DevOps issues/PRs'
  },
  {
    id: 'jira',
    name: 'Jira',
    fields: [
      {
        key: 'jira_email',
        label: 'Email',
        placeholder: 'you@example.com',
        hint: 'Cloud account email for an API token; leave blank for Data Center tokens.'
      },
      {
        key: 'jira_token',
        label: 'API token',
        secret: true,
        placeholder: 'Jira API token',
        hint: 'Cloud API token; Data Center personal access token.'
      },
      {
        key: 'jira_hosts',
        label: 'Hosts',
        placeholder: 'jira.example.com',
        hint: 'Self-hosted Jira hosts; *.atlassian.net Cloud hosts work without listing.'
      }
    ],
    policyKey: 'jira_refresh_policy',
    policyLabel: 'Jira issues'
  },
  {
    id: 'linear',
    name: 'Linear',
    fields: [
      {
        key: 'linear_token',
        label: 'API token',
        secret: true,
        placeholder: 'lin_api_...',
        hint: 'Personal API key for reading issues by URL.'
      }
    ],
    policyKey: 'linear_refresh_policy',
    policyLabel: 'Linear issues'
  }
]

const FIELDS = PROVIDERS.flatMap((provider) => provider.fields)
const form = reactive(Object.fromEntries(FIELDS.map((field) => [field.key, ''])))
const initial = reactive({ ...form })
const saving = ref('')
const saved = ref('')
let savedTimer

const configuredDefaults = computed(() => props.defaults || {})

watch(
  () => props.overrides,
  (overrides) => {
    for (const field of FIELDS) {
      const value = overrides[field.key] ?? ''
      form[field.key] = value
      initial[field.key] = value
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

function placeholderFor(field) {
  const configured = configuredDefaults.value[field.key]
  if (configured) return configured
  return field.placeholder
}
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <h2>Issue providers</h2>
    </div>
    <p class="faint" style="margin-top: 0">
      Credentials, hosts, and refresh policies for GitLab, Gitea/Forgejo, Bitbucket, Azure DevOps, Jira, and Linear.
      GitHub is configured under GitHub. Saved values override the environment; leave a field blank to fall back to it.
    </p>

    <div v-for="provider in PROVIDERS" :key="provider.id" style="margin-top: 20px">
      <h3>{{ provider.name }}</h3>
      <div v-for="field in provider.fields" :key="field.key" class="field">
        <label>
          {{ field.label }}
          <span v-if="saving === field.key" class="faint">saving…</span>
          <span v-else-if="saved === field.key" class="faint">saved</span>
        </label>
        <input
          v-model="form[field.key]"
          class="input"
          :type="field.secret ? 'password' : 'text'"
          autocomplete="off"
          :placeholder="placeholderFor(field)"
          :aria-label="`${provider.name} ${field.label}`"
          @blur="saveField(field.key)"
        />
        <p class="faint" style="margin: 4px 0 0">{{ field.hint }}</p>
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
