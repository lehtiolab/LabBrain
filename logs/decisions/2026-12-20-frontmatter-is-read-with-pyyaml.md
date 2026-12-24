---
date: 2026-12-20
title: Frontmatter is read with PyYAML everywhere, and written back as the lines people wrote
decided_by: [human:patrickCNMartin, claude-code/claude-opus-5-5]
supersedes: 2026-12-15-check-reads-frontmatter-with-pyyaml.md
---

**Decided:**
- **PyYAML reads all frontmatter,** and the hand-written parser goes. It says where each key starts;
  labbrain replaces its own keys' lines and puts every other line back as it was. PyYAML still never
  writes frontmatter.
- **It composes, and never loads:** a value stays the text written. No date, number or `yes` is
  converted, so none can fail or change.
- **A header YAML can't divide into keys is never rewritten.** It is still read, key by key, as
  before. Each command names it, goes on with the other files and exits with 1; `stamp` checks them
  all first and writes nothing.
- **`check` reports a value that other YAML tools can't load,** such as the date `2026-02-30`.

**Why:** the review of PR #8 found that two parsers read the same header differently. The hand-written
one filed a key it didn't recognise (`"title"`, `lab.group`) under the key above, so `index` deleted
it, `stamp`, `links` and `drift-stamp` did the same in summaries, and `check` didn't see it. It took
comments for values, which made current summaries look stale. One impossible date stopped `check` for
the whole wiki. OKF 0.3 says a tool must keep the keys it doesn't know (§4.1), and should not
re-serialize values it didn't change (§4).

**Rejected:**
- **Patching the hand-written parser for the four cases:** it would still know less YAML than the
  files can hold, and fail on the next one.
- **A library that writes YAML and keeps comments, such as ruamel.yaml:** one more dependency, when
  putting the original lines back is enough.

**Cost:**
- **PyYAML's C loader crashes Python past some 20,000 nested values,** so a header that could nest
  that deep is read with the slower Python loader, which raises.
- **A description over several lines now counts in full** in a summary's content hash, where it was
  read as `|`. A drift check of such a summary may come due once more.
- **`build_indexes` and `carry_hashes` return what they refused too, and so does `drift_stamp`.**
  `unquote_yaml` is gone; `topics.py` on `feat/graph-agent` imports it, so PR #4 has to adapt.
- **Still lost:** a comment at the end of a line labbrain replaces, or inside a block it replaces.
