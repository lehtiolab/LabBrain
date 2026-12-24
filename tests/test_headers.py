"""What the commands do with the headers people write: nothing in one is lost, one bad header never
stops the others, and one YAML can't read is left as it is."""

import pytest
from conftest import labbrain, snapshot

from labbrain.okf.check import check
from labbrain.okf.index import build_indexes
from labbrain.okf.notes import add_frontmatter
from labbrain.okf.summaries import assemble, staleness, stamp

BY = ("--by", "agent/test")
SUMMARY = "Garden/Garden_summary.md"
BROKEN = "type: %s\ntitle: Beans: a trial"  # a colon and a space: YAML reads a second key
COLON = "frontmatter isn't valid YAML: mapping values are not allowed"


def note(path, header, body="# Title\n"):
    path.write_text("---\n%s\n---\n%s" % (header, body), encoding="utf-8")


def header(path):
    return path.read_text(encoding="utf-8").split("---\n")[1]


def about(vault, rel):
    return [msg for p, msg in check(vault, {}) if p == rel]


def insert(path, before, lines):
    """Add lines to a header, above the first one that starts with before."""
    text = path.read_text(encoding="utf-8")
    assert "\n" + before in text
    path.write_text(text.replace("\n" + before, "\n" + lines + before, 1), encoding="utf-8")


# index


def test_index_changes_only_the_version_of_a_bundle_header(vault, git_env):
    root = vault / "index.md"
    kept = (
        '"title": Garden\n# who may reuse it\nlicense: CC-BY-4.0  # since June\n'
        "description: |\n  First paragraph.\n\n  Second paragraph.\n"
    )
    text = root.read_text(encoding="utf-8")
    version = 'okf_version: "0.3"\n'
    root.write_text(text.replace(version, 'okf_version: "0.2"\n' + kept, 1), encoding="utf-8")
    assert "index.md" in build_indexes(vault)[0]
    assert header(root) == version + kept
    assert build_indexes(vault) == ([], [])


def test_a_description_over_many_lines_is_one_line_in_a_listing(tmp_path):
    note(tmp_path / "A.md", "type: Note\ndescription: |\n  First.\n\n  Second.")
    build_indexes(str(tmp_path))
    assert "* [A](A.md) - First. Second.\n" in (tmp_path / "index.md").read_text()


def test_index_never_writes_a_header_yaml_cannot_read(vault, git_env):
    root = vault / "index.md"
    text = root.read_text().replace('okf_version: "0.3"', "okf_version: &v 1\ntitle: *v", 1)
    root.write_text(text)
    assert [p for p, _ in build_indexes(vault)[1]] == ["index.md"]
    assert root.read_text() == text


# check


def test_one_impossible_date_does_not_stop_check(vault, git_env):
    before = check(vault, {})
    note(vault / "Garden" / "Soil" / "Dates.md", "type: Note\ndate: 2026-02-30")
    note(vault / "Garden" / "Soil" / "Nested.md", "type: Note\nseen: { on: 2026-13-01 }")
    after = check(vault, {})
    assert [p for p in before if p not in after] == []
    for name, problem in {
        "Dates.md": "date: 2026-02-30 (day is out of range for month)",
        "Nested.md": "seen: { on: 2026-13-01 } (month must be in 1..12)",
    }.items():
        assert [m for p, m in after if p == "Garden/Soil/" + name] == [
            "frontmatter has a value YAML tools can't load: " + problem
        ]


@pytest.mark.parametrize("key", ["x-owner", '"x-owner"', "'x-owner'", "x.owner", "x owner"])
def test_no_spelling_hides_a_key_from_check(vault, git_env, key):
    insert(vault / "index.md", "okf_version", key + ": someone\n")
    assert about(vault, "index.md") == [
        "index.md may only carry okf_version, title, description and license: " + key.strip("\"'")
    ]


def test_a_comment_does_not_make_a_summary_stale(vault, git_env):
    stamp(vault, SUMMARY, "agent/test")
    assert "\nchildren:\n" in (vault / SUMMARY).read_text()
    (vault / SUMMARY).write_text(
        (vault / SUMMARY).read_text().replace("\nchildren:\n", "\nchildren: # subfolders\n")
    )
    assert staleness(vault, SUMMARY) == []


# stamp, drift-stamp and links, which rewrite a summary's header

KEPT = [
    "# who looks after it",
    '"owner": Ada',
    "lab.group: Soil",
    "story: |\n  Planted.\n\n  Picked.  \n",
]


@pytest.mark.parametrize("above", ["hash_method", "sources", "children"])
def test_a_summary_keeps_what_people_add_to_its_header(vault, above):
    """Wherever it sits: the keys around it are all rewritten."""
    assert labbrain(vault, "stamp", *BY, SUMMARY)[0] == 0
    insert(vault / SUMMARY, above, "\n".join(KEPT) + "\n")
    for args in [
        ("drift-stamp", *BY, "Garden/Beans.md", SUMMARY),
        ("links",),
        ("stamp", *BY, SUMMARY),
    ]:
        assert labbrain(vault, *args)[0] == 0, args
        for lines in KEPT:
            assert header(vault / SUMMARY).count(lines) == 1, (args, lines)
    first = header(vault / SUMMARY)
    stamp(vault, SUMMARY, "agent/test", at="now")
    stamp(vault, SUMMARY, "agent/test", at="now")
    assert len(header(vault / SUMMARY).split("\n")) == len(first.split("\n"))


