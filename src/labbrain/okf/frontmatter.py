"""OKF frontmatter: read with PyYAML, and written back as the lines people wrote, so key order,
comments and quoting survive. PyYAML never writes it."""

import hashlib
import json
import re
from urllib.parse import quote, unquote

import yaml

STR, NULL = "tag:yaml.org,2002:str", "tag:yaml.org,2002:null"  # what YAML calls them
FM_RE = re.compile(r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.S)


def split_fm(text):
    """(frontmatter text or None, body)."""
    m = FM_RE.match(text)
    if not m:
        return None, text
    return m.group(1) or "", text[m.end() :]


class BadHeader(Exception):
    """Frontmatter whose lines can't be told apart by key, so it is never rewritten."""

    def __init__(self, problem):
        self.problem = problem
        super().__init__("frontmatter " + problem)


def yaml_error(e):
    """A YAMLError in one line. Its line number counts the opening ---."""
    mark = getattr(e, "problem_mark", None)
    problem = getattr(e, "problem", None) or str(e).splitlines()[0]
    return "isn't valid YAML: %s%s" % (problem, " (line %d)" % (mark.line + 2) if mark else "")


def loader(fm):
    """PyYAML's C loader, about 8 times faster. It crashes Python past some 20,000 nested values,
    where the Python one raises, so a header that could nest that deep gets the Python one."""
    deep = sum(map(fm.count, "[{-?")) > 5000
    return yaml.SafeLoader if deep else getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def top_level(fm):
    """[(key, its first line, its YAML node)], in order. Composed, not loaded: each value stays the
    text written, so a date or a yes is never converted. Raises BadHeader."""
    if not fm.strip():
        return []
    try:
        root = yaml.compose(fm, Loader=loader(fm))
    except yaml.YAMLError as e:
        raise BadHeader(yaml_error(e)) from e
    except RecursionError as e:
        raise BadHeader("is nested too deep") from e
    if not isinstance(root, yaml.MappingNode):
        raise BadHeader("isn't a YAML mapping")
    out = []
    for k, v in root.value:
        # Not mark.line: YAML 1.1 also counts a Unicode line separator, which split("\n") doesn't.
        line = fm.count("\n", 0, k.start_mark.index)
        if not isinstance(k, yaml.ScalarNode):
            raise BadHeader("isn't valid YAML: a key is a list or a mapping (line %d)" % (line + 2))
        if k.value in [key for key, _, _ in out]:
            raise BadHeader(
                "isn't valid YAML: found duplicate key %r (line %d)" % (k.value, line + 2)
            )
        if root.flow_style or (out and line <= out[-1][1]):
            raise BadHeader("doesn't start each key on a line of its own (line %d)" % (line + 2))
        out.append((k.value, line, v))
    return out


def yaml_problem(fm):
    """What keeps a header from being read and rewritten key by key; None if nothing does."""
    try:
        top_level(fm or "")
    except BadHeader as e:
        return e.problem


def fm_blocks(fm):
    """A header's lines, as written: [key, lines] for each key, in order. The comments above a key
    are a block of their own, with no key, so they outlive a rewrite of it. Raises BadHeader."""
    keys = top_level(fm)
    if not keys:
        return []
    lines = re.split(r"\r?\n", fm)
    blocks = [[None, lines[: keys[0][1]]]]
    for (key, start, _), end in zip(keys, [k[1] for k in keys[1:]] + [len(lines)]):
        cut = end
        while cut > start + 1 and (not lines[cut - 1].strip() or lines[cut - 1].startswith("#")):
            cut -= 1
        while cut < end and not lines[cut].strip():  # blank lines can be the end of a | text
            cut += 1
        blocks += [[key, lines[start:cut]], [None, lines[cut:end]]]
    return [b for b in blocks if b[1]]


def as_written(fm, node):
    """The lines of fm that a YAML node was read from."""
    return fm[node.start_mark.index : node.end_mark.index].strip()


def fm_values(fm):
    """{key: (its YAML node, its text as written)}. Reading never fails: in a header YAML can't
    read, each key is read on its own, and one that still can't be is the text after its colon."""
    try:
        return {k: (v, as_written(fm, v)) for k, _, v in top_level(fm or "")}
    except BadHeader:
        pass
    out = {}
    for block in re.split(r"\n(?=[A-Za-z_][\w-]*\s*:)", fm):
        try:
            found = [(k, v, as_written(block, v)) for k, _, v in top_level(block)]
        except BadHeader:
            key, colon, raw = block.split("\n")[0].partition(":")
            raw = raw.strip()
            found = [(key.strip(), yaml.ScalarNode(STR, raw), raw)] if colon else []
        for k, v, raw in found:
            out.setdefault(k, (v, raw))
    return out


def scalar(node):
    """A YAML scalar's text; None for null, the empty string, a list or a mapping."""
    if isinstance(node, yaml.ScalarNode) and node.tag != NULL:
        return node.value.strip() or None


