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
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .gitenv import git_env, shown
from .identity import Identity
from .plan import Plan

ART_README = """# This repository is a drawing

Every commit in here was made by [Tessera](https://github.com/break-everything-dev/tessera)
with a hand-picked date, to draw a picture on a GitHub contribution graph.
None of it is real work. The text inside is {content}.

Git lets you set any date (and any author) on a commit; GitHub's graph simply
believes it. That's the whole trick, and the reason signed commits exist.

To make the picture disappear, delete this repository.

Tessera is an independent project, not affiliated with or endorsed by GitHub.
"""


class PaintError(RuntimeError):
    pass


def run_git(args: List[str], cwd: str, input: Optional[bytes] = None,
            check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=cwd, input=input, capture_output=True,
                          env=git_env())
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
    # Untracked files count too, whatever status.showUntrackedFiles says.
    out = run_git(["status", "--porcelain", "--untracked-files=normal"], path, check=False)
    if out.returncode != 0:
        err = out.stderr.decode(errors="replace").strip()
        raise PaintError(f"{path} isn't a working git repo ({err})")
    return not out.stdout.strip()


def check_branch_name(branch: str) -> None:
    ok = subprocess.run(["git", "check-ref-format", "--branch", branch],
                        capture_output=True).returncode == 0
    if not ok or branch.startswith("-"):
        raise PaintError(f"{branch!r} isn't a valid branch name")


# -- telling an art repo from any other repo ---------------------------------
_CANVAS_FILE = re.compile(r"canvas/\d{4}/\d{2}-\d{2}(\.\d+)?\.txt")
# Every commit in the repo. A stash isn't history: it's how you put changes aside.
_EVERYTHING = ["--exclude=refs/stash", "--all"]


def is_repo(path: str) -> bool:
    """Is ``path`` itself a repo (and not just a folder inside one)?"""
    return (Path(path) / ".git").exists()


def _unreadable(path: str, why: str) -> PaintError:
    return PaintError(f"couldn't read the history of {path}, so Tessera can't tell whether it "
                      f"is an art repo. Nothing was done. Git said: {why or 'nothing'}")


def total_commits(path: str) -> int:
    """Commits on all branches and tags. Raises PaintError if git can't tell."""
    if not is_repo(path):
        return 0
    out = run_git(["rev-list", "--count", *_EVERYTHING], path, check=False)
    try:
        if out.returncode == 0:
            return int(out.stdout.decode().strip())
    except ValueError:
        pass
    raise _unreadable(path, out.stderr.decode(errors="replace").strip())


def has_commits(path: str) -> bool:
    return total_commits(path) > 0


def _shallow_commits(path: str) -> set:
    """Where a shallow clone was cut off: these commits seem to add every file."""
    out = run_git(["rev-parse", "--git-path", "shallow"], path)
    f = Path(path, out.stdout.decode().strip())
    return set(f.read_text().split()) if f.exists() else set()


def is_shallow(path: str) -> bool:
    return bool(_shallow_commits(path))


def _is_ours(parents: List[str], files: List[str], cut_off: bool) -> bool:
    """Does a commit touching these files look like one Tessera made?

    Each of Tessera's commits writes exactly one canvas file. The first one
    also adds the README. Nothing else is ever touched, and nothing merged.
    """
    canvas = [f for f in files if _CANVAS_FILE.fullmatch(f)]
    if len(parents) > 1 or any(f != "README.md" for f in files if f not in canvas):
        return False
    return len(canvas) >= 1 if cut_off else len(canvas) == 1


def foreign_commit(path: str) -> Optional[str]:
    """The newest commit in the repo, on any branch or tag, that Tessera didn't make.

    Returned as 'abc1234 subject', or None if every commit is Tessera's. The
    commits themselves are checked rather than a saved list, so this also
    works for a fresh clone of an art repo. If anything about the history
    can't be read, it raises PaintError rather than guess.
    """
    total = total_commits(path)
    if not total:
        return None
    shallow = _shallow_commits(path)
    seen = 0
    commit: Optional[List[str]] = None  # [hash, parents, subject]
    files: List[str] = []

    def foreign() -> Optional[str]:
        if commit is None or _is_ours(commit[1].split(), files, commit[0] in shallow):
            return None
        return f"{commit[0][:7]} {commit[2]}"

    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(
            ["git", "-c", "core.quotePath=true", "-c", "log.showRoot=true", "log", *_EVERYTHING,
             "--no-renames", "--no-show-signature", "--no-color", "--no-ext-diff",
             "--encoding=UTF-8", "--name-only", "--format=%x00%H%x00%P%x00%s"],
            cwd=path, stdout=subprocess.PIPE, stderr=errors, env=git_env())
        try:
            for raw in proc.stdout:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("\0"):
                    if foreign():
                        return foreign()
                    commit, files = line[1:].split("\0", 2), []
                    seen += 1
                elif line:
                    files.append(line)
            if foreign():
                return foreign()
            code = proc.wait()
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()  # no need to read the rest of a long history
                proc.wait()
        errors.seek(0)
        why = errors.read().decode(errors="replace").strip()
    if code != 0 or seen != total:
        raise _unreadable(path, why or f"{total} commits, but only {seen} could be read")
    return None


