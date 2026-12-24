"""Links: where a link leads (OKF 0.3 §6), wikilinks and root-relative links to relative links,
broken links, hashes and paths carried past link-only edits."""

import os
import re
from urllib.parse import quote, unquote

from .files import join, read, text_files, walk, write
from .frontmatter import (
    DRIFT_KEY,
    BadHeader,
    content_hash,
    drift_lines,
    encoded,
    fm_drift,
    fm_get,
    fm_list,
    fm_paths,
    fm_sources,
    split_fm,
    to_url,
    with_fm,
)
from .git import git_hashes, owning_repo
from .summaries import assemble, children_lines, parent_lines, source_lines, summaries

CODE_RE = re.compile(r"(```.*?```|`[^`\n]*`)", re.S)


WIKI_RE = re.compile(r"(!?)\[\[([^\]\n]+?)\]\]")


MDLINK_RE = re.compile(r"(!?)\[((?:[^\]\n]|\\\])*)\]\(([^)\s]+)\)")


SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.I)


def in_wiki(vault, rel, path):
    """The wiki path that path, decoded and without its #fragment, leads to from file rel, the way
    OKF 0.3 reads it (§6): from the root of rel's repo if it starts with /, else from rel's folder.
    None if it leaves the wiki: such a file is never read."""
    base = owning_repo(vault, rel) if path.startswith("/") else os.path.dirname(rel)
    p = os.path.normpath(os.path.join(base or os.curdir, path.lstrip("/")))
    return None if p == os.pardir or p.startswith(os.pardir + os.sep) else p


def link_target(vault, rel, url):
    """The wiki path a markdown link in file rel leads to; None for a URL, an anchor in the same
    file, or a path out of the wiki."""
    if SCHEME.match(url) or url.startswith("#"):
        return None
    return in_wiki(vault, rel, unquote(url.partition("#")[0]))


def outside_code(text, fn):
    parts = CODE_RE.split(text)
    return "".join(p if i % 2 else fn(p) for i, p in enumerate(parts))


def name_index(vault):
    """Obsidian-style link names -> vault-relative paths."""
    idx = {}
    for d, _, files in walk(vault):
        for f in files:
            p = join(d, f)
            idx.setdefault(f, []).append(p)
            if f.endswith(".md"):
                idx.setdefault(f[:-3], []).append(p)
    return idx


def resolve(idx, name, from_dir):
    """Resolve an Obsidian link target the way Obsidian does (closest match wins)."""
    name = name.strip()
    cands = idx.get(os.path.basename(name), [])
    if "/" in name:
        cands = [c for c in cands if c.endswith(name) or c.endswith(name + ".md")]
    if not cands:
        return None
    return sorted(
        cands, key=lambda c: (os.path.dirname(c) != from_dir, not c.startswith(from_dir), len(c))
    )[0]


def href(target, from_dir, heading=None):
    url = to_url(os.path.relpath(target, from_dir or "."))
    return url + ("#" + quote(heading, safe=":,'") if heading else "")


def convert_links(vault, rel, text, idx=None):
    """Wikilinks, root-relative links and unresolvable relative links -> relative markdown links.
    A root-relative link to a file that isn't written yet keeps its target, written relative; a
    link out of the wiki is left alone.

    Returns (new_text, unresolved_names).
    """
    idx = idx or name_index(vault)
    here = os.path.dirname(rel)
    missing = []

    def wiki(m):
        bang, inner = m.groups()
        target, _, alias = inner.partition("|")
        name, _, heading = target.partition("#")
        if not name:
            return "%s[%s](#%s)" % (bang, alias or heading, quote(heading, safe=":,'"))
        path = resolve(idx, name, here)
        if not path:
            missing.append(name)
            return m.group(0)
        if bang:  # an embed's alias is its display size: ![name|300](path)
            text_ = name + ("|" + alias if alias else "")
        else:
            text_ = alias or (name + (" § " + heading if heading else ""))
        return "%s[%s](%s)" % (bang, text_, href(path, here, heading or None))

    def md(m):
        bang, label, url = m.groups()
        target = link_target(vault, rel, url)
        if target is None:
            return m.group(0)
        path, _, anchor = url.partition("#")
        rooted = path.startswith("/")
        exists = os.path.exists(os.path.join(vault, target))
        if exists and not rooted:
            return m.group(0)
        found = target if exists else resolve(idx, unquote(path).lstrip("/"), here)
        if not found:
            missing.append(unquote(path))
            if not rooted:
                return m.group(0)
            found = target  # not written yet: the same target, written relative
        return "%s[%s](%s)" % (bang, label, href(found, here) + ("#" + anchor if anchor else ""))

    return outside_code(text, lambda s: MDLINK_RE.sub(md, WIKI_RE.sub(wiki, s))), missing


