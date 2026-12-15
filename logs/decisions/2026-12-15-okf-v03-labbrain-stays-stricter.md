---
date: 2026-12-15
title: "OKF v0.3, the base: LabBrain follows what it requires, and stays stricter where it allows more"
decided_by: [human:patrickCNMartin, claude-code/claude-opus-5-5]
---

**Decided:**
- **LabBrain targets OKF v0.3,** now published in its own repo,
  `open-knowledge-format/open-knowledge-format`. `index` writes `okf_version: "0.3"`, and sets an
  older one to it.
- **Where v0.3 allows more, LabBrain's rule stands,** and `check` reports what breaks it:
  - every `.md` file has a `type` (v0.3 lets an untyped file sit in a bundle);
  - `index.md` carries frontmatter only at a bundle root, and there only `okf_version`, `title`,
    `description` and `license`: no extension keys.
- **Where v0.3 requires something, LabBrain does it:**
  - `index` keeps a bundle root's `index.md` frontmatter (§8.1);
  - `log.md` has no frontmatter (§9);
  - frontmatter is one YAML mapping with no key given twice (§4, §11.1);
  - a single scalar where a list is expected is a list of one, never split at commas (§11.2).
- **v0.3's rules for links and paths come later, with PR #4,** whose graph and search follow links:
  links from the bundle root (`/Folder/Note.md`), links and symlinks out of the wiki, and
  percent-encoded paths in summaries (§3.2, §6).
- **The parity tests run `okf_vault.sh` with its `OKF_VERSION` line set to `0.3`,** and nothing
  else changed. The other differences are listed in AGENT.md, and
  `test_index_keeps_bundle_metadata` pins the one the fixture reaches.

**Why:** the user's rule of thumb: LabBrain is more restrictive than OKF, and this branch is the
base that later work adds to. `index` broke a v0.3 MUST: it dropped a bundle root's `title`,
`description` and `license`, and would have turned a `"0.3"` declaration back into `"0.2"`. v0.3's
breaking change, path fields read from their own file's folder, is how summaries already wrote
them.

**Rejected:**
- **Extension keys in `index.md`:** the bundle's own metadata is all it needs.
- **The rules for links and paths here:** they belong with the code on PR #4 that follows links,
  so they are written once.
- **Building on `feat/graph-agent`:** the user chose `main`, so this branch doesn't wait for PR #4.

**Cost:**
- **Until PR #4 brings them,** `check` reports a link from the bundle root as broken, labbrain
  still looks on disk for a link that climbs out of the wiki, and `stamp` writes a space in a
  path as it is.
- **The first `index` after the update rewrites every bundle root's `index.md`** by one line.
- **Left open:** v0.3 asks producers to name their own keys `x-<producer>-<name>`; LabBrain's
  (`drift_verification`, `parent`, `children`, `hash_method`, `annotate`, `annotated`) are
  unprefixed.
