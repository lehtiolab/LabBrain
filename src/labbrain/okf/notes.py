"""Raw notes and concept types: minimal frontmatter, and which files are agent-written."""

import os

from .files import RESERVED, md_files, read, write
from .frontmatter import fm_blocks, fm_get, split_fm, with_fm, ys
from .summaries import SUMMARY_TYPE

# Concepts an agent drafts from a published paper, in a paper bundle
PAPER_TYPES = ("Paper", "Method", "Algorithm", "Finding", "Dataset", "Software", "Reference")
AGENT_TYPES = (SUMMARY_TYPE, "Agent Guide", "Session Summary") + PAPER_TYPES


def add_frontmatter(vault, rel, by, annotate):
    """Give a note a minimal OKF block without touching its body; with annotate, also
    `annotate: true`, its author's consent to metadata added by agents. True if changed. Raises
    BadHeader."""
    text = read(vault, rel)
    nl = "\r\n" if "\r\n" in text else "\n"
    fm, body = split_fm(text)
    consent = ["annotate: true"] if annotate else []
    if fm is None:
        write(
            vault,
            rel,
            with_fm(["type: Note", "generated: { by: %s }" % ys(by)] + consent, text, nl),
        )
        return True
    if fm_get(fm, "type"):
        return False
    blocks = fm_blocks(fm)
    keys = [k for k, _ in blocks]
    add = ["type: Note"]
    if "generated" not in keys:
        add.append("generated: { by: %s }" % ys(by))
    if "annotate" not in keys:  # the author's own answer stands
        add += consent
    # a type without a value would be the same key twice
    kept = [x for k, lines in blocks if k != "type" for x in lines]
    write(vault, rel, with_fm(add + kept, body, nl))
    return True


def note_type(vault, rel):
    fm, _ = split_fm(read(vault, rel))
    return fm_get(fm, "type") if fm is not None else None


def agent_files(vault):
    return [
        p
        for p in md_files(vault)
        if os.path.basename(p) not in RESERVED and note_type(vault, p) in AGENT_TYPES
    ]
