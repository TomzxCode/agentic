<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { renderMarkdown } from '../markdown'
import {
  commitUrl,
  queueRowFor,
  QUEUE_STEPS,
  READINESS_LIGHTS,
  READINESS_TITLES,
  riskTone,
  runningStep,
  shortCommit,
  stripReportMarker,
  SURFACE_STEPS,
  surfaceSteps,
  taskPullRequests,
  verdictLabel,
  verdictTone
} from '../reviews'
import { store, timeAgo, formatDateTime } from '../store'
import { parseIssueUrl } from '../repositories/parse'
import AgentPanel from './AgentPanel.vue'
import FeedbackCard from './FeedbackCard.vue'
import FindingsSelector from './FindingsSelector.vue'
import GithubItemPanel from './GithubItemPanel.vue'
import PullApproveModal from './PullApproveModal.vue'
import TaskGithubLinks from './TaskGithubLinks.vue'

// The task's pull-request mode: for each PR the task is linked to (or a single
// PR given by `url`), the same detail panel the issue mode shows for an issue
// (state, author, labels, description, read from GitHub) with the review queue's
// row for that PR below it (readiness, reviewed commit, per-step verdicts) read
// from the user-global store the review skills write to. A PR the store has no
// reports for still shows its detail and link, with a note instead of steps. The
// agent panel below them works the pull requests through an agent. `task` is
// optional: a standalone PR view has no task, and offers to create one so the
// agent can run.

const props = defineProps({
  task: { type: Object, default: null },
  harnesses: { type: Array, default: () => [] },
  // A single pull request URL to render on its own, without a task association.
  url: { type: String, default: '' },
  // The pull request selected in the linked-items list, named by its key. Empty
  // falls back to the first linked pull request.
  selected: { type: String, default: '' }
})
const emit = defineEmits(['changed'])
const route = useRoute()
const router = useRouter()

const resolvedTask = ref(props.task)
watch(
  () => props.task,
  (value) => {
    resolvedTask.value = value
  }
)

// Even without a linked task, the agent panel can offer its prompt buttons and
// build context from the pull request's coordinates, creating a task on the
// first run.
const agentTask = computed(() => {
  if (resolvedTask.value) return resolvedTask.value
  const tracked = (store.items || []).find((item) => item.url === props.url)
  const parsed = parseIssueUrl(props.url)
  let item = tracked
  if (!item) {
    item = { source: parsed?.provider || 'github', kind: 'pull_request', url: props.url, title: '', metadata_json: {} }
  }
  const meta = { ...(item.metadata_json || {}) }
  if (parsed && !meta.owner) {
    meta.owner = parsed.owner
    meta.repo = parsed.repo
    meta.number = /^\d+$/.test(parsed.number) ? Number(parsed.number) : parsed.number
    meta.kind = parsed.kind === 'pr' ? 'pull_request' : 'issue'
  }
  item = { ...item, metadata_json: meta }
  return { id: '', title: '', associations: [{ item }] }
})

// A standalone view may open a pull request that is already linked to a task:
// adopt that task so the agent panel and task-scoped review rows work. The full
// task detail (with its associations) is fetched so the agent's prompt buttons
// and context resolve, the way they do in the task view.
async function resolveLinkedTask() {
  if (resolvedTask.value || !props.url) return
  const tracked = (store.items || []).find((item) => item.url === props.url)
  const taskId = tracked?.task_ids?.[0]
  if (!taskId) return
  try {
    resolvedTask.value = await api.tasks.get(taskId)
  } catch {
    resolvedTask.value = (store.tasks || []).find((item) => item.id === taskId) || null
  }
}
watch(
  () => [props.url, store.items, store.tasks],
  () => {
    resolveLinkedTask()
  },
  { immediate: true, deep: true }
)

async function adoptTask(task) {
  if (!task?.id) return
  try {
    resolvedTask.value = await api.tasks.get(task.id)
  } catch {
    resolvedTask.value = task
  }
}

// The pull requests to render: the task's linked PRs, or the single PR named by
// `url` when this panel is used as a standalone view.
const linked = computed(() => {
  if (props.url) {
    const parsed = parseIssueUrl(props.url)
    if (!parsed || parsed.kind !== 'pr') return []
    const tracked = (store.items || []).find((item) => item.url === props.url)
    return [
      {
        key: `${parsed.owner}/${parsed.repo}/${parsed.number}`,
        owner: parsed.owner,
        repo: parsed.repo,
        number: /^\d+$/.test(parsed.number) ? Number(parsed.number) : parsed.number,
        url: props.url,
        item: tracked || null,
        item_id: tracked?.id
      }
    ]
  }
  return props.task ? taskPullRequests(props.task) : []
})

