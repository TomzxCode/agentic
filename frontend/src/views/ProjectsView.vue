<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { store } from '../store'
import EntityCard from '../components/EntityCard.vue'

const router = useRouter()

const draft = reactive({ name: '', description: '' })
const busy = ref(false)

async function load() {
  await store.loadProjects().catch((e) => store.notify(e.message, true))
}

async function create() {
  if (!draft.name.trim() || busy.value) return
  busy.value = true
  try {
    await api.projects.create({ name: draft.name.trim(), description: draft.description })
    draft.name = ''
    draft.description = ''
    await load()
    store.notify('Project added')
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    busy.value = false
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

async function editProject(project) {
  const target = `/projects/${project.id}`
  await router.push(target)
  // A tab left open across a deploy can hold a router from before this route
  // existed; a full navigation loads the current bundle instead of an empty view.
  if (router.currentRoute?.value?.matched?.length === 0) window.location.assign(target)
}

onMounted(async () => {
  await store.loadHarnesses().catch(() => {})
  await store.loadRepositories().catch(() => {})
  await load()
})
</script>

<template>
  <div>
    <div class="row" style="justify-content: space-between; align-items: baseline; margin-bottom: 12px">
      <h1 style="margin: 0">Projects</h1>
      <span class="faint">{{ store.projects.length }} project{{ store.projects.length === 1 ? '' : 's' }}</span>
    </div>

    <div class="row project-create-form">
      <input v-model="draft.name" class="input grow" placeholder="Add a project by name…" @keyup.enter="create" />
      <input
        v-model="draft.description"
        class="input grow"
        placeholder="Description (optional)"
        @keyup.enter="create"
      />
      <button class="btn primary" :disabled="busy || !draft.name.trim()" @click="create">
        <span v-if="busy" class="spinner"></span> Add
      </button>
    </div>

    <div v-if="!store.projects.length" class="empty">No projects yet.</div>

    <EntityCard v-for="project in store.projects" :key="project.id" class="project-card">
      <template #title>
        <span class="title">{{ project.name }}</span>
      </template>
      <template #actions>
        <div class="project-card-actions">
          <div class="project-badges">
            <span v-if="project.harness_id" class="badge">{{ harnessName(project.harness_id) }}</span>
            <span v-if="project.model" class="badge mono">{{ project.model }}</span>
            <span v-if="project.repository_ids?.length" class="badge">
              {{ project.repository_ids.length }} repo{{ project.repository_ids.length === 1 ? '' : 's' }}
            </span>
            <span class="badge">{{ project.task_count || 0 }} task{{ project.task_count === 1 ? '' : 's' }}</span>
          </div>
          <div class="project-buttons">
            <button class="btn sm ghost" @click="openTasks(project)">Tasks</button>
            <button class="btn sm" @click="editProject(project)">Edit</button>
            <button class="btn sm danger" @click="remove(project)">Delete</button>
          </div>
        </div>
      </template>
      <div v-if="project.description" class="faint project-description">{{ project.description }}</div>
      <template #meta>
        <div v-if="project.repository_ids?.length" class="faint mono project-repo-summary">
          {{ project.repository_ids.map(repoName).join(' · ') }}
        </div>
      </template>
    </EntityCard>
  </div>
</template>

<style scoped>
.project-create-form {
  margin-bottom: 16px;
}
.project-card-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}
.project-badges,
.project-buttons {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.project-description,
.project-repo-summary {
  margin-top: 4px;
  overflow-wrap: anywhere;
}
.project-repo-summary {
  white-space: normal;
}

@media (max-width: 760px) {
  .project-create-form {
    flex-direction: column;
    align-items: stretch;
  }
  .project-create-form .btn {
    width: 100%;
  }
  .project-card {
    padding: 12px 14px;
  }
  .project-card :deep(.item-body) {
    display: flex;
    flex-direction: column;
  }
  .project-card :deep(.item-top) {
    display: contents;
  }
  .project-card :deep(.title-group) {
    order: 1;
    flex: 0 0 auto;
    width: 100%;
  }
  .project-card :deep(.title-group .title) {
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .project-description {
    order: 2;
  }
  .project-repo-summary {
    order: 3;
  }
  .project-card-actions {
    order: 4;
    width: 100%;
    margin-top: 10px;
    align-items: flex-start;
    justify-content: flex-start;
  }
  .project-badges {
    width: 100%;
  }
  .project-buttons {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    width: 100%;
    gap: 8px;
  }
  .project-buttons .btn {
    width: 100%;
  }
}
</style>
