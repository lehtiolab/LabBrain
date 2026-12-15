"""The package does what okf_vault.sh does: same output, exit status and files, per command.

Each case runs the reference script on one copy of the dummy vault and the package on another.
Timestamps are masked, since the two runs read the clock a moment apart.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ENV, NOW, append, git

PACKAGE = [sys.executable, "-m", "labbrain"]
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def run(prefix, vault, args):
    p = subprocess.run(
        [*prefix, *args, "--vault", str(vault)], cwd=vault, env=ENV, capture_output=True, text=True
    )
    return p.returncode, TIME.sub("<TIME>", p.stdout)


def snapshot(vault):
    """Every file outside .git, timestamps masked."""
    files = {}
    for root, dirs, names in os.walk(vault):
        dirs[:] = [d for d in dirs if d != ".git"]
        for n in names:
            p = Path(root, n)
            text = p.read_bytes().decode("utf-8", "replace")
            files[str(p.relative_to(vault))] = TIME.sub("<TIME>", text)
    return files


@pytest.fixture
def pair(vault_template, tmp_path):
    return tuple(
        Path(shutil.copytree(vault_template, tmp_path / n, symlinks=True)) for n in ("ref", "pkg")
    )


@pytest.fixture
def reference_cmd(reference_script):
    return ["sh", str(reference_script)]


def same(reference_cmd, pair, *args):
    ref, pkg = pair
    want = run(reference_cmd, ref, args)
    assert run(PACKAGE, pkg, args) == want, args
    assert snapshot(pkg) == snapshot(ref), args
    return want


BY = ("--by", "agent/test")
SINGLE = [
    ("check",),
    ("stale",),
    ("stamp", *BY, "Garden/Garden_summary.md"),
    ("stamp", *BY, "Garden/Garden_summary.md", "Garden/Soil/Soil_summary.md"),
    ("stamp", "Garden/Garden_summary.md"),  # no --by: usage
    ("stamp", *BY),  # no summary: usage
    ("index",),
    ("frontmatter", "--by", "human:tester"),
    ("links",),
    ("links", "Garden/Fresh.md"),
    ("hot",),
    ("hot", "--days", "365", "--min", "1", "--recheck", "1"),
    ("drift-stamp", *BY, "Garden/Tomatoes.md"),
    ("drift-stamp", *BY, "Garden/Beans.md", "Garden/Garden_summary.md"),
    ("drift-stamp", *BY, "Garden/Tomatoes.md", "Kitchen/Session_2026-01-05.md"),  # refused
    ("drift-stamp", *BY, "Garden/Nope.md"),  # no such file
    ("drift-stamp", "Garden/Tomatoes.md"),  # no --by: usage
]


@pytest.mark.parametrize("args", SINGLE, ids=" ".join)
def test_command(reference_cmd, pair, args):
    same(reference_cmd, pair, *args)


def test_reference_sees_the_fixture(reference_cmd, pair):
    """Guards the fixture: the cases above are only worth something if these paths are hit."""
    code, out = run(reference_cmd, pair[0], ["check"])
    assert code == 1
    for expect in (
        "Garden/Beans.md: no frontmatter",
        "stale: changed Tomatoes.md",
        "stale: new Fresh.md",
        "wikilink [[Beans]]",
        "broken Brine.md",
        "log.md date headings must be YYYY-MM-DD: Jan 5",
        "Kitchen/Shopping.md: frontmatter has no type",
    ):
        assert expect in out, expect
    code, out = run(reference_cmd, pair[0], ["hot"])
    assert "Garden/Tomatoes.md" in out and "never checked: DUE" in out


def test_links_removes_an_emptied_drift_key(reference_cmd, pair):
    """A deliberate difference: when links drops a summary's last drift record, because its file
    is gone, okf_vault.sh leaves `drift_verification:` with nothing under it; the package removes
    the key. Everything else stays the same."""
    summary = "Garden/Garden_summary.md"
    same(reference_cmd, pair, "drift-stamp", *BY, "Garden/Beans.md", summary)
    for vault in pair:
        (vault / "Garden" / "Beans.md").unlink()
    ref, pkg = pair
    assert run(PACKAGE, pkg, ["links"]) == run(reference_cmd, ref, ["links"])
    want, got = snapshot(ref), snapshot(pkg)
    assert "\ndrift_verification:\n" in want[summary]
    assert "drift_verification" not in got[summary]
    want[summary] = want[summary].replace("\ndrift_verification:\n", "\n", 1)
    assert got == want


def test_index_keeps_bundle_metadata(reference_cmd, pair):
    """A deliberate difference: OKF 0.3 lets a bundle root's index.md carry a title, a description
    and a license, and a regenerated index.md keeps them. okf_vault.sh flags them and drops them.
    Everything else stays the same."""
    version = 'okf_version: "0.3"\n'
    meta = "title: Test garden\ndescription: Notes from a test garden.\nlicense: CC-BY-4.0\n"
    for vault in pair:
        root = vault / "index.md"
        root.write_text(root.read_text().replace(version, version + meta, 1))
    ref, pkg = pair
    want = run(reference_cmd, ref, ["check"])[1].splitlines()
    got = run(PACKAGE, pkg, ["check"])[1].splitlines()
    assert [line for line in want if line not in got] == [
        "index.md: index.md may only carry okf_version, and only at a bundle root",
        "index.md: out of date (run: index)",
        "%d problem(s)." % (len(want) - 1),
    ]
    assert [line for line in got if line not in want] == ["%d problem(s)." % (len(got) - 1)]
    want = run(reference_cmd, ref, ["index"])
    assert run(PACKAGE, pkg, ["index"]) == (want[0], want[1].replace("wrote index.md\n", ""))
    want, got = snapshot(ref), snapshot(pkg)
    assert meta not in want["index.md"]
    assert got.pop("index.md") == want.pop("index.md").replace(version, version + meta, 1)
    assert got == want


def test_sequence(reference_cmd, pair):
    """A night's work in order, so each command reads what the one before it wrote."""
    for args in [
        ("check",),
        ("stale",),
        ("drift-stamp", *BY, "Garden/Beans.md", "Garden/Garden_summary.md"),
        ("frontmatter", "--by", "human:tester"),
        ("links",),  # carries the Beans hash forward, in sources and in drift_verification
        ("stale",),
        ("stamp", *BY, "Garden/Garden_summary.md"),
        ("index",),
        ("check",),
        ("hot",),
        ("drift-stamp", *BY, "Garden/Tomatoes.md"),
        ("hot",),
    ]:
        same(reference_cmd, pair, *args)
    later = NOW + 3600  # after the drift check, and the same commit in both copies
    for vault in pair:
        append(vault / "Garden" / "Tomatoes.md", "\nWeek 3: picked.\n")
        git(vault, "commit", "-q", "-m", "week 3", "--", "Garden/Tomatoes.md", at=later)
    for args in [("hot",), ("hot", "--recheck", "1")]:
        same(reference_cmd, pair, *args)
    for vault in pair:  # an edit to the summary itself also counts toward the next check
        append(vault / "Garden" / "Garden_summary.md", "\n- Week 3 was picked.\n")
        git(vault, "commit", "-q", "-m", "summary", "--", "Garden/Garden_summary.md", at=later + 60)
    for args in [("hot",), ("check",)]:
        same(reference_cmd, pair, *args)