// The task's GitHub links, read in one request so the list can show each pull
// request's status, reviewers, checks, open comments, conflicts, and merge
// readiness without a request per item.
const summaries = ref({ issues: [], pulls: [] })

async function loadLinks() {
  if (!resolvedTask.value?.id || props.url) {
    summaries.value = { issues: [], pulls: [] }
    return
  }
  try {
    summaries.value = await api.github.taskLinks(resolvedTask.value.id)
  } catch {
    // The list still renders from the stored links below; a failed read must
    // not hide the pull requests the task links.
    summaries.value = { issues: [], pulls: [] }
  }
}

// A signature of the linked PRs, so the panel refetches when the links change.
const signature = computed(() => linked.value.map((pr) => `${pr.owner}/${pr.repo}#${pr.number}`).join('|'))

const queue = ref({ prs: [] })
const loading = ref(true)
const error = ref(false)

// Each linked PR paired with its review-queue row (null when the store has no
// reports for it) and its current GitHub state from the links read. The
// template renders this rather than looking the row up again per field.
const items = computed(() =>
  linked.value.map((pr) => {
    // The list's selection key is the URL-shaped "owner/repo/number", shared
    // with the issue list; the panes keep their own "#number" key.
    const key = `${pr.owner}/${pr.repo}/${pr.number}`
    const summary = (summaries.value.pulls || []).find(
      (entry) =>
        Number(entry.number) === Number(pr.number) &&
        String(entry.repository || '').toLowerCase() === `${pr.owner}/${pr.repo}`.toLowerCase()
    )
    return {
      ...(summary || {}),
      key,
      owner: pr.owner,
      repo: pr.repo,
      number: pr.number,
      repository: summary?.repository || `${pr.owner}/${pr.repo}`,
      title: summary?.title || pr.item?.title || '',
      url: pr.url,
      item: pr.item,
      pr,
      row: queueRowFor(queue.value.prs, pr)
    }
  })
)

// The pull request the panel renders. A task that links one pull request shows
// it straight away; one that links several shows only the list until the user
// picks a row (or the URL names one), so opening the mode does not silently
// land on the first pull request.
const selectedKey = computed(() => {
  if (props.selected && items.value.some((entry) => entry.key === props.selected)) return props.selected
  return items.value.length === 1 ? items.value[0].key : ''
})

const current = computed(() => items.value.find((entry) => entry.key === selectedKey.value) || null)

// Return to the list from an open pull request, keeping the mode in the URL.
function clearSelection() {
  const query = { ...route.query }
  delete query.item
  router.push({ query })
}

// The aliases the template uses for the selected item's pull request and review
// row, so the panel's fields read the same as they did when every linked PR had
// its own iteration.
const pr = computed(() => current.value?.pr || null)
const row = computed(() => current.value?.row || null)

// The analyzed reviewer comments the store holds for each pull request, keyed by
// the PR's coordinates: the same cards the PR feedback page shows, scoped to
// this pull request.
const feedback = ref({})

function feedbackFor(pr) {
  return feedback.value[prKey(pr)] || { items: [], loading: false, error: false }
}

function setFeedback(pr, entry) {
  feedback.value = { ...feedback.value, [prKey(pr)]: entry }
}

// Read each linked PR's analyzed comments. Each PR is read on its own (the store
// endpoint takes a repository and number), so a task with several links shows
// only what it needs and only this PR's GitHub state is looked up.
async function loadFeedback(refresh = false) {
  await Promise.all(
    items.value.map(async ({ pr }) => {
      setFeedback(pr, { ...feedbackFor(pr), loading: true, error: false })
      try {
        const payload = await api.feedback.list({ refresh, repo: `${pr.owner}/${pr.repo}`, pr: String(pr.number) })
        setFeedback(pr, { items: payload.items || [], loading: false, error: false })
      } catch (e) {
        setFeedback(pr, { items: [], loading: false, error: true })
        store.notify(e.message, true)
      }
    })
  )
}

