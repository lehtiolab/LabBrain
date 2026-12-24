"""Each command, run the way it is used: in a process of its own, on a copy of the dummy wiki. Its
exit status, what it prints, and which files it changes."""

import os
import shutil
from pathlib import Path

import pytest
from conftest import NOW, append, git, labbrain, snapshot

BY = ("--by", "agent/test")
SUMMARY = "Garden/Garden_summary.md"
STAMP_USAGE = "usage: stamp --by ACTOR SUMMARY...   (e.g. --by claude-code/claude-opus-5-5)"
DRIFT_USAGE = "usage: drift-stamp --by ACTOR FILE [SUMMARY...]   (after a drift check of FILE)"
TOMATOES_HOT = "  4  Garden/Tomatoes.md   (3 commit(s) + uncommitted)   DUE"
NEVER_CHECKED = "       summary   %s (stale: changed; never checked: DUE)" % SUMMARY


def run(vault, *args):
    """(exit status, lines printed, files changed) of one command."""
    before = snapshot(vault)
    code, out = labbrain(vault, *args)
    after = snapshot(vault)
    changed = sorted(f for f in before.keys() | after.keys() if before.get(f) != after.get(f))
    return code, out.splitlines(), changed


# args, exit status, lines it prints (some of them), files it changes (all of them)
CASES = [
    (("stale",), 1, [SUMMARY, "    new      Fresh.md", "    changed  Tomatoes.md"], []),
    (("stamp", *BY, SUMMARY), 0, ["stamped " + SUMMARY], [SUMMARY]),
    (("stamp", SUMMARY), 2, [STAMP_USAGE], []),
    (("stamp", *BY), 2, [STAMP_USAGE], []),
    (("index",), 0, ["wrote Garden/index.md"], ["Garden/index.md"]),
    (
        ("frontmatter", "--by", "human:tester"),
        0,
        ["added frontmatter: Garden/Beans.md", "added frontmatter: Kitchen/Shopping.md"],
        ["Garden/Beans.md", "Garden/Fresh.md", "Kitchen/Shopping.md"],
    ),
    (
        ("links",),
        0,
        [
            "rewrote links: Garden/Tomatoes.md",
            "  unresolved in Garden/Tomatoes.md: Missing note",
            "  unresolved in Kitchen/Pickling.md: Brine.md",
            "carried hashes forward: " + SUMMARY,
        ],
        ["Garden/Beans.md", "Garden/Fresh.md", SUMMARY, "Garden/Tomatoes.md", "Kitchen/Recipes.md"],
    ),
    (("links", "Garden/Fresh.md"), 0, ["rewrote links: Garden/Fresh.md"], ["Garden/Fresh.md"]),
    (("hot",), 0, [TOMATOES_HOT, NEVER_CHECKED], []),
    (
        ("hot", "--days", "365", "--min", "1", "--recheck", "1"),
        0,
        [TOMATOES_HOT, "  2  Shelf/Jars.md   (2 commit(s))   DUE"],
        [],
    ),
    (("drift-stamp", *BY, "Garden/Tomatoes.md"), 0, ["drift-stamped " + SUMMARY], [SUMMARY]),
    (("drift-stamp", *BY, "Garden/Beans.md", SUMMARY), 0, ["drift-stamped " + SUMMARY], [SUMMARY]),
    (
        ("drift-stamp", *BY, "Garden/Tomatoes.md", "Kitchen/Session_2026-01-05.md"),
        1,
        ["  not a summary, no tag: Kitchen/Session_2026-01-05.md"],
        [],
    ),
    (("drift-stamp", *BY, "Garden/Nope.md"), 2, ["no such file: Garden/Nope.md"], []),
    (("drift-stamp", "Garden/Tomatoes.md"), 2, [DRIFT_USAGE], []),
]


@pytest.mark.parametrize("args, code, lines, files", CASES, ids=[" ".join(c[0]) for c in CASES])
def test_command(vault, args, code, lines, files):
    got, out, changed = run(vault, *args)
    assert (got, changed) == (code, files)
    assert [line for line in lines if line not in out] == []


def test_check_sees_every_case_in_the_fixture(vault):
    """Guards the fixture: a case it stops reaching fails here, instead of passing by never
    running."""
    code, out, changed = run(vault, "check")
    assert (code, changed, out[-1]) == (1, [], "20 problem(s).")
    for expect in (
        "Garden/Beans.md: no frontmatter (run: frontmatter)",
        "Kitchen/Shopping.md: frontmatter has no type (run: frontmatter)",
        "Garden/Garden_summary.md: stale: changed Tomatoes.md",
        "Garden/Garden_summary.md: stale: new Fresh.md",
        "Garden/index.md: out of date (run: index)",
        "Garden/Fresh.md: wikilink [[Beans]] (run: links)",
        "Kitchen/Pickling.md: broken Brine.md",
        "log.md: log.md date headings must be YYYY-MM-DD: Jan 5",
    ):
        assert expect in out, expect