def _checked_out_elsewhere(path: str, branch: str) -> Optional[str]:
    """Another worktree of this repo that has ``branch`` checked out."""
    out = run_git(["worktree", "list", "--porcelain"], path, check=False)
    here = os.path.realpath(path)
    folder = None
    for line in out.stdout.decode(errors="replace").splitlines():
        if line.startswith("worktree "):
            folder = line[len("worktree "):]
        elif line == f"branch refs/heads/{branch}" and folder \
                and os.path.normcase(os.path.realpath(folder)) != os.path.normcase(here):
            return folder
    return None


def check_target(path: str, branch: str, allow_existing: bool = False) -> None:
    """Refuse a repo that holds somebody's real work, unless told otherwise."""
    if not is_repo(path):
        return
    elsewhere = _checked_out_elsewhere(path, branch)
    if elsewhere:
        raise PaintError(f"the branch {branch} is checked out in {elsewhere}; paint there")
    if allow_existing:
        return
    foreign = foreign_commit(path)
    if foreign:
        raise PaintError(
            f"{path} isn't an art repo: it has commits Tessera didn't make "
            f"(the newest is {foreign!r}).\n"
            "Point Tessera at an empty repo or at one it painted. If you really want the "
            "drawing on top of that history, add --allow-existing."
        )


def branch_tip(path: str, branch: str) -> Optional[str]:
    out = run_git(["rev-parse", "--verify", "-q", f"refs/heads/{branch}"], path, check=False)
    return out.stdout.decode().strip() or None


def commit_count(path: str, branch: str) -> int:
    if not is_repo(path) or not branch_exists(path, branch):
        return 0
    out = run_git(["rev-list", "--count", f"refs/heads/{branch}"], path)
    return int(out.stdout.decode().strip())


def undo_commands(path: str, branch: str) -> List[str]:
    """The commands that put the repo back to how it is right now.

    Empty if the repo has no commits yet: then there is nothing to go back to.
    """
    if not has_commits(path):
        return []
    git = ["git", "-C", path]
    tip = branch_tip(path, branch)
    head = run_git(["symbolic-ref", "-q", "HEAD"], path, check=False).stdout.decode().strip()
    unborn = run_git(["rev-parse", "-q", "--verify", "HEAD"], path, check=False).returncode != 0
    if tip is None and unborn:
        # Painting will check the new branch out: empty the folder, then drop it.
        empty = run_git(["hash-object", "-t", "tree", "--stdin"], path, input=b"")
        return [shown(*git, "read-tree", "-u", "--reset", empty.stdout.decode().strip()),
                shown(*git, "update-ref", "-d", f"refs/heads/{branch}")]
    if tip is None:
        return [shown(*git, "branch", "-D", branch)]
    if head == f"refs/heads/{branch}":
        return [shown(*git, "reset", "--hard", tip)]
    return [shown(*git, "branch", "-f", branch, tip)]


def remote_tips(path: str, remote: str = "origin") -> List[str]:
    """What the branches and tags on the remote point to right now."""
    out = run_git(["ls-remote", "--heads", "--tags", remote], path)
    return [line.split()[0] for line in out.stdout.decode().splitlines() if line.strip()]