// A card saves its own decision; replace the row so its pill and the tab count
// follow the change.
function onFeedbackChanged(pr, saved) {
  const entry = feedbackFor(pr)
  setFeedback(pr, {
    ...entry,
    items: entry.items.map((item) => (item.feedback_id === saved.feedback_id ? saved : item))
  })
}

// Which pane each PR panel shows: "description", "review" (the step row and the
// findings selector), "reports" (the reports the steps wrote, one tab per step),
// or "feedback" (the analyzed reviewer comments for this pull request). A task
// may link several pull requests, so the choice is kept per PR, keyed by the
// pull request itself rather than its queue row: the feedback pane exists even
// when the store has no review reports for it.
const activeTabs = ref({})

function prKey(pr) {
  return `${pr.owner}/${pr.repo}#${pr.number}`
}

// The write actions on a pull request: approve it on GitHub, or leave a
// top-level comment. A task may link several pull requests, so each action
// addresses the one whose panel it belongs to.
const approvingKey = ref('')
// The pull requests approved in this session. GitHub's review decision stays
// what GitHub reports, so this session's mark rides beside it.
const approvedKeys = ref(new Set())
const approveTarget = ref(null)
const commenting = ref(false)
const commentTarget = ref(null)
const commentBody = ref('')

// The pull request's GitHub state, from the review row when it has one and the
// stored item otherwise. The queue treats a state it could not read as open.
function prState(pr, row) {
  const meta = pr.item?.metadata_json || {}
  return String(row?.state || meta.state || '').toUpperCase()
}

function prDraft(pr, row) {
  if (row) return Boolean(row.draft)
  return Boolean(pr.item?.metadata_json?.is_draft)
}

function prApproved(pr, row) {
  const meta = pr.item?.metadata_json || {}
  return String(row?.review_decision || meta.review_decision || '').toUpperCase() === 'APPROVED'
}

// Approving is offered on an open, non-draft pull request GitHub has not
// already approved, and not one approved earlier in this session.
function canApprove(pr, row) {
  const state = prState(pr, row)
  return (
    (state === 'OPEN' || state === '') &&
    !prDraft(pr, row) &&
    !prApproved(pr, row) &&
    !approvedKeys.value.has(prKey(pr))
  )
}

function startApprove(pr) {
  if (approvingKey.value) return
  approveTarget.value = { repository: `${pr.owner}/${pr.repo}`, number: pr.number, title: pr.title }
}

function cancelApprove() {
  if (!approvingKey.value) approveTarget.value = null
}

async function confirmApprove(body = '') {
  const target = approveTarget.value
  if (!target || approvingKey.value) return
  approvingKey.value = `${target.repository}#${target.number}`
  try {
    await api.reviews.approve(target.repository, target.number, body)
    approvedKeys.value.add(`${target.repository}#${target.number}`)
    store.notify(`Approved ${target.repository}#${target.number}`)
    approveTarget.value = null
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    approvingKey.value = ''
  }
}

function startComment(pr) {
  if (commenting.value) return
  commentTarget.value = pr
  commentBody.value = ''
}

function cancelComment() {
  if (commenting.value) return
  commentTarget.value = null
  commentBody.value = ''
}

// Post the comment through ghx, which keeps it in its own cache too.
async function confirmComment() {
  const pr = commentTarget.value
  const body = commentBody.value.trim()
  if (!pr || !body || commenting.value) return
  commenting.value = true
  try {
    await api.github.commentPull({ url: pr.url, body })
    store.notify('Comment posted')
    commentTarget.value = null
    commentBody.value = ''
  } catch (e) {
    store.notify(e.message, true)
  } finally {
    commenting.value = false
  }
}

// A panel with neither review reports nor feedback has no panes at all and
// shows the description, as it did before the tabs existed.
function hasTabs(pr, row) {
  return Boolean(row || feedbackFor(pr).items.length)
}

function tabFor(pr, row) {
  if (!hasTabs(pr, row)) return 'description'
  return activeTabs.value[prKey(pr)] || 'review'
}

// The reports a row's steps wrote, in the queue's step order, with the
// conditional surface reviews after the chain. One tab per step that has a
// report, carrying its verdict and the commit it covers.
function stepReports(row) {
  const reports = []
  for (const column of [...QUEUE_STEPS, ...SURFACE_STEPS]) {
    const step = row.steps?.[column.key]
    if (step?.report) reports.push({ ...step, key: column.key, label: column.label })
  }
  return reports
}

