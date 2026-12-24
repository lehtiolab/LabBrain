"""Links and paths the way OKF 0.3 reads them: from the bundle root when they start with /, never
out of the wiki, and percent-encoded in summaries; symlinks out of the wiki aren't followed. The
wiki still writes its links relative, so check flags a root-relative link and links rewrites it."""

import os

from conftest import append

from labbrain.okf.check import check
from labbrain.okf.drift import citations
from labbrain.okf.files import md_files, text_files
from labbrain.okf.git import git_hashes
from labbrain.okf.graph import build_graph
from labbrain.okf.hierarchy import link_targets
from labbrain.okf.index import contents_descriptions
from labbrain.okf.links import carry_hashes, convert_links, link_target
from labbrain.okf.summaries import staleness, stamp

SUMMARY = "Garden/Garden_summary.md"


def about(vault, rel):
    """check's problems with one file."""
    return [msg for p, msg in check(str(vault), {}) if p == rel]


def test_link_targets(vault):
    beans = "Garden/Beans.md"
    assert link_target(vault, beans, "https://example.org/a.md") is None
    assert link_target(vault, beans, "#Rows") is None
    assert link_target(vault, beans, "../../outside.md") is None  # never read
    assert link_target(vault, beans, "Tomatoes.md#Trials") == "Garden/Tomatoes.md"
    assert link_target(vault, beans, "/Kitchen/Spice%20rack.md") == "Kitchen/Spice rack.md"
    # a link from the bundle root starts at the root of the file's own repo
    assert link_target(vault, "Shelf/Jars.md", "/Shelf_summary.md") == "Shelf/Shelf_summary.md"


def test_links_rewrites_root_relative_links(vault):
    text = (
        "[P](/Kitchen/Pickling.md#Pickling), [S](/Kitchen/Spice%20rack.md), "
        "[B](/Kitchen/Brine.md), [O](../../outside.md)\n"
    )
    new, missing = convert_links(vault, "Garden/Beans.md", text)
    assert new == (
        "[P](../Kitchen/Pickling.md#Pickling), [S](../Kitchen/Spice%20rack.md), "
        "[B](../Kitchen/Brine.md), [O](../../outside.md)\n"
    )
    assert missing == ["/Kitchen/Brine.md"]  # not written yet; the link out of the wiki isn't read
    new, missing = convert_links(vault, "Shelf/Jars.md", "[S](/Shelf_summary.md)")
    assert (new, missing) == ("[S](Shelf_summary.md)", [])


def test_check_flags_root_relative_links(vault, git_env):
    """In any file; a broken one, or one out of the wiki, only in agent-written files, as before."""
    append(vault / "Garden" / "Beans.md", "\n[Brine](/Kitchen/Brine.md)\n")
    beans = about(vault, "Garden/Beans.md")
    assert beans[-1] == "root-relative link /Kitchen/Brine.md (run: links)"
    links = "[P](/Kitchen/Pickling.md) [B](/Kitchen/Brine.md) [O](../../out.md)"
    append(vault / SUMMARY, "\n" + links + "\n")
    assert about(vault, SUMMARY)[-4:] == [
        "root-relative link /Kitchen/Pickling.md (run: links)",
        "root-relative link /Kitchen/Brine.md (run: links)",
        "broken /Kitchen/Brine.md",
        "outside the wiki ../../out.md",
    ]
    append(vault / "Shelf" / "Shelf_summary.md", "\n[J](/Jars.md)\n")
    assert about(vault, "Shelf/Shelf_summary.md")[-1] == "root-relative link /Jars.md (run: links)"


def test_drift_counts_root_relative_links(vault):
    before = citations(str(vault)).get("Kitchen/Pickling.md", {}).get(SUMMARY, 0)
    append(vault / SUMMARY, "\n[P](/Kitchen/Pickling.md)\n")
    assert citations(str(vault))["Kitchen/Pickling.md"][SUMMARY] == before + 1


def test_the_graph_and_the_tree_follow_them(vault):
    """A root-relative link is an edge, and an arrow in the tree; a link out of the wiki is
    neither, even to a file the wiki has a namesake of."""

    def links():
        graph, _ = build_graph(str(vault), {}, set(), {})
        return {e["to"] for e in graph["edges"] if e["kind"] == "link" and e["from"] == SUMMARY}

    edges, arrows = links(), link_targets(str(vault), SUMMARY)
    append(vault / SUMMARY, "\n[P](/Kitchen/Pickling.md) [J](../../elsewhere/Jars.md)\n")
    assert links() - edges == {"Kitchen/Pickling.md"}
    assert link_targets(str(vault), SUMMARY) == arrows + ["Kitchen/Pickling.md"]


def test_contents_lines_with_root_relative_links(vault):
    """A summary's Contents line describes the file it links to, however the link is written."""
    (vault / "Kitchen" / "Kitchen_summary.md").write_text(
        "---\ntype: Folder Summary\n---\n# Kitchen — Summary\n\n## Contents\n"
        "- [Shopping](/Kitchen/Shopping.md) — what to buy next\n"
    )
    assert contents_descriptions(str(vault))["Kitchen/Shopping.md"] == "what to buy next"


def test_summary_paths_are_percent_encoded(vault, git_env):
    """stamp writes them encoded; one written before 0.3 reads the same, check flags it, and
    links rewrites it."""
    (vault / "Garden" / "Seed list.md").write_text("---\ntype: Note\n---\n# Seed list\n")
    stamp(str(vault), SUMMARY, "agent/test")
    summary = vault / SUMMARY
    text = summary.read_text(encoding="utf-8")
    assert "  - { resource: Seed%20list.md, hash: " in text
    assert staleness(str(vault), SUMMARY) == []
    assert not [m for m in about(vault, SUMMARY) if "percent" in m]
    summary.write_text(text.replace("Seed%20list.md", "Seed list.md"), encoding="utf-8")
    assert staleness(str(vault), SUMMARY) == []
    assert "paths must be percent-encoded (run: links): Seed list.md" in about(vault, SUMMARY)
    updated, refused = carry_hashes(str(vault), git_hashes(str(vault), text_files(str(vault))))
    assert (SUMMARY in updated, refused) == (True, [])
    assert summary.read_text(encoding="utf-8") == text


def test_symlinks_out_of_the_wiki_are_not_followed(vault, tmp_path):
    out = tmp_path / "elsewhere"
    out.mkdir()
    (out / "Secret.md").write_text("---\ntype: Note\n---\n# Secret\n")
    os.symlink(out, vault / "Garden" / "Out")
    os.symlink(out / "Secret.md", vault / "Garden" / "Secret.md")
    os.symlink(vault / "Kitchen" / "Pickling.md", vault / "Garden" / "Pickled.md")
    files = md_files(str(vault))
    assert "Garden/Pickled.md" in files
    assert not [f for f in files if "Out/" in f or f.endswith("Secret.md")]
