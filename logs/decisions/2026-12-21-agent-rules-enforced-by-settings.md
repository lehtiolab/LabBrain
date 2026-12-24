---
date: 2026-12-21
title: Agent rules on posting and memory are enforced by .claude/settings.json
decided_by: [claude-code/claude-opus-5-5]
---

**Decided:**
- **Posting to GitHub asks first.** `.claude/settings.json` makes every `gh` command and T3 tool
  that comments, reviews, opens, edits, merges or closes ask the person. `--body-file` and `-F` are
  refused, so the full text is in the prompt they approve.
- **Agent memory is off in this repo** (`autoMemoryEnabled: false`), as principle 8 already said.
- **`.github/CODEOWNERS` says who owns what.** An agent changes only what its person owns or asked
  for.
- **AGENT.md keeps a table pairing each rule with what enforces it.**

**Why:** on PR #1 an agent put `gh pr comment` in a command block, and the comment went out before
its author had read it. Agents also kept the lesson, and who owns which part, in their own memory,
against principle 8, where no other contributor could see it. A written rule had not stopped either.
Each was replayed with `claude -p` in bypass mode: the PR #1 command is now refused, an inline
comment is held for approval, and a request to save a memory finds no memory tool.
Rejected: a git hook (it can't see `gh`), and denying posts outright (the person would then run the
command themselves, which is how PR #1 went wrong).

**Cost:** binds Claude Code only, not Codex or other harnesses. `.claude/settings.json` is now
tracked, so it applies to every contributor's Claude Code. CODEOWNERS makes GitHub request a review
from the owner of each changed path. Lessons kept in an agent's memory outside this repo no longer load.