def test_what_frontmatter_and_links_write(vault):
    """A raw note gets a minimal header; its text changes only in its link syntax."""
    assert labbrain(vault, "frontmatter", "--by", "human:tester")[0] == 0
    assert labbrain(vault, "links")[0] == 0
    assert (vault / "Garden" / "Beans.md").read_text() == (
        "---\ntype: Note\ngenerated: { by: human:tester }\n---\n"
        "# Beans\nPlanted beside the [Tomatoes](Tomatoes.md) in rows of ten.\n"
    )
    assert (
        (vault / "Kitchen" / "Shopping.md")
        .read_text()
        .startswith("---\ntype: Note\ngenerated: { by: human:tester }\naliases: [groceries]\n---\n")
    )
    tomatoes = (vault / "Garden" / "Tomatoes.md").read_text()
    for written in (
        "[salsa](../Kitchen/Recipes.md#Salsa)",
        "[Recipes § Salsa](../Kitchen/Recipes.md#Salsa)",
        "![diagram.png|300](diagram.png)",
        "[Spice rack](../Kitchen/Spice%20rack.md)",
        "[Trials](#Trials)",
        "[[Missing note]]",  # nothing to link to: left as it is
    ):
        assert written in tomatoes, written
    assert "[Recipes](../Kitchen/Recipes.md)" in (vault / "Garden" / "Fresh.md").read_text()


def test_links_drops_a_drift_record_whose_file_is_gone(vault):
    """And the drift_verification key with it, once its last record goes."""
    assert labbrain(vault, "drift-stamp", *BY, "Garden/Beans.md", SUMMARY)[0] == 0
    assert "drift_verification:" in (vault / SUMMARY).read_text()
    (vault / "Garden" / "Beans.md").unlink()
    assert labbrain(vault, "links")[0] == 0
    assert "drift_verification" not in (vault / SUMMARY).read_text()


def test_labbrains_own_files_are_invisible(vault_template, tmp_path):
    """labbrain never looks inside _maps/ at the wiki root, or at the root of a repo in it (Shelf/,
    drawn with --vault Shelf), where it draws its pictures, nor at the wiki's config at its root:
    each command sees the same wiki with them as without."""
    bare, wiki = (
        Path(shutil.copytree(vault_template, tmp_path / name / "vault", symlinks=True))
        for name in ("bare", "with")
    )
    (wiki / "labbrain.yaml").write_text("graph: {hidden: [Session Summary]}\n")
    (wiki / "topics.yaml").write_text("garden: {synonyms: [beds]}\n")
    maps = ("_maps", os.path.join("Shelf", "_maps"))
    for m in maps:
        (wiki / m / "Garden").mkdir(parents=True)
        for name in ("hierarchy.yaml", "hierarchy.canvas", "Garden/plan.html", "Stray.md"):
            (wiki / m / name).write_text("[[Beans]] and [a broken link](Nope.md)\n")
    for args in (("check",), ("stale",), ("index",), ("links",), ("hot",)):
        assert labbrain(wiki, *args) == labbrain(bare, *args), args
    own = (*maps, "labbrain.yaml", "topics.yaml")
    assert {k: v for k, v in snapshot(wiki).items() if not k.startswith(own)} == snapshot(bare)


def test_a_nights_work(vault):
    """The commands in order, each reading what the one before it wrote."""
    for args in [
        ("drift-stamp", *BY, "Garden/Beans.md", SUMMARY),
        ("frontmatter", "--by", "human:tester"),
        ("links",),
        ("stamp", *BY, SUMMARY),
        ("index",),
        ("drift-stamp", *BY, "Garden/Tomatoes.md"),
    ]:
        assert labbrain(vault, *args)[0] == 0, args
    code, out = labbrain(vault, "check")
    assert (code, out.splitlines()) == (
        1,
        [
            "log.md: log.md date headings must be YYYY-MM-DD: Jan 5",
            "Shelf/Shelf_summary.md: stale: changed Jars.md",
            "Garden/Tomatoes.md: wikilink [[Missing note]] (run: links)",
            "Kitchen/Pickling.md: broken Brine.md",
            "4 problem(s).",
        ],
    )
    assert (
        "  4  Garden/Tomatoes.md   (3 commit(s) + uncommitted)   skip: checked"
        in (labbrain(vault, "hot")[1])
    )
    # One more change to the file is due only with --recheck 1; an edit to the summary counts too.
    later = NOW + 3600
    append(vault / "Garden" / "Tomatoes.md", "\nWeek 3: picked.\n")
    git(vault, "commit", "-q", "-m", "week 3", "--", "Garden/Tomatoes.md", at=later)
    assert "1 change since)" in labbrain(vault, "hot")[1]
    assert "1 change since: DUE)" in labbrain(vault, "hot", "--recheck", "1")[1]
    append(vault / SUMMARY, "\n- Week 3 was picked.\n")
    git(vault, "commit", "-q", "-m", "summary", "--", SUMMARY, at=later + 60)
    assert "1 change since + 1 summary edit)" in labbrain(vault, "hot")[1]
