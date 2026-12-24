---
name: merge dependabot prs
schedule: 0 9 * * *
enabled: true
model: zai-coding-plan/glm-5.3-flash
agent: build
timezone: America/Toronto
---

Merge all dependabot PRs that are safe to merge.
Limit yourself to this repository.