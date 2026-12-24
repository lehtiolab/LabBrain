---
date: 2026-12-15
title: "okf_vault.sh is retired: labbrain is its own reference"
decided_by: [human:patrickCNMartin, claude-code/claude-opus-5-5]
---

**Decided:**
- **`tests/reference/okf_vault.sh` and `tests/test_parity.py` are deleted.** The script that
  labbrain was moved from no longer judges it.
- **`tests/test_commands.py` takes their place.** It runs each command the way it is used, in a
  process of its own, on a copy of the dummy wiki, and checks its exit status, the lines it prints
  and which files it changes: the cases the parity tests ran, a night's work in order, and the
  fixture's guard, `test_check_sees_every_case_in_the_fixture`.
- **labbrain builds the dummy wiki itself:** `conftest.labbrain` stamps and indexes it, where the
  script did.
- **AGENT.md's list of differences from the script is gone,** and so is its rule that the script is
  the contract. A change in behaviour now changes `test_commands.py` in the same commit.

**Why:** the user's decision. More people will contribute, and every change on purpose had to be
written down as a difference from a script nobody runs any more. With OKF v0.3 the differences were
growing faster than what the script still pinned down.

**Rejected:**
- **Freezing the script's outputs as files to compare against:** a page of expected output for
  every command, rewritten by hand at each change; checking the lines that matter says more.

**Cost:**
- **Coverage holds at 97%,** but the tests check chosen lines, not every byte a command prints. A
  change to a line nobody checks passes unseen.
- **The `feat/okf-v03` record of v0.3** says the parity tests run the script with its version set
  to 0.3; that no longer holds.
- **Branches made before this one** still carry the script and their parity tests; they go when
  those branches take in `main`.