// The report open in the viewer: the PR it belongs to, its name, and content.
const openKey = ref('')
const openName = ref('')
const reportContent = ref(null)
const reportLoading = ref(false)
const reportTruncated = ref(false)

const reportHtml = computed(() => renderMarkdown(stripReportMarker(reportContent.value)))

// Switch panes, opening the newest report so the reports pane is never blank
// when it has something to show.
function showTab(pr, row, tab) {
  activeTabs.value = { ...activeTabs.value, [prKey(pr)]: tab }
  if (tab !== 'reports' || !row) return
  const first = stepReports(row)[0]
  if (first && (openKey.value !== prKey(pr) || !openName.value)) openReport(pr, row, first)
}

// A report tab's tooltip: its step, its verdict, and the commit it covers.
function reportTabTitle(entry) {
  const parts = [entry.label]
  if (entry.verdict) parts.push(entry.verdict)
  if (entry.commit) parts.push(entry.stale ? `${shortCommit(entry.commit)} (stale)` : shortCommit(entry.commit))
  return parts.join(' · ')
}

// The agent panel at the bottom of this view, so a run started by the findings
// selector below a PR shows up there right away.
const agentPanel = ref(null)

// FindingsSelector creates its own run; hand it to the agent panel so its
// transcript opens and the run joins the history.
function onFindingsShared({ run }) {
  agentPanel.value?.adopt(run)
}

// After a findings import creates a task, adopt it so the agent panel appears.
function onImported(task) {
  if (task) {
    store.loadTasks().catch(() => {})
    adoptTask(task)
  }
}

async function load(refresh = false) {
  loading.value = true
  error.value = false
  // Nothing to read when the task links no pull request.
  if (!linked.value.length) {
    queue.value = { prs: [] }
    loading.value = false
    return
  }
  try {
    // The people directory resolves a GitHub login to a person page.
    await store.loadPeople().catch(() => {})
    if (resolvedTask.value?.id) {
      queue.value = await api.reviews.task(resolvedTask.value.id, { refresh })
    } else {
      queue.value = await api.reviews.queue({ refresh })
    }
  } catch (e) {
    error.value = true
    store.notify(e.message, true)
  } finally {
    loading.value = false
  }
}

function readinessTitle(row) {
  return READINESS_TITLES[row?.readiness] || ''
}

// A step's column label, for a tooltip. The surface reviews live in their own
// list because the review pane folds them into one row.
function stepLabel(key) {
  const step = QUEUE_STEPS.find((entry) => entry.key === key) || SURFACE_STEPS.find((entry) => entry.key === key)
  return step?.label || key
}

// A step cell's tooltip: its verdict, its reviewed commit, and whether it is
// stale (does not cover the newest reviewed commit). The adversarial review
// also names what it reproduced.
function stepTitle(key, step) {
  const parts = [stepLabel(key)]
  if (step.verdict) parts.push(step.verdict)
  if (key === 'adversarial-pr-review' && step.reproduced_count) parts.push(`${step.reproduced_count} reproduced`)
  if (step.commit) parts.push(step.stale ? `${shortCommit(step.commit)} (stale)` : shortCommit(step.commit))
  return parts.join(' · ')
}

// A running step's tooltip: when its marker was written.
function runningTitle(row, key) {
  const marker = runningStep(row, key)
  const label = stepLabel(key)
  if (!marker) return label
  return marker.started_at ? `${label}: running since ${formatDateTime(marker.started_at)}` : `${label}: running`
}

// Read a report and show it in the PR's reports pane. A step cell in the review
// pane calls this too, so clicking a verdict reads its report in place.
async function openReport(pr, row, step) {
  if (!step?.report || !row) return
  activeTabs.value = { ...activeTabs.value, [prKey(pr)]: 'reports' }
  openKey.value = prKey(pr)
  openName.value = step.report
  reportContent.value = null
  reportTruncated.value = false
  reportLoading.value = true
  try {
    const data = await api.reviews.report(row.repository, row.number, step.report)
    reportContent.value = data.content
    reportTruncated.value = !!data.truncated
  } catch (e) {
    store.notify(e.message, true)
    openKey.value = ''
  } finally {
    reportLoading.value = false
  }
}

// Re-read both panes' sources: the review queue and the PR feedback store.
async function refresh() {
  await load(true)
  await loadFeedback(true)
}

