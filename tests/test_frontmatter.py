"""Reading frontmatter, and telling its lines apart by key, on the shapes stamp never writes but
humans do."""

import pytest

from labbrain.okf.frontmatter import (
    BadHeader,
    content_hash,
    drift_lines,
    encoded,
    fm_blocks,
    fm_drift,
    fm_get,
    fm_list,
    fm_paths,
    fm_sources,
    set_fm_block,
    split_fm,
    to_url,
    with_fm,
    yaml_problem,
    ys,
)
from labbrain.okf.summaries import children_lines, parent_lines, source_lines

HASH = "a" * 40


def test_split():
    assert split_fm("# No frontmatter\n") == (None, "# No frontmatter\n")
    assert split_fm("---\n---\nbody") == ("", "body")
    assert split_fm("---\r\ntype: Note\r\n---\r\nbody") == ("type: Note", "body")


def test_scalars_and_lists():
    fm = "title: \"A: b\"\nquote: 'it''s'\ntags: [one, two]\nchildren:\n  - a.md\n  - b.md"
    assert fm_get(fm, "title") == "A: b"
    assert fm_get(fm, "quote") == "it's"
    assert fm_get(fm, "missing") is None
    assert fm_list(fm, "tags") == ["one", "two"]
    assert fm_list(fm, "children") == ["a.md", "b.md"]


def test_one_scalar_is_a_list_of_one():
    """OKF 0.3 §11.2: a scalar is one item, never split at commas; null and empty are no list. A
    flow list may run over two lines."""
    fm = "one: lab, notes\nnone: ~\nflow: [a, \"b, c\", 'd']\nempty: []\nblank: ''\ntwo: [a,\n  b]"
    assert fm_list(fm, "one") == ["lab, notes"]
    assert fm_list(fm, "none") == []
    assert fm_list(fm, "flow") == ["a", "b, c", "d"]
    assert fm_list(fm, "empty") == []
    assert fm_list(fm, "blank") == []
    assert fm_list(fm, "two") == ["a", "b"]


def test_an_unclosed_quote_is_kept_as_written():
    assert fm_get('type: "Note', "type") == '"Note'


def test_sources_flow_and_block():
    fm = (
        "sources:\n"
        f"  - {{ resource: Flow.md, hash: {HASH} }}\n"
        f'  - {{ resource: "With space.md", hash: {HASH} }}\n'
        "  - resource: Block.md\n"
        f"    hash: {HASH}\n"
        "other: x"
    )
    assert fm_sources(fm) == [("Flow.md", HASH), ("With space.md", HASH), ("Block.md", HASH)]


def test_drift_entries():
    fm = (
        "drift_verification:\n"
        f"  - {{ resource: A.md, hash: {HASH}, commit: abc1234, summary_hash: {HASH}, "
        "at: 2026-01-01T00:00:00Z, by: agent/test }"
    )
    [e] = fm_drift(fm)
    assert e == {
        "resource": "A.md",
        "hash": HASH,
        "commit": "abc1234",
        "summary_hash": HASH,
        "at": "2026-01-01T00:00:00Z",
        "by": "agent/test",
    }


def test_ys_quotes_only_when_needed():
    assert ys("plain/path.md") == "plain/path.md"
    for s in ("yes", "a: b", "12", "trailing ", "#hash"):
        assert ys(s).startswith('"'), s


def test_set_block_replaces_or_inserts_after_anchor():
    text = "---\ntype: X\ngenerated: { by: a }\ntitle: T\n---\nbody"
    inserted = set_fm_block(text, "drift_verification", ["drift_verification: []"])
    assert inserted.split("\n")[3] == "drift_verification: []"
    assert set_fm_block(inserted, "drift_verification", ["drift_verification:"]).count("drift") == 1


def test_content_hash_ignores_bookkeeping():
    a = "---\ndescription: D\ngenerated: { by: a }\n---\nbody"
    b = "---\ndescription: D\ngenerated: { by: b, at: now }\n---\nbody"
    assert content_hash(a) == content_hash(b)
    assert content_hash(a) != content_hash(a.replace("body", "body!"))


def test_paths_are_written_percent_encoded():
    """OKF 0.3 §6: a path is a URI reference. Read back, it is the path again; one written before
    0.3, unencoded, reads the same."""
    assert to_url("Seeds/Spice rack (old).md") == "Seeds/Spice%20rack%20%28old%29.md"
    entry = dict(resource="My notes/A b.md", hash=HASH, at="2026-01-01T00:00:00Z", by="agent/test")
    fm = "\n".join(
        source_lines([("My notes/A b.md", HASH)])
        + drift_lines([entry])
        + parent_lines("../Top level_summary.md")
        + children_lines(["Sub dir/Sub dir_summary.md"])
    )
    assert f"  - {{ resource: My%20notes/A%20b.md, hash: {HASH} }}" in fm
    assert fm_sources(fm) == [("My notes/A b.md", HASH)]
    assert fm_drift(fm)[0]["resource"] == "My notes/A b.md"
    assert [v for _, v in fm_paths(fm)] == [
        "My%20notes/A%20b.md",
        "My%20notes/A%20b.md",
        "../Top%20level_summary.md",
        "Sub%20dir/Sub%20dir_summary.md",
    ]
    assert all(encoded(v) for _, v in fm_paths(fm))
    old = "sources:\n  - { resource: A b.md, hash: %s }" % HASH
    assert fm_sources(old) == [("A b.md", HASH)]
    assert not encoded(fm_paths(old)[0][1])


