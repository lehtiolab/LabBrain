---
date: 2026-12-15
title: check reads frontmatter with PyYAML, to test that it is one YAML mapping
decided_by: [human:patrickCNMartin, claude-code/claude-opus-5-5]
---

**Decided:**
- **`check` parses each frontmatter block with PyYAML,** through a `SafeLoader` subclass that also
  refuses a key given twice, and reports a block that isn't valid YAML or isn't a mapping.
- **PyYAML still never writes frontmatter.** Everything else goes through the hand-written parser.
  AGENT.md and `docs/writing-a-function.md` now say so.
- **The dependency is the change of 67de892 on `feat/yaml-canvas`,** applied unchanged, so the two
  branches merge without a conflict in `pyproject.toml` and the locks.

**Why:** OKF v0.3 makes a bundle conformant when every frontmatter block parses as a YAML mapping
(§11.1), and forbids duplicate keys (§4). The hand-written parser reads only the shapes LabBrain
writes and can't tell a broken header from an odd one. Without a parse, `check` would say "OKF 0.3
conformant" of a header no YAML reader can open.

**Rejected:**
- **A structural check with the hand-written parser:** it catches a list or a line without a
  colon, and misses bad quoting and broken flow mappings.

**Cost:**
- **PyYAML reads YAML 1.1, OKF says 1.2.** Some values differ (`yes`, `no`), but whether a block is
  a mapping almost never does.
- **PyYAML reaches `main` with this branch,** if it merges before PR #3.
- **An unclosed quote no longer stops `check`:** `fm_get` returns the value as written, and `check`
  reports the YAML.
