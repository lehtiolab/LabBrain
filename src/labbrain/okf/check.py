"""check: everything at once."""

import os
import re

import yaml

from .files import is_repo_root, join, md_files, read
from .frontmatter import fm_blocks, fm_drift, fm_get, split_fm
from .index import build_indexes, index_targets
from .links import link_problems
from .notes import agent_files
from .summaries import staleness, summaries

# What a bundle root's index.md may carry: OKF 0.3's bundle metadata (§8.1), and no other key.
BUNDLE_KEYS = ("okf_version", "title", "description", "license")


class UniqueKeys(yaml.SafeLoader):
    """safe_load that refuses a key given twice in one mapping (OKF 0.3 §4)."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if isinstance(key, (str, int, float, bool)) and key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, "found duplicate key %r" % key, key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def yaml_problem(fm):
    """What keeps a frontmatter block from being one YAML mapping without repeated keys; None if
    nothing does. Read only: PyYAML never writes frontmatter."""
    try:
        data = yaml.load(fm, Loader=UniqueKeys)  # a SafeLoader: safe_load, plus the key check
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = " (line %d)" % (mark.line + 2) if mark else ""  # + 1 for the opening ---
        return "isn't valid YAML: %s%s" % (getattr(e, "problem", None) or e, line)
    return None if isinstance(data, dict) else "isn't a YAML mapping"


def check(vault):
    problems = []
    for p in md_files(vault):
        base = os.path.basename(p)
        fm, body = split_fm(read(vault, p))
        bad_yaml = fm and fm.strip() and base != "log.md" and yaml_problem(fm)
        if bad_yaml:
            problems.append((p, "frontmatter " + bad_yaml))
        if base == "index.md":
            extra = [k for k, _ in fm_blocks(fm or "") if k and k not in BUNDLE_KEYS]
            if fm is not None and not is_repo_root(vault, os.path.dirname(p)):
                problems.append((p, "index.md may carry frontmatter only at a bundle root"))
            elif extra:
                problems.append(
                    (
                        p,
                        "index.md may only carry okf_version, title, description and license: "
                        + ", ".join(extra),
                    )
                )
        elif base == "log.md":
            if fm is not None:
                problems.append((p, "log.md may not carry frontmatter"))
            bad = [
                h
                for h in re.findall(r"^## (.+)$", body, re.M)
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", h.strip())
            ]
            if bad:
                problems.append((p, "log.md date headings must be YYYY-MM-DD: " + ", ".join(bad)))
        elif fm is None:
            problems.append((p, "no frontmatter (run: frontmatter)"))
        elif not fm_get(fm, "type"):
            problems.append((p, "frontmatter has no type (run: frontmatter)"))
    for s in summaries(vault):
        for kind, detail in staleness(vault, s):
            problems.append((s, "stale: %s %s" % (kind, detail)))
        here = os.path.dirname(s)
        for e in fm_drift(split_fm(read(vault, s))[0]):
            if not os.path.exists(os.path.join(vault, here, e.get("resource", ""))):
                problems.append(
                    (
                        s,
                        "drift_verification names a missing file: %s (run: links)"
                        % e.get("resource"),
                    )
                )
    for rel in build_indexes(vault, dry=True):
        problems.append((rel, "out of date (run: index)"))
    # Every note uses markdown links. Broken ones are only checked in agent-written files: a raw
    # note may link a note that isn't written yet (OKF allows it).
    agent = set(agent_files(vault) + [join(d, "index.md") for d in index_targets(vault)])
    for p in md_files(vault):
        if os.path.basename(p) != "log.md" and (p in agent or os.path.basename(p) != "index.md"):
            for msg in link_problems(vault, p, broken=p in agent):
                problems.append((p, msg + (" (run: links)" if msg.startswith("wikilink") else "")))
    return problems