def fm_get(fm, key):
    """A top-level key's value as text, None if it has none; a list or a mapping as written."""
    node, raw = fm_values(fm).get(key, (None, None))
    return scalar(node) if isinstance(node, yaml.ScalarNode) else raw


def fm_list(fm, key):
    """A top-level list of scalars. One scalar is a list of one, never split at commas; null and
    empty values count as none (OKF 0.3 §11.2)."""
    node, _ = fm_values(fm).get(key, (None, None))
    items = node.value if isinstance(node, yaml.SequenceNode) else [node]
    return [v for v in map(scalar, items) if v]


def fm_mappings(fm, key):
    """A top-level list of mappings, each as {key: text}, without its empty values."""
    node, _ = fm_values(fm).get(key, (None, None))
    items = node.value if isinstance(node, yaml.SequenceNode) else []
    return [
        {k.value: scalar(v) for k, v in item.value if scalar(v)}
        for item in items
        if isinstance(item, yaml.MappingNode)
    ]


def fm_sources(fm, raw=False):
    """[(path, hash)] from a summary's `sources`; an entry without both isn't labbrain's. With raw,
    each resource as written, still percent-encoded."""
    entries = fm_mappings(fm, "sources")
    return [
        (e["resource"] if raw else unquote(e["resource"]), e["hash"])
        for e in entries
        if "resource" in e and "hash" in e
    ]


# A summary's record of when scan last checked it for drift against each file it hashes or cites.
DRIFT_KEY = "drift_verification"


def fm_drift(fm, raw=False):
    """[{resource, hash, commit, at, by}] from a summary's drift_verification block; resource is a
    path, or with raw as written, still percent-encoded."""
    entries = fm_mappings(fm, DRIFT_KEY)
    if not raw:
        for e in entries:
            if "resource" in e:
                e["resource"] = unquote(e["resource"])
    return entries


def to_url(path):
    """A path as OKF 0.3 writes it (§6), with spaces and other reserved characters
    percent-encoded: every path labbrain writes, in a link or a header. unquote reads it back, and
    reads a path written before 0.3, unencoded, the same."""
    return quote(path, safe="/")


def fm_paths(fm):
    """[(key, value)]: the paths a summary records, as written: each source, each file checked for
    drift, its parent and its children."""
    out = [("sources", r) for r, _ in fm_sources(fm, raw=True) if r]
    out += [(DRIFT_KEY, e["resource"]) for e in fm_drift(fm, raw=True) if e.get("resource")]
    out += [("parent", fm_get(fm, "parent"))] if fm_get(fm, "parent") else []
    return out + [("children", c) for c in fm_list(fm, "children")]


def encoded(value):
    """True if a path is written the way to_url writes it."""
    return value == to_url(unquote(value))


def drift_lines(entries):
    """The drift_verification block: one flow mapping per file checked."""
    return ["%s:" % DRIFT_KEY] + [
        "  - { resource: %s, hash: %s, commit: %s, summary_hash: %s, at: %s, by: %s }"
        % (
            ys(to_url(e["resource"])),
            e["hash"],
            e.get("commit") or "none",
            e.get("summary_hash") or "none",
            e["at"],
            ys(e["by"]),
        )
        for e in entries
    ]


def content_hash(text):
    """What a summary says: a git-style hash of its description and body. Frontmatter bookkeeping
    (generated, sources, drift_verification) is left out, so only real edits change it."""
    fm, body = split_fm(text)
    data = ((fm_get(fm, "description") or "") + "\n" + body).encode("utf-8")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def set_fm_block(text, key, lines, after=("verified", "generated")):
    """Replace a top-level frontmatter key, or insert it after the first `after` key present.
    Raises BadHeader."""
    fm, body = split_fm(text)
    blocks = fm_blocks(fm or "")
    keys = [k for k, _ in blocks]
    anchor = None if key in keys else next((a for a in after if a in keys), None)
    out = []
    for k, ls in blocks:
        out += lines if k == key else ls
        if k == anchor:
            out += lines
    if key not in keys and anchor is None:
        out += lines
    return with_fm(out, body)


PLAIN = re.compile(r"[A-Za-z0-9_./~(-][A-Za-z0-9_ ./~@()'%:-]*")


def ys(s):
    """A YAML scalar: plain when unambiguous, otherwise double-quoted."""
    s = str(s)
    if (
        PLAIN.fullmatch(s)
        and not s.endswith((" ", ":"))
        and ": " not in s
        and s.lower() not in ("true", "false", "yes", "no", "on", "off", "null", "~")
        and not re.fullmatch(r"[\d.eE+:-]+", s)
    ):
        return s
    return json.dumps(s, ensure_ascii=False)


def with_fm(fm_lines, body, nl="\n"):
    """A file's text from its header's lines and its body. Every rewritten header comes through
    here, and one that YAML could no longer read raises BadHeader instead of being saved."""
    top_level("\n".join(fm_lines))
    return "---" + nl + nl.join(fm_lines) + nl + "---" + nl + body


def h1(body):
    m = re.search(r"^# (.+?)\s*$", body, re.M)
    return m.group(1) if m else None
