"""Reading, writing and walking the vault's files."""

import os

RESERVED = ("index.md", "log.md")

# Where labbrain draws its pictures: at the root of the wiki, and of each git repo in it, since
# --vault can name an inner bundle. Git ignores it, and labbrain never looks inside it, so a
# picture can't make a summary stale or show up in a listing.
MAPS = "_maps"

# The wiki's own config, at its root: committed, but no summary covers it and no listing shows it.
CONFIG, TOPICS = "labbrain.yaml", "topics.yaml"


# Files a summary is built from (hashed into `sources`); everything else is an attachment.
TEXT_EXT = {
    ".md",
    ".canvas",
    ".sh",
    ".nix",
    ".lock",
    ".txt",
    ".py",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
}


def read(vault, rel):
    with open(os.path.join(vault, rel), encoding="utf-8", newline="") as f:
        return f.read()


def write(vault, rel, text):
    with open(os.path.join(vault, rel), "w", encoding="utf-8", newline="") as f:
        f.write(text)


def join(*parts):
    return os.path.join(*[p for p in parts if p])


def listdir(vault, d):
    """Visible subfolders and files of d, sorted. Hidden ones aren't part of the wiki, nor a
    symlink out of it (OKF 0.3 §3.2)."""
    try:
        entries = sorted(os.listdir(os.path.join(vault, d)), key=str.lower)
    except FileNotFoundError:
        return [], []
    dirs, files, root = [], [], os.path.realpath(vault)
    for e in entries:
        full = os.path.join(vault, d, e)
        if (
            e.startswith(".")
            or (os.path.islink(full) and os.path.commonpath([root, os.path.realpath(full)]) != root)
            or (e == MAPS and is_repo_root(vault, d))
            or (not d and e in (CONFIG, TOPICS))
        ):
            continue
        (dirs if os.path.isdir(full) else files).append(e)
    return dirs, files


def walk(vault, d=""):
    """Yield (dir, subdirs, files) for every visible folder under d."""
    dirs, files = listdir(vault, d)
    yield d, dirs, files
    for e in dirs:
        yield from walk(vault, join(d, e))


def md_files(vault):
    return [join(d, f) for d, _, files in walk(vault) for f in files if f.endswith(".md")]


def text_files(vault):
    return [
        join(d, f)
        for d, _, files in walk(vault)
        for f in files
        if os.path.splitext(f)[1].lower() in TEXT_EXT
    ]


def is_repo_root(vault, d):
    return d == "" or os.path.exists(os.path.join(vault, d, ".git"))


def has_notes(vault, d):
    return any(
        f.endswith(".md") and f not in RESERVED for _, _, files in walk(vault, d) for f in files
    )
