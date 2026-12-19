"""Refresh the public repository (osgeoid/postgis-crop-insurance) from this working repository.

  python tools/export_public.py --dry-run     list what would change, write nothing
  python tools/export_public.py               copy into ../postgis-crop-insurance-osgeoid (the clone of the public repo)
  python tools/export_public.py <folder>      copy into another folder

The target gets what readers and the website need, listed in FILES, DIRS, TOOLS and SCRIPTS below, and nothing else:
other files there that git would publish are deleted. Files git ignores (_nav.yml, _site/, ...) are neither copied nor
deleted, and .git is never touched. Nothing is committed.

Not exported: i18n/ (the source of the id/ chapters), the authoring tools, the data scripts no chapter names, temp/,
.claude/, CLAUDE.md, HANDOFF.md, and the note between <!-- working-repo --> and <!-- /working-repo --> at the top of the
READMEs, which only this repository shows.

Before exporting, run `git pull` in the clone. A correction made on GitHub must first be carried over here (for an id/
chapter: into i18n/id/chNN.yml, then tools/i18n.py build), or this script overwrites it.
"""
import argparse
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLONE = ROOT.parent / "postgis-crop-insurance-osgeoid"
WORKING_NOTE = re.compile(rb"<!-- working-repo -->.*?<!-- /working-repo -->\r?\n(?:\r?\n)?", re.S)

FILES = [".gitignore", "CITATION.cff", "CONTRIBUTING.id.md", "CONTRIBUTING.md", "LICENSE", "LICENSE-CONTENT.md",
         "README.id.md", "README.md", "_quarto.yml", "config.yml", "environment.yml", "index.qmd", "ledger.md",
         "tutorial.yml"]
DIRS = [".github", "assets", "checksums", "en", "id"]
TOOLS = ["check_site.py", "check_size.py", "common.py", "prepare.py", "site.py", "translations.py"]   # the site build
SCRIPTS = ["fetch_chirps_cog.py", "scrape_datanonkom.py"]                                             # named in chapters


def git_visible(repo: Path) -> set[str]:
    """Files git tracks or would add: .gitignore is respected, deleted files are left out."""
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=repo, check=True,
                         capture_output=True).stdout.decode("utf-8")
    return {f for f in out.split("\0") if f and (repo / f).is_file()}


def remove(path: Path, required: bool = True) -> bool:
    """Delete a file or an empty folder. OneDrive marks folders read-only and locks what it syncs: clear and retry."""
    for attempt in range(5):
        try:
            os.chmod(path, stat.S_IWRITE)
            path.rmdir() if path.is_dir() else path.unlink()
            return True
        except PermissionError:
            if attempt < 4:
                time.sleep(2)
            elif required:
                raise
    return False


def public_bytes(f: str) -> bytes:
    """The file as the public repository gets it: the READMEs without the working-repository note."""
    data = (ROOT / f).read_bytes()
    return WORKING_NOTE.sub(b"", data) if f in ("README.md", "README.id.md") else data


def public_files() -> set[str]:
    named = set(FILES) | {f"tools/{f}" for f in TOOLS} | {f"scripts/{f}" for f in SCRIPTS}
    visible = git_visible(ROOT)
    if missing := sorted(named - visible):
        sys.exit(f"listed in export_public.py but not in the repository: {missing}")
    files = named | {f for f in visible if f.split("/")[0] in DIRS}
    # every script or tool that a page names must be there for its readers
    for f in sorted(files):
        if f.startswith(("en/", "id/")) or f in ("README.md", "README.id.md", "CONTRIBUTING.md", "CONTRIBUTING.id.md"):
            for ref in re.findall(r"(?:scripts|tools)/\w+\.py", (ROOT / f).read_text(encoding="utf-8")):
                if ref not in files:
                    sys.exit(f"{f} names {ref}, which is not exported: add it to the lists or change the text")
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh the public repository from this one.")
    ap.add_argument("target", nargs="?", type=Path, default=CLONE)
    ap.add_argument("--dry-run", action="store_true", help="list the changes, write nothing")
    args = ap.parse_args()
    target = args.target.resolve()
    if target == ROOT:
        sys.exit("the target is this repository")
    if not (target / ".git").exists():
        sys.exit(f"{target} is not a git clone")

    files, there = public_files(), git_visible(target)
    new = sorted(files - there)
    changed = sorted(f for f in files & there if public_bytes(f) != (target / f).read_bytes())
    gone = sorted(there - files)
    for label, names in (("new", new), ("changed", changed), ("deleted", gone)):
        for f in names:
            print(f"{label:8} {f}")
    if not args.dry_run:
        for f in new + changed:
            (target / f).parent.mkdir(parents=True, exist_ok=True)
            (target / f).write_bytes(public_bytes(f))
        for f in gone:
            remove(target / f)
        folders = {p for f in gone for p in (target / f).parents if p != target and p.is_relative_to(target)}
        for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):        # deepest first
            if folder.is_dir() and not any(folder.iterdir()) and not remove(folder, required=False):
                print(f"note: OneDrive holds the empty folder {folder}; git ignores it, delete it later")
        assert git_visible(target) == files
        assert all(public_bytes(f) == (target / f).read_bytes() for f in files)
    print(f"{'would be' if args.dry_run else 'now'} {len(files)} files in {target}: {len(new)} new, {len(changed)} changed, "
          f"{len(gone)} deleted")


if __name__ == "__main__":
    main()
