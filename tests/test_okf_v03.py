"""What OKF 0.3 changed in labbrain: bundle metadata in index.md, log.md without frontmatter,
frontmatter that is one YAML mapping. Where OKF allows more, labbrain stays
stricter. Links and paths come later."""

from labbrain.okf.check import check
from labbrain.okf.index import build_indexes

VERSION = 'okf_version: "0.3"\n'
META = "title: Test garden\ndescription: Notes from a test garden.\nlicense: CC-BY-4.0\n"


def about(vault, rel):
    """check's problems with one file."""
    return [msg for p, msg in check(vault, {}) if p == rel]


def test_a_bundle_root_index_may_carry_bundle_metadata(vault, git_env):
    root = vault / "index.md"
    text = root.read_text(encoding="utf-8")
    root.write_text(text.replace(VERSION, VERSION + META, 1), encoding="utf-8")
    assert about(vault, "index.md") == []
    root.write_text(text.replace(VERSION, VERSION + "x-acme-owner: someone\n", 1))
    assert about(vault, "index.md") == [
        "index.md may only carry okf_version, title, description and license: x-acme-owner"
    ]


def test_index_keeps_bundle_metadata_and_sets_the_version(vault, git_env):
    """A bundle from before 0.3 is declared 0.3 once regenerated; what else it carries stays."""
    root = vault / "index.md"
    text = root.read_text(encoding="utf-8")
    root.write_text(text.replace(VERSION, 'okf_version: "0.2"\n' + META, 1), encoding="utf-8")
    assert "index.md" in build_indexes(vault)[0]
    assert root.read_text(encoding="utf-8") == text.replace(VERSION, VERSION + META, 1)


def test_a_new_bundle_root_gets_a_clean_header(tmp_path):
    (tmp_path / "Notes").mkdir()
    (tmp_path / "Notes" / "A.md").write_text("---\ntype: Note\n---\n# A\n")
    build_indexes(str(tmp_path))
    assert (tmp_path / "index.md").read_text().startswith('---\nokf_version: "0.3"\n---\n\n# ')


def test_frontmatter_in_a_folder_index(vault, git_env):
    index = vault / "Garden" / "index.md"
    index.write_text("---\ntitle: Garden\n---\n" + index.read_text(encoding="utf-8"))
    assert "index.md may carry frontmatter only at a bundle root" in about(vault, "Garden/index.md")


def test_log_md_carries_no_frontmatter(vault, git_env):
    log = vault / "Shelf" / "log.md"
    log.write_text("---\ntitle: Log\n---\n" + log.read_text(encoding="utf-8"))
    assert about(vault, "Shelf/log.md") == ["log.md may not carry frontmatter"]


def test_frontmatter_is_one_yaml_mapping(vault, git_env):
    notes = {
        "Twice.md": "type: Note\ntype: Note",
        "Nested.md": "type: Note\ngenerated: { by: human:a, by: human:b }",
        "Quote.md": 'type: "Note',
        "List.md": "- type\n- Note",
        "Key.md": "? [a, b]\n: c\ntype: Note",
    }
    for name, fm in notes.items():
        (vault / "Garden" / name).write_text("---\n%s\n---\n# %s\n" % (fm, name))
    problems = {name: about(vault, "Garden/" + name) for name in notes}
    assert problems["Twice.md"] == [
        "frontmatter isn't valid YAML: found duplicate key 'type' (line 3)"
    ]
    assert problems["Nested.md"] == [
        "frontmatter isn't valid YAML: found duplicate key 'by' (line 3)"
    ]
    assert problems["Quote.md"][0].startswith("frontmatter isn't valid YAML")
    assert problems["Key.md"][0].startswith("frontmatter isn't valid YAML")
    assert problems["List.md"] == [
        "frontmatter isn't a YAML mapping",
        "frontmatter has no type (run: frontmatter)",
    ]
