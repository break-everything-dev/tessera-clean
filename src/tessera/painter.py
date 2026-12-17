"""Writing the commits.

Tessera talks to ``git fast-import`` instead of running ``git commit``
thousands of times, so a full year of art takes well under a second. Every
commit gets its author and committer date set to the day it should light up
(noon UTC onwards, with the +0000 zone written into the timestamp, which is
the zone GitHub uses to pick the day).

Each day gets its own small file, ``canvas/YYYY/MM-DD.txt``; every commit
that day rewrites it with that commit's line of text, so browsing the repo
mirrors the picture and ``git log -p`` shows every line. The script is
streamed to git as it's generated, so memory use stays flat however many
commits there are. The first commit also adds a README that says plainly
what the repo is.
"""

from __future__ import annotations

import calendar as _cal
import datetime as dt
import json
import os
import subprocess
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .identity import Identity
from .plan import Plan

ART_README = """# This repository is a drawing

Every commit in here was made by [Tessera](https://github.com/break-everything-dev/tessera)
with a hand-picked date, to draw a picture on a GitHub contribution graph.
None of it is real work. The text inside is {content}.

Git lets you set any date (and any author) on a commit; GitHub's graph simply
believes it. That's the whole trick, and the reason signed commits exist.

To make the picture disappear, delete this repository.
"""


class PaintError(RuntimeError):
    pass


def run_git(args: List[str], cwd: str, input: Optional[bytes] = None,
            check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=cwd, input=input, capture_output=True)
    if check and proc.returncode != 0:
        err = proc.stderr.decode(errors="replace").strip()
        raise PaintError(f"git {' '.join(args)} failed: {err}")
    return proc


def ensure_repo(path: str, branch: str) -> bool:
    """Create the art repo if needed. Returns True if it was just created."""
    p = Path(path)
    if p.exists() and not p.is_dir():
        raise PaintError(f"{path} is a file, not a folder")
    if (p / ".git").exists():
        return False
    if p.exists() and any(p.iterdir()):
        raise PaintError(f"{path} exists, isn't a git repo, and isn't empty. "
                         "Point Tessera at an empty folder or at your art repo.")
    p.mkdir(parents=True, exist_ok=True)
    run_git(["init", "-q"], str(p))
    run_git(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], str(p))
    return True


def branch_exists(path: str, branch: str) -> bool:
    return run_git(["rev-parse", "--verify", "-q", f"refs/heads/{branch}"], path,
                   check=False).returncode == 0


def is_clean(path: str) -> bool:
    out = run_git(["status", "--porcelain"], path, check=False)
    if out.returncode != 0:
        err = out.stderr.decode(errors="replace").strip()
        raise PaintError(f"{path} isn't a working git repo ({err})")
    return not out.stdout.strip()


def check_branch_name(branch: str) -> None:
    ok = subprocess.run(["git", "check-ref-format", "--branch", branch],
                        capture_output=True).returncode == 0
    if not ok or branch.startswith("-"):
        raise PaintError(f"{branch!r} isn't a valid branch name")


def existing_files(path: str, branch: str) -> set:
    if not branch_exists(path, branch):
        return set()
    out = run_git(["ls-tree", "-r", "--name-only", f"refs/heads/{branch}"], path)
    return set(out.stdout.decode().splitlines())


def _timestamps(day: dt.date, n: int) -> Iterator[int]:
    """n increasing epoch seconds spread from 06:00 to before 23:00 UTC."""
    start = _cal.timegm(day.timetuple()) + 6 * 3600
    span = min(97 * n, 61200)  # ~1.5 min apart, but never past 23:00
    for i in range(n):
        yield start + (i * span) // n


def _data(text: str) -> bytes:
    raw = text.encode("utf-8")
    return b"data %d\n" % len(raw) + raw + b"\n"


