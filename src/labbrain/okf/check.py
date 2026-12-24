"""check: everything at once."""

import os
import re

import yaml
from yaml.constructor import ConstructorError, SafeConstructor

from .files import is_repo_root, join, md_files, read
from .frontmatter import fm_drift, fm_get, fm_values, split_fm, yaml_error, yaml_problem
from .index import build_indexes, index_targets
from .links import link_problems
from .notes import agent_files
from .summaries import staleness, summaries

# What a bundle root's index.md may carry: OKF 0.3's bundle metadata (§8.1), and no other key.
BUNDLE_KEYS = ("okf_version", "title", "description", "license")


class UniqueKeys(SafeConstructor):
    """What safe_load makes of a value, refusing a key given twice in one mapping (OKF 0.3 §4)."""

    def construct_mapping(self, node, deep=False):
        seen = []  # a list, since a key can be a list too
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise ConstructorError(
                    None, None, "found duplicate key %r" % key, key_node.start_mark
                )
            seen.append(key)
        return super().construct_mapping(node, deep)


def value_problems(fm):
    """The values other YAML tools can't load, in a header whose keys can all be read: a date that
    doesn't exist, or a key given twice inside a value."""
    out = []
    for key, (node, raw) in fm_values(fm).items():
        try:
            UniqueKeys().construct_document(node)
        except yaml.YAMLError as e:
            out.append(yaml_error(e))
        except Exception as e:  # a bad value makes PyYAML raise anything, from ValueError on
            raw = " ".join(raw.split())[:80]
            out.append("has a value YAML tools can't load: %s: %s (%s)" % (key, raw, e))
    return out


def check(vault):
    problems = []
    for p in md_files(vault):
        base = os.path.basename(p)
        fm, body = split_fm(read(vault, p))
        if fm is not None and base != "log.md":
            unreadable = yaml_problem(fm)
            for msg in [unreadable] if unreadable else value_problems(fm):
                problems.append((p, "frontmatter " + msg))
        if base == "index.md":
            extra = [k for k in fm_values(fm) if k not in BUNDLE_KEYS]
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
    for rel in build_indexes(vault, dry=True)[0]:
        problems.append((rel, "out of date (run: index)"))
    # Every note uses markdown links. Broken ones are only checked in agent-written files: a raw
    # note may link a note that isn't written yet (OKF allows it).
    agent = set(agent_files(vault) + [join(d, "index.md") for d in index_targets(vault)])
    for p in md_files(vault):
        if os.path.basename(p) != "log.md" and (p in agent or os.path.basename(p) != "index.md"):
            for msg in link_problems(vault, p, broken=p in agent):
                problems.append((p, msg + (" (run: links)" if msg.startswith("wikilink") else "")))
    return problems