def test_every_key_yaml_allows_gets_its_own_lines():
    """A key filed under the one above it is lost when that one is rewritten."""
    fm = "type: Note\n\"title\": Garden\n'x-a': 1\nlab.group: 2\nin charge: Ada"
    assert fm_blocks(fm) == [
        ["type", ["type: Note"]],
        ["title", ['"title": Garden']],
        ["x-a", ["'x-a': 1"]],
        ["lab.group", ["lab.group: 2"]],
        ["in charge", ["in charge: Ada"]],
    ]
    assert fm_get(fm, "title") == "Garden"


def test_comments_above_a_key_are_a_block_of_their_own():
    fm = (
        "# first\ntype: Note  # inline\n"
        "text: |\n  One.\n\n  # Two.\n\n"
        "# about tags\n\ntags: [a]\n# end"
    )
    assert fm_blocks(fm) == [
        [None, ["# first"]],
        ["type", ["type: Note  # inline"]],
        ["text", ["text: |", "  One.", "", "  # Two.", ""]],
        [None, ["# about tags", ""]],
        ["tags", ["tags: [a]"]],
        [None, ["# end"]],
    ]


@pytest.mark.parametrize(
    "fm",
    [
        "children: [a.md, b.md] # note",
        "children: # note\n  - a.md\n  - b.md",
        "children:\n  - a.md # note\n  - b.md",
        "children: # note\n  [a.md,\n  b.md]",
        "children:\n# note\n- 'a.md'\n- \"b.md\"",
        "children: [a.md, b.md]\r\ntype: Note",
    ],
)
def test_a_comment_is_never_part_of_a_list(fm):
    assert fm_list(fm, "children") == ["a.md", "b.md"]


def test_a_comment_is_never_part_of_a_scalar():
    fm = "type: Note # c\ntitle: \"A # b\" # c\nquote: 'it''s' # c\nurl: a#b"
    assert [fm_get(fm, k) for k in ("type", "title", "quote", "url")] == [
        "Note",
        "A # b",
        "it's",
        "a#b",
    ]
    assert fm_sources("sources: # c\n  - { resource: A.md, hash: %s } # c" % HASH) == [
        ("A.md", HASH)
    ]


def test_values_stay_the_text_people_wrote():
    """Composed, not loaded: PyYAML would make these a date, True, a number and a number."""
    digits = "1" * 40
    fm = "at: 2026-02-30\ndraft: yes\nversion: 0.30\nsources: [{ resource: A.md, hash: %s }]"
    fm %= digits
    assert [fm_get(fm, k) for k in ("at", "draft", "version")] == ["2026-02-30", "yes", "0.30"]
    assert fm_sources(fm) == [("A.md", digits)]


def test_a_source_without_a_hash_is_not_labbrains():
    fm = "sources:\n  - { resource: https://example.org }\n  - { id: x, resource: A.md, hash: %s }"
    assert fm_sources(fm % HASH) == [("A.md", HASH)]


def test_a_unicode_line_separator_does_not_shift_the_lines():
    """YAML 1.1 counts U+2028 as the end of a line."""
    assert fm_blocks('title: "a\u2028b"\ntype: Note') == [
        ["title", ['title: "a\u2028b"']],
        ["type", ["type: Note"]],
    ]


def test_a_header_yaml_cannot_read_is_still_read_key_by_key():
    fm = "type: Note\ntitle: Beans: a trial\ntags: [a, b] # c\n"
    fm += "sources:\n  - { resource: A.md, hash: %s }" % HASH
    assert yaml_problem(fm).startswith("isn't valid YAML")
    assert (fm_get(fm, "type"), fm_get(fm, "title")) == ("Note", "Beans: a trial")
    assert (fm_list(fm, "tags"), fm_sources(fm)) == (["a", "b"], [("A.md", HASH)])


@pytest.mark.parametrize(
    "fm, problem",
    [
        ("title: Beans: a trial", "isn't valid YAML"),
        ('type: Note\n"type": Note', "isn't valid YAML: found duplicate key 'type' (line 3)"),
        ("? [a, b]\n: c", "isn't valid YAML: a key is a list or a mapping (line 2)"),
        ("- type", "isn't a YAML mapping"),
        ("{ type: Note, title: Beans }", "doesn't start each key on a line of its own (line 2)"),
        # More than the C loader could nest without crashing Python, so it must not get the header.
        ("a: " + "[" * 6000 + "]" * 6000, "is nested too deep"),
    ],
)
def test_a_header_that_cannot_be_divided_is_never_rewritten(fm, problem):
    assert yaml_problem(fm).startswith(problem)
    with pytest.raises(BadHeader):
        set_fm_block("---\n%s\n---\nbody" % fm, "generated", ["generated: { by: a }"])


def test_a_header_yaml_could_no_longer_read_is_never_saved():
    with pytest.raises(BadHeader):
        with_fm(["type: Note", "  title: Beans"], "body")
    # YAML can name a value and reuse it: replacing the first leaves the second without one
    with pytest.raises(BadHeader):
        set_fm_block("---\na: &name 1\nb: *name\n---\n", "a", ["a: 2"])