def test_a_comment_outlives_the_key_below_it(vault, git_env):
    insert(vault / SUMMARY, "sources", "# built by hand at first\n")
    stamp(vault, SUMMARY, "agent/test")
    assert "\n# built by hand at first\nsources:\n" in header(vault / SUMMARY)


def test_a_comment_never_moves_into_a_text():
    """Keys are put in order, so a comment can land under a | text, whose lines are indented."""
    lines = assemble("  # mine\ngenerated: { by: a }\ndescription: |\n  Text.", {}, "")
    assert lines[1:] == ["description: |", "  Text.", "# mine", "generated: { by: a }"]


# frontmatter


@pytest.mark.parametrize(
    "was, now",
    [
        ('"type": Plan', '"type": Plan'),
        ("type:\ntitle: A", "type: Note\ngenerated: { by: human:a }\ntitle: A"),
        ('"generated": { by: b }', 'type: Note\n"generated": { by: b }'),
        ("# mine\n\ntitle: A", "type: Note\ngenerated: { by: human:a }\n# mine\n\ntitle: A"),
    ],
)
def test_frontmatter_never_writes_a_key_twice(tmp_path, was, now):
    note(tmp_path / "A.md", was)
    assert add_frontmatter(str(tmp_path), "A.md", "human:a", False) == (was != now)
    assert (tmp_path / "A.md").read_text() == "---\n%s\n---\n# Title\n" % now


def test_frontmatter_keeps_windows_line_endings(tmp_path):
    (tmp_path / "A.md").write_bytes(b"---\r\ntitle: A\r\ntags: [a]\r\n---\r\n# A\r\n")
    add_frontmatter(str(tmp_path), "A.md", "human:a", False)
    assert (tmp_path / "A.md").read_bytes() == (
        b"---\r\ntype: Note\r\ngenerated: { by: human:a }\r\n"
        b"title: A\r\ntags: [a]\r\n---\r\n# A\r\n"
    )


# a header YAML can't read: every command that would rewrite it names it, leaves it and goes on


def refused(vault, *args):
    """(exit status, lines printed, files changed)."""
    before = snapshot(vault)
    code, out = labbrain(vault, *args)
    after = snapshot(vault)
    return code, out, sorted(f for f in after if before.get(f) != after[f])


def test_index_leaves_a_broken_header_and_writes_the_rest(vault):
    insert(vault / "index.md", "okf_version", "title: Beans: a trial\n")
    code, out, changed = refused(vault, "index")
    assert (code, changed) == (1, ["Garden/index.md"])
    assert "not rewritten: index.md: " + COLON in out


def test_frontmatter_leaves_a_broken_header_and_does_the_rest(vault):
    note(vault / "Garden" / "Odd.md", "title: Beans: a trial")
    code, out, changed = refused(vault, "frontmatter", "--by", "human:tester")
    assert (code, changed) == (1, ["Garden/Beans.md", "Garden/Fresh.md", "Kitchen/Shopping.md"])
    assert "not rewritten: Garden/Odd.md: " + COLON in out


def test_stamp_writes_nothing_when_one_header_is_broken(vault):
    soil = "Garden/Soil/Soil_summary.md"
    insert(vault / soil, "generated", "note: Beans: a trial\n")
    code, out, changed = refused(vault, "stamp", *BY, SUMMARY, soil)
    assert (code, changed) == (2, [])
    assert "not rewritten: %s: %s" % (soil, COLON) in out


def test_drift_stamp_and_links_leave_a_broken_summary(vault):
    insert(vault / SUMMARY, "generated", "note: Beans: a trial\n")
    code, out, changed = refused(vault, "drift-stamp", *BY, "Garden/Beans.md", SUMMARY)
    assert (code, changed) == (1, [])
    assert "not rewritten: %s: %s" % (SUMMARY, COLON) in out
    before = header(vault / SUMMARY)
    code, out, changed = refused(vault, "links")
    assert (code, header(vault / SUMMARY)) == (1, before)
    assert "Garden/Tomatoes.md" in changed  # links in the text are still rewritten
    assert "not rewritten: %s: %s" % (SUMMARY, COLON) in out


def test_topics_leaves_a_broken_header(vault):
    insert(vault / SUMMARY, "generated", "note: Beans: a trial\n")
    code, out, changed = refused(vault, "topics", *BY, SUMMARY, "garden")
    assert (code, changed) == (1, [])
    assert "not rewritten: %s: %s" % (SUMMARY, COLON) in out


def test_a_broken_summary_is_still_read(vault, git_env):
    """check reports its header, and doesn't also call everything it records stale."""
    stamp(vault, SUMMARY, "agent/test")
    insert(vault / SUMMARY, "generated", "note: Beans: a trial\n")
    assert staleness(vault, SUMMARY) == []
    problems = about(vault, SUMMARY)
    assert problems[0].startswith(COLON)
    assert [m for m in problems if m.startswith("stale")] == []