onMounted(async () => {
  await Promise.all([load(), loadLinks()])
  await loadFeedback()
})
watch(signature, async () => {
  await Promise.all([load(), loadLinks()])
  await loadFeedback()
})
</script>

<template>
  <div class="task-review">
    <TaskGithubLinks
      v-if="!props.url && items.length > 1 && !current"
      kind="pr"
      :items="items"
      :selected="selectedKey"
    />

    <div v-if="!props.url && items.length > 1 && current" class="task-link-back">
      <button class="btn sm ghost" @click="clearSelection">← All pull requests</button>
    </div>

    <GithubItemPanel
      v-if="current"
      :key="current.key"
      :url="pr.url"
      :item="pr.item"
      :show-body="tabFor(pr, row) === 'description'"
      :show-reviewers="tabFor(pr, row) === 'description' && (!loading || Boolean(row))"
    >
      <template #head>
        <span v-if="row && READINESS_LIGHTS[row.readiness]" class="task-pr-readiness" :title="readinessTitle(row)">{{
          READINESS_LIGHTS[row.readiness]
        }}</span>
        <button
          class="btn sm ghost"
          :disabled="commenting"
          title="Leave a comment on this pull request"
          @click="startComment(pr)"
        >
          Comment
        </button>
        <button
          v-if="canApprove(pr, row)"
          class="btn sm ghost"
          :disabled="approvingKey === prKey(pr)"
          title="Approve this pull request on GitHub"
          @click="startApprove(pr)"
        >
          <span v-if="approvingKey === prKey(pr)" class="spinner" aria-hidden="true"></span>
          <template v-else>✓ Approve</template>
        </button>
        <span
          v-else-if="approvedKeys.has(prKey(pr))"
          class="badge st-open task-pr-approved"
          title="You approved this pull request"
          >Approved</span
        >
        <button class="btn sm ghost" :disabled="loading" title="Re-read the store and GitHub" @click="refresh()">
          Refresh
        </button>
      </template>

      <!-- The panes sit at the top of the pull request, right under its title,
           so the description, the step verdicts, the reports, and the reviewer
           feedback are one click apart instead of stacked. -->
      <template #tabs>
        <div
          v-if="hasTabs(pr, row)"
          class="row review-tabs pr-panel-tabs"
          role="tablist"
          aria-label="Pull request view"
        >
          <button
            class="btn sm"
            role="tab"
            :class="{ ghost: tabFor(pr, row) !== 'description' }"
            :aria-selected="tabFor(pr, row) === 'description'"
            @click="showTab(pr, row, 'description')"
          >
            Description
          </button>
          <button
            class="btn sm"
            role="tab"
            :class="{ ghost: tabFor(pr, row) !== 'review' }"
            :aria-selected="tabFor(pr, row) === 'review'"
            @click="showTab(pr, row, 'review')"
          >
            Review
          </button>
          <button
            v-if="row && stepReports(row).length"
            class="btn sm"
            role="tab"
            :class="{ ghost: tabFor(pr, row) !== 'reports' }"
            :aria-selected="tabFor(pr, row) === 'reports'"
            @click="showTab(pr, row, 'reports')"
          >
            Reports <span class="faint">{{ stepReports(row).length }}</span>
          </button>
          <button
            v-if="feedbackFor(pr).items.length"
            class="btn sm"
            role="tab"
            :class="{ ghost: tabFor(pr, row) !== 'feedback' }"
            :aria-selected="tabFor(pr, row) === 'feedback'"
            @click="showTab(pr, row, 'feedback')"
          >
            Feedback <span class="faint">{{ feedbackFor(pr).items.length }}</span>
          </button>
        </div>
      </template>

      <div v-if="loading && !queue.prs.length" class="empty"><span class="spinner" aria-hidden="true"></span></div>

      <div v-else-if="error">
        <p style="margin: 8px 0 0; color: var(--danger)">Could not load the review queue for this task.</p>
        <button class="btn" @click="load()">Retry</button>
      </div>

      <template v-else>
        <!-- The review pane: when the pull request was last discussed and
             reviewed, its verdict per step, and the findings selector. A pull
             request the store has no reports for says so here. -->
        <template v-if="tabFor(pr, row) === 'review'">
          <template v-if="row">
            <div class="task-item-meta">
              <span v-if="row.last_comment_at">
                last comment <span class="mono">{{ timeAgo(row.last_comment_at) }}</span>
              </span>
              <span v-if="row.head_commit" class="task-pr-reviewed">
                reviewed
                <a
                  v-if="commitUrl(row)"
                  class="mono"
                  :href="commitUrl(row)"
                  target="_blank"
                  rel="noopener"
                  :title="`Reviewed commit ${row.head_commit}`"
                  >{{ shortCommit(row.head_commit) }}</a
                >
                <code v-else>{{ shortCommit(row.head_commit) }}</code>
              </span>
            </div>

            <div class="task-pr-steps">
              <div v-for="column in QUEUE_STEPS" :key="column.key" class="task-pr-step">
                <span class="task-pr-step-label">{{ column.label }}</span>
                <span
                  v-if="runningStep(row, column.key)"
                  class="review-step-running"
                  role="status"
                  :title="runningTitle(row, column.key)"
                  :aria-label="runningTitle(row, column.key)"
                  ><span class="spinner" aria-hidden="true"></span
                ></span>
                <template v-else-if="row.steps?.[column.key]">
                  <button
                    class="review-step"
                    :title="stepTitle(column.key, row.steps[column.key])"
                    @click="openReport(pr, row, row.steps[column.key])"
                  >
                    <template v-if="column.key === 'assess-pr-risk'">
                      <span
                        v-if="row.steps[column.key].risk"
                        class="review-risk"
                        :class="`tone-${riskTone(row.steps[column.key].risk)}`"
                        >{{ row.steps[column.key].risk[0].toUpperCase() }}</span><span class="faint"
                        >/{{
                          row.steps[column.key].confidence ? row.steps[column.key].confidence[0].toUpperCase() : '—'
                        }}</span
                      >
                    </template>
                    <span
                      v-if="row.steps[column.key].verdict"
                      :class="
                        column.key === 'assess-pr-risk'
                          ? `tone-${verdictTone(row.steps[column.key].verdict)}`
                          : 'review-verdict'
                      "
                      >{{
                        column.key === 'assess-pr-risk'
                          ? row.steps[column.key].verdict
                          : verdictLabel(row.steps[column.key].verdict)
                      }}</span
                    >
                    <span v-else-if="column.key !== 'assess-pr-risk'" class="faint">local</span>
                    <span v-if="row.steps[column.key].stale && row.steps[column.key].commit" class="review-stale">{{
                      shortCommit(row.steps[column.key].commit)
                    }}</span>
                  </button>
                </template>
                <span v-else class="faint task-pr-step-empty">—</span>
              </div>
              <div class="task-pr-step">
                <span class="task-pr-step-label">Surfaces</span>
                <span v-if="surfaceSteps(row).length" class="review-surface-badges">
                  <template v-for="entry in surfaceSteps(row)" :key="entry.key">
                    <span
                      v-if="runningStep(row, entry.key)"
                      class="review-step-running"
                      role="status"
                      :title="runningTitle(row, entry.key)"
                      :aria-label="runningTitle(row, entry.key)"
                      ><span class="spinner" aria-hidden="true"></span
                    ></span>
                    <button
                      v-else
                      class="review-step"
                      :title="stepTitle(entry.key, entry.step)"
                      @click="openReport(pr, row, entry.step)"
                    >
                      <span class="review-surface-label">{{ entry.label }}</span>
                      <span
                        v-if="entry.step.verdict"
                        class="review-verdict"
                        :class="`tone-${verdictTone(entry.step.verdict)}`"
                        >{{ verdictLabel(entry.step.verdict) }}</span
                      >
                      <span v-else class="faint">·</span>
                      <span v-if="entry.step.stale && entry.step.commit" class="review-stale">{{
                        shortCommit(entry.step.commit)
                      }}</span>
                    </button>
                  </template>
                </span>
                <span v-else class="faint task-pr-step-empty">—</span>
              </div>
            </div>

            <FindingsSelector
              :repository="row.repository"
              :number="row.number"
              :url="pr.url"
              :task-id="resolvedTask?.id || null"
              :task-label="resolvedTask?.title || ''"
              @shared="onFindingsShared"
              @imported="onImported"
            />
          </template>
          <p v-else class="faint" style="margin: 8px 0 0">
            No review reports for this pull request yet. Run <code>/review-pr-full</code> on it to fill the queue.
          </p>
        </template>

        <!-- The reports pane: one tab per step that wrote a report, read in
             place instead of a modal. -->
        <template v-else-if="row && tabFor(pr, row) === 'reports'">
          <div class="row review-tabs pr-report-tabs">
            <button
              v-for="entry in stepReports(row)"
              :key="entry.report"
              class="btn sm"
              :class="{ ghost: !(openKey === prKey(pr) && openName === entry.report) }"
              :title="reportTabTitle(entry)"
              @click="openReport(pr, row, entry)"
            >
              {{ entry.label }}
            </button>
          </div>
          <p v-if="openKey === prKey(pr) && openName" class="faint review-path">{{ openName }}</p>
          <div v-if="openKey === prKey(pr) && reportLoading" class="empty">
            <span class="spinner" aria-hidden="true"></span>
          </div>
          <!-- The report's marker comment is stripped and its HTML sanitized by
               the renderer before it reaches v-html. -->
          <!-- eslint-disable vue/no-v-html -->
          <div
            v-else-if="openKey === prKey(pr) && reportContent !== null"
            class="review-content md"
            v-html="reportHtml"
          ></div>
          <!-- eslint-enable vue/no-v-html -->
          <p v-if="openKey === prKey(pr) && reportTruncated" class="faint">Showing the first part of a large report.</p>
        </template>

        <!-- The feedback pane: the analyzed reviewer comments this PR has, the
             same cards the PR feedback page shows, with the decision buttons. -->
        <template v-else-if="tabFor(pr, row) === 'feedback'">
          <div v-if="feedbackFor(pr).loading" class="empty"><span class="spinner" aria-hidden="true"></span></div>
          <p v-else-if="feedbackFor(pr).error" style="margin: 8px 0 0; color: var(--danger)">
            Could not load the PR feedback for this pull request.
            <button class="btn sm ghost" @click="loadFeedback()">Retry</button>
          </p>
          <p v-else-if="!feedbackFor(pr).items.length" class="faint" style="margin: 8px 0 0">
            No analyzed reviewer feedback for this pull request yet. Run
            <code>/handle-pr-reviewer-feedback</code> on it to fill the queue.
          </p>
          <div v-else class="pr-feedback-cards">
            <FeedbackCard
              v-for="entry in feedbackFor(pr).items"
              :key="entry.feedback_id"
              :item="entry"
              @changed="onFeedbackChanged(pr, $event)"
            />
          </div>
        </template>
      </template>

      <!-- A pull request with neither reports nor feedback has no panes: the
           description is the whole panel, and the row still says the store has
           nothing on it. -->
      <p v-if="!hasTabs(pr, row) && !loading" class="faint" style="margin: 8px 0 0">
        No review reports for this pull request yet. Run <code>/review-pr-full</code> on it to fill the queue.
      </p>
    </GithubItemPanel>

    <div v-if="!items.length" class="empty">This task is not linked to a pull request.</div>

    <PullApproveModal
      :target="approveTarget"
      :approving="!!approvingKey"
      @confirm="confirmApprove"
      @cancel="cancelApprove"
    />

    <div v-if="commentTarget" class="modal-backdrop" @click.self="cancelComment">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="pull-comment-title">
        <h2 id="pull-comment-title" style="margin-top: 0">Comment on pull request</h2>
        <p class="faint">
          {{ commentTarget.owner }}/{{ commentTarget.repo }}#{{ commentTarget.number }}
          <span v-if="commentTarget.title">{{ commentTarget.title }}</span>
        </p>
        <label class="pr-action-form">
          <span class="faint">Comment</span>
          <textarea v-model="commentBody" class="textarea" rows="5" placeholder="Write a comment on the pull request" />
        </label>
        <div class="row" style="justify-content: flex-end; gap: 8px">
          <button class="btn sm ghost" :disabled="commenting" @click="cancelComment">Cancel</button>
          <button class="btn sm" :disabled="commenting || !commentBody.trim()" @click="confirmComment">
            <span v-if="commenting" class="spinner" aria-hidden="true"></span>
            Comment
          </button>
        </div>
      </div>
    </div>

    <AgentPanel
      ref="agentPanel"
      :task="agentTask"
      :github-url="props.url"
      :harnesses="harnesses"
      context-kind="pull_request"
      @changed="emit('changed')"
      @task-created="adoptTask"
    />
  </div>
</template>
