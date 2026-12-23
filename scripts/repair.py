"""Repair committed merge markers from a clean DeliveryMesh release.

Run from the extracted release with Python 3.9+ and Git. An existing working
copy is never modified. --check inspects the current repository's Git index.
"""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
MARKER = re.compile(rb"^[ \t]*(?:<{7,}|>{7,}|\|{7,}|={7,})(?:[ \t\r]|$)", re.M)
URL = re.compile(r"(?:https://github[.]com/|git@github[.]com:)[\w.-]+/[\w.-]+/?", re.ASCII)
NEEDED = ("render.yaml", "backend/Dockerfile", "scripts/start-render.sh",
          "nginx/render.conf", "frontend/package.json", "backend/app/main.py")


def run(folder, *args, capture=False):
    result = subprocess.run(
        ["git", "-C", str(folder), *args], check=True,
        stdout=subprocess.PIPE if capture else None
    )
    return result.stdout


def markers(data):
    if b"\0" in data[:8000]:
        return []
    return [data.count(b"\n", 0, m.start()) + 1 for m in MARKER.finditer(data)]


def inspect(repo):
    """Read the actual staged blobs, regardless of local line endings or ignores."""
    found = {}
    tracked = {}
    for item in run(repo, "ls-files", "--stage", "-z", capture=True).split(b"\0"):
        if not item:
            continue
        meta, raw = item.split(b"\t", 1)
        mode, oid, stage = meta.split()
        path = os.fsdecode(raw)
        if stage != b"0":
            raise ValueError("Unmerged Git index. Use repair mode from the clean ZIP.")
        if mode in (b"100644", b"100755"):
            tracked[path] = oid
    # A single Git process avoids hundreds of process launches on Windows.
    with subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for path, oid in tracked.items():
            git.stdin.write(oid + b"\n")
            git.stdin.flush()
            header = git.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise ValueError("Unreadable Git object for " + path)
            size = int(header[2])
            data = git.stdout.read(size)
            if len(data) != size or git.stdout.read(1) != b"\n":
                raise ValueError("Truncated Git object for " + path)
            lines = markers(data)
            if lines:
                found[path] = lines
        git.stdin.close()
    if git.returncode:
        raise ValueError("Git inspection failed")
    print(f"Scanned {len(tracked)} tracked files. Found {len(found)} files with merge markers.")
    for path, lines in found.items():
        print(f"  {path}  lines " + ", ".join(map(str, lines[:20])))
    return found


def validate_source():
    for rel in NEEDED:
        path = SOURCE / rel
        if not path.is_file() or markers(path.read_bytes()):
            raise ValueError("Extract the complete clean release first. Check " + rel)


def prepare(repo):
    if not all((repo / p).is_file() for p in NEEDED):
        raise ValueError("This branch does not contain DeliveryMesh at its root. Check the repository and branch.")
    found = inspect(repo)
    if not found:
        return False
    for rel in found:
        source = SOURCE / rel
        if (not source.is_file() or source.is_symlink()
                or SOURCE not in source.resolve().parents
                or repo.resolve() not in (repo / rel).resolve().parents
                or rel.startswith(".env") or "node_modules" in Path(rel).parts
                or markers(source.read_bytes())):
            raise ValueError("No safe clean replacement for " + rel + ". Nothing was pushed.")
    print("The following files will be restored in full from the release.")
    print("Any custom edits in those files remain in the previous Git commit.")
    for rel in found:
        print("  " + rel)
        shutil.copyfile(SOURCE / rel, repo / rel)
    run(repo, "--literal-pathspecs", "add", "--", *found)
    if inspect(repo):
        raise ValueError("Merge markers remain. Nothing was pushed.")
    run(repo, "diff", "--cached", "--check")
    run(repo, "diff", "--cached", "--stat")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the staged project only")
    args = parser.parse_args()
    if args.check:
        return int(bool(inspect(SOURCE)))
    validate_source()
    url = input("Paste the GitHub repository URL connected to Render: ").strip()
    if not URL.fullmatch(url):
        raise ValueError("Use https://github.com/OWNER/REPO without credentials or a branch path.")
    branch = input("Branch connected to Render [main]: ").strip() or "main"
    if branch.startswith("-") or "@{" in branch:
        raise ValueError("Invalid branch name")
    run(SOURCE, "check-ref-format", "--branch", branch)
    repo = Path(tempfile.mkdtemp(prefix="deliverymesh-repair-",dir=SOURCE.parent))
    print("Fresh copy saved in", repo)
    run(SOURCE, "clone", "--single-branch", "--branch", branch, "--", url, str(repo))
    if not prepare(repo):
        print("No changes required. Verify the commit selected in Render.")
        return 0
    print(f"Target {url}  branch {branch}")
    print(f'Inspect the staged changes with git -C "{repo}" diff --cached')
    if input("Type PUSH to commit and push the listed replacements, or Enter to stop: ").strip() != "PUSH":
        print("No remote changes. The staged repairs remain in the fresh copy.")
        return 0
    run(repo, "commit", "-m", "Restore clean DeliveryMesh files after a conflicted merge")
    run(repo, "push", "origin", "HEAD:refs/heads/" + branch)
    print("Pushed the repair. Compare this commit with the Render sync.")
    run(repo, "rev-parse", "--short", "HEAD")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError, EOFError) as exc:
        sys.exit("Stopped. " + str(exc))
