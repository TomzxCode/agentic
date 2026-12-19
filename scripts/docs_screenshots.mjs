#!/usr/bin/env node
// Capture the documentation screenshots from the demo instance built by
// scripts/docs_demo.py.
//
//   uv run --no-sync python scripts/docs_demo.py --serve
//   node scripts/docs_screenshots.mjs
//
// The demo server must be running at http://127.0.0.1:8700 (override with
// DEMO_URL). Images are written into docs/assets and docs/assets/views.
// Set SHOT_ROOT to write elsewhere, or ONLY to a comma-separated list of
// image names to capture just those.
//
// Playwright is not a project dependency. The script uses an installed
// `playwright` module, or one found under PLAYWRIGHT_MODULE, the global npm
// root, or the global bun install.

import fs from 'node:fs'
import path from 'node:path'
import { execSync } from 'node:child_process'
import { fileURLToPath, pathToFileURL } from 'node:url'

const { chromium } = await loadPlaywright()

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const BASE = process.env.DEMO_URL || 'http://127.0.0.1:8700'
const ROOT = process.env.SHOT_ROOT || path.join(REPO_ROOT, 'docs', 'assets')
const ONLY = process.env.ONLY || ''

async function loadPlaywright() {
  try {
    return await import('playwright')
  } catch {
    // Not a project dependency; try the known global locations.
  }
  const candidates = []
  if (process.env.PLAYWRIGHT_MODULE) candidates.push(process.env.PLAYWRIGHT_MODULE)
  try {
    candidates.push(path.join(execSync('npm root -g', { encoding: 'utf8' }).trim(), 'playwright', 'index.mjs'))
  } catch {
    // npm is not installed; the bun location may still work.
  }
  candidates.push(path.join(process.env.HOME || '', '.bun/install/global/node_modules/playwright/index.mjs'))
  for (const candidate of candidates) {
    if (!candidate || !fs.existsSync(candidate)) continue
    return await import(pathToFileURL(candidate).href)
  }
  console.error('Playwright not found. Install it (`npm install -g playwright`) or set PLAYWRIGHT_MODULE.')
  process.exit(1)
}

async function mainTaskId() {
  const response = await fetch(`${BASE}/api/tasks`)
  if (!response.ok) throw new Error(`could not read tasks: HTTP ${response.status}`)
  const tasks = await response.json()
  const task = tasks.find((row) => row.title === 'Ship the billing webhook retry queue')
  if (!task) throw new Error('demo task not found; run scripts/docs_demo.py first')
  return task.id
}

const TASK = await mainTaskId()
fs.mkdirSync(path.join(ROOT, 'views'), { recursive: true })

// The docs/views pages: 1600px wide.
const viewJobs = [
  ['decisions', '/decisions', 1600, 1250],
  ['events', '/events', 1600, 1250],
  ['feedback', '/feedback', 1600, 1250],
  ['gantt', '/gantt', 1600, 1250],
  ['graph', '/graph', 1600, 1250],
  ['inbox', '/inbox', 1600, 1250],
  ['items', '/items', 1600, 1250],
  ['metrics', '/metrics', 1600, 1550],
  ['my-pulls', '/my-pulls', 1900, 1250],
  ['on-call', '/on-call', 1600, 1250],
  ['people', '/people', 1600, 1250],
  ['process', '/process', 1600, 1700],
  ['repositories', '/repositories', 1900, 1250],
  ['reviews', '/reviews', 2200, 1250],
  ['schedules', '/schedules', 1600, 1250],
  ['settings', '/settings', 1600, 1250],
  ['stack', '/stack', 1600, 1250],
  ['task', `/task/${TASK}`, 1600, 1450],
  ['tasks', '/', 1600, 1250],
  ['time', '/time', 1600, 1250],
].map(([name, url, width, height]) => ({
  name,
  url,
  width,
  height,
  scale: 1,
  file: path.join(ROOT, 'views', `${name}.png`),
}))

// The top-level docs/assets images: 2x scale.
const assetJobs = [
  ['tasks', '/', 1280, 820],
  ['task', `/task/${TASK}`, 1280, 960],
  ['items', '/items', 1280, 900],
  ['metrics', '/metrics', 1280, 900],
  ['reviews', '/reviews', 2200, 820],
  ['schedules', '/schedules', 1280, 900],
  ['stack', '/stack', 1280, 900],
  ['settings-session-links', '/settings?section=session-links', 1280, 900],
].map(([name, url, width, height]) => ({
  name,
  url,
  width,
  height,
  scale: 2,
  file: path.join(ROOT, `${name}.png`),
}))

const jobs = [...viewJobs, ...assetJobs]
const selected = ONLY ? jobs.filter((job) => ONLY.split(',').includes(job.name)) : jobs

async function shoot(job) {
  const context = await chromium.launchPersistentContext('', {
    viewport: { width: job.width, height: job.height },
    deviceScaleFactor: job.scale,
    colorScheme: 'dark',
    serviceWorkers: 'block',
  })
  const page = context.pages()[0] || (await context.newPage())
  const errors = []
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
  await page.goto(BASE + job.url, { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(3800)
  await page.screenshot({ path: job.file, fullPage: false })
  console.log(path.relative(REPO_ROOT, job.file), errors.length ? `(${errors.length} console errors)` : '')
  await context.close()
}

for (const job of selected) await shoot(job)

if (!ONLY || ONLY.split(',').includes('new-task')) {
  const context = await chromium.launchPersistentContext('', {
    viewport: { width: 1280, height: 1080 },
    deviceScaleFactor: 2,
    colorScheme: 'dark',
    serviceWorkers: 'block',
  })
  const page = context.pages()[0] || (await context.newPage())
  await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(2200)
  await page.getByRole('button', { name: 'New task' }).first().click()
  await page.waitForTimeout(1200)
  const file = path.join(ROOT, 'new-task.png')
  await page.screenshot({ path: file, fullPage: false })
  console.log(path.relative(REPO_ROOT, file))
  await context.close()
}

if (!ONLY || ONLY.split(',').includes('mobile-tasks')) {
  await shoot({
    name: 'mobile-tasks',
    url: '/',
    width: 390,
    height: 844,
    scale: 2,
    file: path.join(ROOT, 'mobile-tasks.png'),
  })
}