def is_known(path: str, sha: str) -> bool:
    """Is this commit on a branch or tag here (remote-tracking branches included)?"""
    out = run_git(["for-each-ref", "--count=1", f"--contains={sha}"], path, check=False)
    return out.returncode == 0 and bool(out.stdout.strip())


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
          content_label: str = "lorem ipsum", allow_existing: bool = False) -> int:
    """Write the plan's commits into the repo at ``path``. Returns the commit count."""
    check_branch_name(branch)
    ensure_repo(path, branch)
    check_target(path, branch, allow_existing)
    if not is_clean(path):
        raise PaintError(f"{path} has uncommitted changes; commit or stash them first")
    parent = branch_exists(path, branch)
    if run_git(["rev-parse", "-q", "--verify", "HEAD"], path, check=False).returncode != 0:
        # Nothing committed yet (e.g. a fresh clone of an empty GitHub repo):
        # point HEAD at our branch so the working tree shows the result.
        run_git(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], path)
    taken = existing_files(path, branch)
    for name in ("README.md", "canvas"):
        if (Path(path) / name).exists() and not any(t.split("/")[0] == name for t in taken):
            # Ignored by git, so it doesn't show up as an uncommitted change.
            raise PaintError(f"{path} already has a {name} that isn't in git; move it away first")
    before = branch_tip(path, branch)
    save_plan(path, plan, branch, before)
    stream = build_stream(plan, who, lines, branch, parent, taken, content_label)
    proc = subprocess.Popen(["git", "fast-import", "--quiet", "--done"], cwd=path,
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, env=git_env())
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
    finish_plan(path, branch_tip(path, branch))
    head = run_git(["symbolic-ref", "-q", "HEAD"], path, check=False).stdout.decode().strip()
    if head == f"refs/heads/{branch}":
        run_git(["reset", "--hard", "-q", f"refs/heads/{branch}"], path)
    return plan.total_commits


# -- remembering what was painted, for `tessera verify` ---------------------
# Each entry also keeps the branch and its tip before and after the paint, so
# a paint can be undone, and one that was undone is no longer expected.
def plan_file(path: str) -> Path:
    gitdir = run_git(["rev-parse", "--git-dir"], path).stdout.decode().strip()
    return Path(path, gitdir, "tessera", "plans.json") if not os.path.isabs(gitdir) \
        else Path(gitdir, "tessera", "plans.json")


def _read_entries(f: Path) -> List[dict]:
    return json.loads(f.read_text()) if f.exists() else []


def save_plan(path: str, plan: Plan, branch: str, before: Optional[str]) -> None:
    """Note a paint that is about to start. ``finish_plan`` completes the entry."""
    f = plan_file(path)
    f.parent.mkdir(parents=True, exist_ok=True)
    entries = _read_entries(f)
    entries.append({**json.loads(plan.to_json()),
                    "branch": branch, "before": before, "after": None})
    f.write_text(json.dumps(entries, indent=2))


def finish_plan(path: str, after: Optional[str]) -> None:
    f = plan_file(path)
    entries = _read_entries(f)
    entries[-1]["after"] = after
    f.write_text(json.dumps(entries, indent=2))


def _commits_per_day(path: str) -> Dict[str, int]:
    out = run_git(["log", *_EVERYTHING, "--no-show-signature", "--format=%ad",
                   "--date=format:%Y-%m-%d"], path, check=False)
    days: Dict[str, int] = {}
    for day in out.stdout.decode().split():
        days[day] = days.get(day, 0) + 1
    return days


def load_plans(path: str) -> List[Plan]:
    """The paints that are in the repo now, leaving out any that were undone."""
    plans = []
    per_day: Optional[Dict[str, int]] = None
    for entry in _read_entries(plan_file(path)):
        plan = Plan.from_json(json.dumps(entry))
        if "after" in entry:  # older versions didn't keep the tips
            if not entry["after"]:
                continue  # it failed half-way
            if not is_known(path, entry["after"]):
                # Undone, or rewritten since (say, by a rebase)? Its days tell.
                if per_day is None:
                    per_day = _commits_per_day(path)
                if any(per_day.get(d.isoformat(), 0) < n for d, n in plan.counts.items()):
                    continue
        plans.append(plan)
    return plans


def remote_url(path: str, remote: str = "origin") -> Optional[str]:
    out = run_git(["remote", "get-url", remote], path, check=False)
    if out.returncode != 0:
        return None
    return out.stdout.decode().strip() or None


def push(path: str, branch: str = "main", remote: str = "origin") -> None:
    if not remote_url(path, remote):
        raise PaintError(
            f"no '{remote}' remote yet. Create an empty repo on GitHub, then run\n"
            f"  {shown('git', '-C', path, 'remote', 'add', remote)} "
            "https://github.com/YOU/REPO.git\n"
            f"  {shown('git', '-C', path, 'push', '-u', remote, branch)}"
        )
    proc = subprocess.run(["git", "push", "-u", remote, branch], cwd=path, env=git_env())
    if proc.returncode != 0:
        raise PaintError(
            "git push failed (see above). The commits are still in the local folder.\n"
            "If GitHub says the push would publish a private email address (GH007), paint again "
            "in a new folder\nwith your users.noreply.github.com address: "
            "https://github.com/settings/emails shows it."
        )