def build_stream(plan: Plan, who: Identity, lines: Iterator[str], branch: str,
                 parent: bool, taken: set, content_label: str) -> Iterator[bytes]:
    """The fast-import script for a plan, one commit at a time."""
    ref = f"refs/heads/{branch}"
    first = True
    person = f"{who.name} <{who.email}>".encode("utf-8")
    for day, n in plan.counts.items():
        path = f"canvas/{day.year}/{day:%m-%d}.txt"
        k = 2
        while path in taken:
            path = f"canvas/{day.year}/{day:%m-%d}.{k}.txt"
            k += 1
        taken.add(path)
        for i, ts in enumerate(_timestamps(day, n), 1):
            sentence = next(lines).replace("\r", " ").replace("\n", " ")
            out = bytearray()
            out += f"commit {ref}\n".encode()
            out += b"author " + person + b" %d +0000\n" % ts
            out += b"committer " + person + b" %d +0000\n" % ts
            out += _data(sentence)
            if first and parent:
                out += f"from {ref}^0\n".encode()
            if first and "README.md" not in taken:
                out += b"M 100644 inline README.md\n"
                out += _data(ART_README.format(content=content_label).rstrip("\n"))
                taken.add("README.md")
            first = False
            out += f"M 100644 inline {path}\n".encode()
            out += _data(f"{day.isoformat()}  {i}/{n}\n{sentence}")
            out += b"\n"
            yield bytes(out)
    yield b"done\n"


def paint(path: str, plan: Plan, who: Identity, lines: Iterator[str], branch: str = "main",
          content_label: str = "lorem ipsum") -> int:
    """Write the plan's commits into the repo at ``path``. Returns the commit count."""
    check_branch_name(branch)
    ensure_repo(path, branch)
    if not is_clean(path):
        raise PaintError(f"{path} has uncommitted changes; commit or stash them first")
    parent = branch_exists(path, branch)
    if run_git(["rev-parse", "-q", "--verify", "HEAD"], path, check=False).returncode != 0:
        # Nothing committed yet (e.g. a fresh clone of an empty GitHub repo):
        # point HEAD at our branch so the working tree shows the result.
        run_git(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], path)
    taken = existing_files(path, branch)
    stream = build_stream(plan, who, lines, branch, parent, taken, content_label)
    proc = subprocess.Popen(["git", "fast-import", "--quiet", "--done"], cwd=path,
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
    try:
        for chunk in stream:
            proc.stdin.write(chunk)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="replace").strip()
    proc.stderr.close()
    if proc.wait() != 0:
        raise PaintError(f"git fast-import failed: {err}")
    head = run_git(["symbolic-ref", "-q", "HEAD"], path, check=False).stdout.decode().strip()
    if head == f"refs/heads/{branch}":
        run_git(["reset", "--hard", "-q", f"refs/heads/{branch}"], path)
    save_plan(path, plan)
    return plan.total_commits


# -- remembering what was painted, for `tessera verify` ---------------------
def plan_file(path: str) -> Path:
    gitdir = run_git(["rev-parse", "--git-dir"], path).stdout.decode().strip()
    return Path(path, gitdir, "tessera", "plans.json") if not os.path.isabs(gitdir) \
        else Path(gitdir, "tessera", "plans.json")


def save_plan(path: str, plan: Plan) -> None:
    f = plan_file(path)
    f.parent.mkdir(parents=True, exist_ok=True)
    plans = json.loads(f.read_text()) if f.exists() else []
    plans.append(json.loads(plan.to_json()))
    f.write_text(json.dumps(plans, indent=2))


def load_plans(path: str) -> List[Plan]:
    f = plan_file(path)
    if not f.exists():
        return []
    return [Plan.from_json(json.dumps(p)) for p in json.loads(f.read_text())]


def remote_url(path: str, remote: str = "origin") -> Optional[str]:
    out = run_git(["remote", "get-url", remote], path, check=False)
    if out.returncode != 0:
        return None
    return out.stdout.decode().strip() or None


def push(path: str, branch: str = "main", remote: str = "origin") -> None:
    if not remote_url(path, remote):
        raise PaintError(
            f"no '{remote}' remote yet. Create an empty repo on GitHub, then run\n"
            f"  git -C {path} remote add {remote} https://github.com/YOU/REPO.git\n"
            f"  git -C {path} push -u {remote} {branch}"
        )
    proc = subprocess.run(["git", "push", "-u", remote, branch], cwd=path)
    if proc.returncode != 0:
        raise PaintError("git push failed (see above)")