def carry_hashes(vault, before, before_content=None):
    """After a link-only edit, move each summary's recorded hash to its source's new hash.

    Only where the record matched the file before the edit, so real staleness survives.
    before_content (summary -> content_hash before the edit) does the same for the summary_hash
    of its drift_verification entries, so a link fixed in the summary itself isn't an edit.
    A summary whose paths aren't percent-encoded, as written before OKF 0.3, has them rewritten.
    Returns (updated, refused): the summaries that changed, and those whose header can't be
    rewritten, each with what is wrong in it.
    """
    after = git_hashes(vault, text_files(vault))
    updated, refused = [], []

    def carried(f, h):
        return after[f] if before.get(f) == h and after.get(f, h) != h else h

    for s in summaries(vault):
        text = read(vault, s)
        fm, body = split_fm(text)
        sdir = os.path.dirname(s)
        old_c, new_c = (before_content or {}).get(s), content_hash(text)
        pairs = [(r, carried(join(sdir, r), h)) for r, h in fm_sources(fm)]
        drift = []
        for e in fm_drift(fm):
            f = os.path.normpath(join(sdir, e.get("resource", "")))
            if not os.path.exists(os.path.join(vault, f)):
                # the file was deleted or moved: drop its entry (scan checks a new path afresh)
                continue
            e2 = dict(e, hash=carried(f, e.get("hash")))
            if old_c and e.get("summary_hash") == old_c:
                e2["summary_hash"] = new_c
            drift.append(e2)
        managed = {}
        recode = not all(encoded(v) for _, v in fm_paths(fm))
        if pairs != fm_sources(fm) or (recode and pairs):
            managed["sources"] = source_lines(pairs)
        if drift != fm_drift(fm) or (
            recode and drift
        ):  # a drift check of the old version still holds after a link-only edit
            # no lines once the last record is dropped: assemble() then removes the key
            managed[DRIFT_KEY] = drift_lines(drift) if drift else []
        if recode and fm_get(fm, "parent"):
            managed["parent"] = parent_lines(unquote(fm_get(fm, "parent")))
        if recode and fm_list(fm, "children"):
            managed["children"] = children_lines([unquote(c) for c in fm_list(fm, "children")])
        if managed:
            try:
                write(vault, s, with_fm(assemble(fm, managed, body), body))
                updated.append(s)
            except BadHeader as e:
                refused.append((s, e.problem))
    return updated, refused


def link_problems(vault, rel, broken=True):
    """Wikilinks and root-relative links, and with broken=True links to a file that doesn't exist
    or out of the wiki, in a file. OKF allows root-relative links; the wiki writes them relative."""
    text = read(vault, rel)
    found = []

    def scan(s):
        for m in WIKI_RE.finditer(s):
            found.append("wikilink " + m.group(0))
        for m in MDLINK_RE.finditer(s):
            url = m.group(3)
            if url.startswith("/"):
                found.append("root-relative link " + url)
            if not broken or SCHEME.match(url) or url.startswith("#"):
                continue
            target = link_target(vault, rel, url)
            if target is None:
                found.append("outside the wiki " + url)
            elif not os.path.exists(os.path.join(vault, target)):
                found.append("broken " + url)
        return s

    outside_code(text, scan)
    return found
