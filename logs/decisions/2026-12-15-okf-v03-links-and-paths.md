---
date: 2026-12-15
title: "OKF v0.3 links and paths: read the way the spec reads them, still written relative"
decided_by: [human:patrickCNMartin, claude-code/claude-opus-5-5]
---

**Decided:**
- **One resolver for every link:** `links.link_target` for a markdown link, `in_wiki` for a path
  already decoded. A path starting with `/` resolves from the root of the linking file's own repo
  (`git.owning_repo`); any other from the file's folder; one that climbs out of the wiki resolves to
  nothing, and is never read (OKF 0.3 §6). `check`, `links`, drift's citations, the graph,
  `hierarchy` and the Contents lines `index` reads all use it.
- **The same behaviour otherwise.** The wiki still writes links relative: `check` flags a link
  from the bundle root, in any file, and `links` rewrites it relative, to the same place even when
  the file isn't written yet. A broken link, or one out of the wiki, is flagged only in
  agent-written files. A path the graph can't find is still looked up by name, as Obsidian would.
- **Paths labbrain writes are percent-encoded** (`to_url`): `stamp`, `drift-stamp` and `links`
  write a summary's `sources`, `drift_verification`, `parent` and `children` so. Both forms read the
  same; `check` flags a summary with unencoded paths, and `links` rewrites them. They are written
  without quotes (`resource: Seed%20list.md`): the user wants headers that read clean.
- **A symlink out of the wiki is skipped** when labbrain walks it (§3.2).

**Why:** the user asked for the link part of OKF v0.3 on this branch, whose graph and search follow
links, with the same behaviour overall. Before, a link from the bundle root was looked for from the
filesystem's root: `check` called it broken, drift missed it, and the graph found it only by name. A
relative link out of the wiki was looked for on disk, which v0.3 forbids. `stamp` wrote
`Spice rack.md` where v0.3's URI references need `Spice%20rack.md`.

**Rejected:**
- **Accepting links from the bundle root as the wiki's own form,** as v0.3 does: two ways to write
  a link, and a `/` that means a different folder in each repo of a wiki.
- **Edges from path fields** (v0.3 §6.4: `resource`, `superseded_by`): the graph keeps its link,
  `covers` and `child` edges for now; `covers` already comes from what `sources` records.
- **The base v0.3 rules here:** version, `index.md` and `log.md` frontmatter, YAML checks and
  PyYAML are on `feat/okf-v03`.

**Cost:**
- **`feat/okf-v03` says in AGENT.md that the link rules aren't in yet;** when both are merged, that
  sentence goes. It also retires `okf_vault.sh`: this branch's parity tests go when it takes in
  `main`, and no difference from the script is listed for this change. The two branches touch the
  same lines in `check.py`, `AGENT.md` and the `check` table in `docs/usage.md`, so their merge
  needs a hand there.
- **The graph cache needs no rebuild:** `parse()` still stores links as written, and they are
  resolved when the graph is built.
- **A `/` link in a sub-repo whose target isn't there** is reported broken, and `links` then finds
  it by name, as it does any link it can't resolve.
- **A sub-repo cloned on its own** sees its links to the rest of the wiki as external.
