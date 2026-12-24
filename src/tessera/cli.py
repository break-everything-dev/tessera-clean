"""Command line interface: tessera preview | paint | verify | gallery | wipe."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

from . import __version__, art, content, fonts, github, image, painter
from .calendar import ROLLING, Page, parse_where
from .gitenv import shown
from .grid import Grid
from .identity import IdentityError, resolve, validate
from .plan import (DEFAULT_LADDER, DEFAULT_UNIT, Plan, negative, parse_ladder, place,
                   split_for_pages, unit_for_baseline)
from .render import PALETTES, _rgb, svg, terminal

EXAMPLES = """\
examples:
  tessera preview                              the snail, on your last year
  tessera preview --text "HELLO" --where 2019  block letters on the 2019 graph
  tessera preview --image me.png --svg out.svg render a picture to an SVG file
  tessera preview --text HI --where 2020 --invert  green year, letters cut out
  tessera paint ~/art --yes --push             draw it for real and push
  tessera verify ~/art                         compare with what GitHub drew
  tessera wipe ~/art                           how to make it all go away

Tessera is an independent project, not affiliated with or endorsed by GitHub.
What you push there is subject to GitHub's own terms.
"""


class CliError(Exception):
    pass


MAX_PER_DAY = 10_000


def _int_between(lo: int, hi: int, what: str):
    def parse(text: str) -> int:
        try:
            v = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{what} must be a whole number") from None
        if not lo <= v <= hi:
            raise argparse.ArgumentTypeError(f"{what} must be between {lo} and {hi}")
        return v
    return parse


def _ladder(text: str) -> tuple:
    try:
        ladder = parse_ladder(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    if ladder[-1] > MAX_PER_DAY:
        raise argparse.ArgumentTypeError(f"ladder steps above {MAX_PER_DAY} are too many")
    return ladder


def _shade(text: str) -> str:
    if text not in ("1", "2", "3", "4", "cycle", "pulse"):
        raise argparse.ArgumentTypeError("use 1, 2, 3, 4, cycle or pulse")
    return text


def _date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("use a date like 2025-12-31") from None


def _utc_today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def _today(args) -> dt.date:
    return getattr(args, "today", None) or _utc_today()


def _note(text: str) -> None:
    print(f"note: {text}", file=sys.stderr)


def _use_color(args) -> bool:
    return (not getattr(args, "ascii", False) and sys.stdout.isatty()
            and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb")


# --------------------------------------------------------------------------
# argument groups shared by preview and paint
# --------------------------------------------------------------------------
def add_look(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--theme", choices=["dark", "light"],
                    help="which of GitHub's colour sets to draw with; pick the one that suits "
                         "your terminal (default dark)")
    sp.add_argument("--ascii", action="store_true", help="plain characters, no colour")


def settle_look(args) -> None:
    if args.ascii and args.theme is not None:
        _note("--ascii draws without colour; ignoring --theme")
    args.theme = args.theme or "dark"


# Options that only do something for one kind of drawing, and their defaults.
SOURCE_OPTIONS = {
    "font": ("--text", "big"),
    "shade": ("--text", "4"),
    "spacing": ("--text", 1),
    "width": ("--image", None),
    "cutoff": ("--image", 0.12),
}


def settle_options(args) -> None:
    """Fill in defaults, and say so when an option given has no effect.

    These options default to None in the parser, so that one the user typed
    can be told from one they didn't.
    """
    source = "--text" if args.text is not None else \
        "--image" if args.image is not None else "--art"
    for name, (needs, default) in SOURCE_OPTIONS.items():
        if getattr(args, name) is None:
            setattr(args, name, default)
        elif needs != source:
            _note(f"--{name} only works with {needs}; ignoring it")
        elif source == "--image" and image.is_text_art(args.image):
            _note(f"--{name} doesn't apply to .txt art, which is drawn as is; ignoring it")
    if args.fill is None:
        args.fill = 4
    elif not args.invert:
        _note("--fill only works with --invert; ignoring it")
    if args.offset is not None and args.align is not None:
        _note("--offset sets the exact position; ignoring --align")


def add_source(sp: argparse.ArgumentParser) -> None:
    g = sp.add_argument_group("what to draw (pick one; default: --art snail)")
    mx = g.add_mutually_exclusive_group()
    mx.add_argument("--art", metavar="NAME", help="built-in picture (see `tessera gallery`)")
    mx.add_argument("--text", metavar="TEXT",
                    help="write TEXT in block letters (if it starts with a dash: --text=-TEXT)")
    mx.add_argument("--image", metavar="FILE",
                    help="a PNG (or .txt art; other formats with Pillow). 7px tall = exact pixels")
    g.add_argument("--font", choices=list(fonts.FONTS), 
                   help="with --text: big = 5x7 (~8 letters a year, the default), "
                        "small = 3x5 (~13)")
    g.add_argument("--shade", type=_shade, metavar="1-4|cycle|pulse",
                   help="with --text: one shade for every letter (default 4, the darkest), or "
                        "cycle / pulse to vary it letter by letter")
    g.add_argument("--spacing", type=_int_between(0, 10, "--spacing"), metavar="N",
                   help="with --text: empty columns between letters, 0-10 (default 1)")
    g.add_argument("--width", type=_int_between(1, 3000, "--width"), metavar="N",
                   help="with --image: resize the picture to N columns (default: keep its "
                        "proportions)")
    g.add_argument("--invert", action="store_true",
                   help="fill the whole year with green and cut the drawing out of it")
    g.add_argument("--fill", type=_int_between(1, 4, "--fill"), metavar="1-4",
                   help="with --invert: shade of the background (default 4, the darkest)")
    g.add_argument("--cutoff", type=float, metavar="0-0.99",
                   help="with --image: how dark a pixel must be to get a square: 0 gives every "
                        "pixel one, values near 1 only the blackest (default 0.12)")


def add_where(sp: argparse.ArgumentParser) -> None:
    g = sp.add_argument_group("where on the graph")
    g.add_argument("--where", default=ROLLING, metavar="rolling|YEAR|Y1-Y2|Y1,Y2",
                   help="rolling = your profile's default last-year view (scrolls weekly); "
                        "a year stays put forever; several years spread a long message "
                        "(recent and last-year are other names for rolling)")
    g.add_argument("--align", choices=["left", "center", "right"],
                   help="where the drawing sits in the space it has (default: right on "
                        "rolling, which lasts longest; center on years)")
    g.add_argument("--offset", type=_int_between(0, 60, "--offset"), metavar="N",
                   help="leave N columns free on the left instead of using --align. Counted from "
                        "the first full week, so N=0 may not be the very edge of the graph")
    add_today(sp, g)


def add_today(sp: argparse.ArgumentParser, group=None) -> None:
    (group or sp).add_argument(
        "--today", type=_date, metavar="YYYY-MM-DD",
        help="work as if it were this date, for tests and for pictures that come out the same "
             "every time (default: today in UTC)")


def build_grids(args, pages: List[Page]) -> List[Grid]:
    if args.text is not None:
        if not args.text.strip():
            raise CliError("--text is empty")
        return fonts.render_pages(args.text, [p.width for p in pages], font=args.font,
                                  shade=args.shade, spacing=args.spacing)
    if args.image is not None:
        grid = image.load(args.image, width=args.width, cutoff=args.cutoff)
    else:
        grid = art.get(args.art if args.art is not None else art.DEFAULT_ART)
    return split_for_pages(grid, pages)


def build_placements(args):
    pages = parse_where(args.where, _today(args))
    grids = build_grids(args, pages)
    return place(pages, grids, align=args.align, offset=args.offset)


def make_plan(args, placements, unit: int) -> Plan:
    levels = negative(placements, args.fill) if args.invert else None
    return Plan(placements, unit=unit, ladder=args.ladder, levels=levels or {})


def show_pages(placements, plan_levels: Dict[dt.date, int], args, theme="dark") -> None:
    color = _use_color(args)
    for pl in placements:
        print(terminal(pl.page, plan_levels, theme=theme, color=color))
        print()


def rolling_note(placements) -> Optional[str]:
    for pl in placements:
        if pl.page.label == ROLLING and pl.grid.width:
            weeks = pl.offset + 1
            return (f"note: the rolling view moves one column left every Sunday, so this "
                    f"starts sliding off the left edge in about {weeks} week"
                    f"{'s' if weeks != 1 else ''}. Use --where YEAR for a permanent spot.")
    return None


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def cmd_preview(args) -> int:
    settle_options(args)
    if args.svg:
        for name in ("ascii", "unit", "ladder"):
            if getattr(args, name):
                _note(f"--{name} makes no difference to an SVG; ignoring it")
        args.ascii = False
    settle_look(args)
    args.unit = args.unit or DEFAULT_UNIT
    args.ladder = args.ladder or DEFAULT_LADDER
    placements = build_placements(args)
    plan = make_plan(args, placements, args.unit)
    if plan.count_for(4) > MAX_PER_DAY:
        raise CliError(f"that's {plan.count_for(4)} commits on the darkest days; keep it under "
                       f"{MAX_PER_DAY}")
    if args.svg:
        title = args.text or (os.path.basename(args.image) if args.image else
                              (args.art or art.DEFAULT_ART))
        with open(args.svg, "w", encoding="utf-8") as f:
            f.write(svg([pl.page for pl in placements], plan.levels, theme=args.theme,
                        title=title))
        print(f"wrote {args.svg}")
        return 0
    show_pages(placements, plan.levels, args, theme=args.theme)
    print(plan.summary())
    note = rolling_note(placements)
    if note:
        print(note)
    return 0


def _busiest_real_day(login: str, pages: List[Page], token: str) -> int:
    busiest = 0
    for page in pages:
        cal = github.calendar(login, page.visible_from, page.visible_to, token)
        busiest = max([busiest] + [c for c, _ in cal.values()])
    return busiest


def _check_email(args, who, found) -> None:
    """Ask GitHub if the author email is on the account, and say so on screen.

    Optional: without a token, or with --no-email-check, it doesn't happen.
    A users.noreply.github.com address needs no check.
    """
    if args.no_email_check or who.email.lower().endswith("@users.noreply.github.com"):
        return
    try:
        found = found or github.find_token()
    except github.GitHubError as e:
        print(f"skipping the email check: {e}")
        return
    if not found:
        return
    token, source = found
    print(f"asking GitHub if {who.email} is on your account (with the token from {source}; "
          "--no-email-check skips this)", flush=True)
    emails = github.account_emails(token)
    if emails is None:
        print("couldn't find out: GitHub didn't answer, or that token may not list emails. "
              "Carrying on without the check.")
    elif who.email.lower() in emails:
        print("it is, so these commits will count")
    else:
        print(f"warning: {who.email} isn't a verified email on the GitHub account behind "
              "your token, so these commits may not count. Check "
              "https://github.com/settings/emails", file=sys.stderr)


def _branch_state(repo: str, branch: str) -> str:
    n = painter.commit_count(repo, branch)
    if not n:
        return "no commits yet"
    return f"{n} commit{'s' if n != 1 else ''} already there"


def cmd_paint(args) -> int:
    settle_options(args)
    settle_look(args)
    args.ladder = args.ladder or DEFAULT_LADDER
    if args.seed is None:
        args.seed = 0
    elif args.content != "lorem":
        _note("--seed only varies the lorem ipsum; ignoring it with --content FILE")
    if args.user and not args.auto_unit:
        _note("only --auto-unit uses --user here; ignoring it")
    if args.today and args.today > _utc_today():
        raise CliError("--today can't be in the future here: paint never dates a commit "
                       "today or later")
    repo = os.path.abspath(os.path.expanduser(args.repo))
    if os.path.exists(repo) and not os.path.isdir(repo):
        raise CliError(f"{repo} is a file, not a folder")
    painter.check_branch_name(args.branch)
    painter.check_target(repo, args.branch, args.allow_existing)
    lines = content.source(args.content, args.seed)  # fails now if the file is missing
    placements = build_placements(args)
    pages = [pl.page for pl in placements]

    who = validate(resolve(args.name, args.email, repo))
    remote = painter.remote_url(repo) if os.path.isdir(os.path.join(repo, ".git")) else None
    login = args.user or github.owner_from_remote(remote)

    unit = args.unit
    found = None
    if args.auto_unit:
        found = github.find_token()
        if not found:
            raise CliError("--auto-unit needs a GitHub token: set GITHUB_TOKEN or log in "
                           "with `gh auth login`")
        if not login:
            raise CliError("--auto-unit needs to know your GitHub username: pass --user")
        print(f"asking GitHub for {login}'s contributions (with the token from {found[1]})",
              flush=True)
        busiest = _busiest_real_day(login, pages, found[0])
        unit = max(unit or 1, unit_for_baseline(busiest, args.ladder))
        print(f"your busiest real day in that range had {busiest} contributions -> unit {unit}")
    elif args.baseline is not None:
        unit = max(unit or 1, unit_for_baseline(args.baseline, args.ladder))
    if unit is None:
        unit = DEFAULT_UNIT

    plan = make_plan(args, placements, unit)
    if not plan.levels:
        raise CliError("the picture is empty; nothing to paint")
    if plan.count_for(4) > MAX_PER_DAY:
        raise CliError(f"that's {plan.count_for(4)} commits on the darkest days; keep it under "
                       f"{MAX_PER_DAY} with a smaller --unit or --ladder")

    show_pages(placements, plan.levels, args, theme=args.theme)
    print(plan.summary())
    print(f"author:  {who}\n"
          "         (in every commit, so anyone can read it if the repo is public)")
    print(f"repo:    {repo}  (branch {args.branch}, {_branch_state(repo, args.branch)})")
    undo = painter.undo_commands(repo, args.branch)
    if undo:
        print("to undo this paint later:")
        for command in undo:
            print(f"  {command}")
    note = rolling_note(placements)
    if note:
        print(note)
    if args.dry_run:
        print("dry run: nothing written")
        return 0
    _check_email(args, who, found)
    if not args.yes:
        if not sys.stdin.isatty():
            raise CliError("not a terminal, so I can't ask; re-run with --yes to go ahead")
        answer = input("paint it? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("left alone")
            return 1

    label = "lorem ipsum" if args.content == "lorem" else \
        f"lines from {os.path.basename(args.content)}"
    n = painter.paint(repo, plan, who, lines, args.branch, content_label=label,
                      allow_existing=args.allow_existing)
    print(f"painted {n} commits into {repo}")
    if args.push:
        painter.push(repo, args.branch)
        print("pushed. GitHub can take up to a day to redraw the graph; then run "
              f"`{shown('tessera', 'verify', args.repo)}`")
    elif not painter.remote_url(repo):
        print("next: create an EMPTY repo on GitHub (no README), then\n"
              f"  {shown('git', '-C', repo, 'remote', 'add', 'origin')} "
              "https://github.com/YOU/REPO.git\n"
              f"  {shown('git', '-C', repo, 'push', '-u', 'origin', args.branch)}")
    else:
        print(f"next: {shown('git', '-C', repo, 'push', '-u', 'origin', args.branch)}")
    return 0


def cmd_verify(args) -> int:
    settle_look(args)
    repo = os.path.abspath(os.path.expanduser(args.repo))
    if not os.path.isdir(os.path.join(repo, ".git")):
        raise CliError(f"{repo} isn't a git repo painted by Tessera")
    plans = painter.load_plans(repo)
    if not plans:
        raise CliError(f"no Tessera paint recorded in {repo}")
    expected: Dict[dt.date, int] = {}
    labels: List[str] = []
    for p in plans:
        for d, v in p.levels.items():
            expected[d] = max(expected.get(d, 0), v)
        for label in getattr(p, "page_labels", []):
            if label not in labels:
                labels.append(label)
    login = args.user or github.owner_from_remote(painter.remote_url(repo))
    if not login:
        raise CliError("couldn't tell your GitHub username from the remote; pass --user")
    found = github.find_token()
    if not found:
        raise CliError("verify needs a GitHub token: set GITHUB_TOKEN or `gh auth login`")
    token, source = found
    print(f"asking GitHub for {login}'s contributions (with the token from {source})\n",
          flush=True)
    today = _today(args)
    years = [label for label in labels if label != ROLLING]
    pages: List[Page] = []
    if ROLLING in labels or not labels:
        pages += parse_where(ROLLING, today)
    if years:
        pages += parse_where(",".join(years), today)

    ok = light = dark = unseen = gone = 0
    noise = 0
    checked: set = set()
    seen_counts: Dict[int, List[int]] = {1: [], 2: [], 3: [], 4: []}
    color = _use_color(args)
    for page in pages:
        cal = github.calendar(login, page.visible_from, page.visible_to, token)
        actual = {d: lv for d, (c, lv) in cal.items()}
        for d, (c, lv) in cal.items():
            if lv:
                seen_counts[lv].append(c)
            if d not in expected and c and page.is_visible(d):
                noise += 1
        print(terminal(page, actual, theme=args.theme, color=color))
        print()
        for d, want in expected.items():
            if not page.is_visible(d) or d in checked:
                continue
            checked.add(d)
            count, got = cal.get(d, (0, 0))
            if count == 0:
                unseen += 1
            elif got == want:
                ok += 1
            elif got < want:
                light += 1
            else:
                dark += 1
    gone = sum(1 for d in expected if not any(p.is_visible(d) for p in pages))
    total = ok + light + dark + unseen
    print(f"{ok}/{total} squares match"
          + (f", {light} too light" if light else "")
          + (f", {dark} too dark" if dark else "")
          + (f", {unseen} not counted yet" if unseen else ""))
    if gone:
        print(f"{gone} painted squares have scrolled out of view")
    if noise:
        print(f"{noise} other days have real activity on the same graph")
    cut = ", ".join(f"shade {lv}: {min(cs)}-{max(cs)}" for lv, cs in seen_counts.items() if cs)
    if cut:
        print(f"GitHub's shades for you right now (contributions per day): {cut}")
    if total and unseen == total:
        print("\nnone of the art is counted yet. Check that you pushed, that the branch is the "
              "repo's default branch, that the commit email is on your account, and give it "
              "up to 24 hours.")
    elif light > dark and light:
        print("\nsome art is lighter than planned: a busy real day is probably setting the "
              "scale. Wipe and repaint with --auto-unit (or a bigger --unit).")
    elif dark:
        print("\nsome art is darker than planned; a smaller --unit or a gentler --ladder "
              "such as 1,2,3,4 may fit your graph better.")
    return 0 if total and ok == total else 2


def cmd_gallery(args) -> int:
    settle_look(args)
    palette = PALETTES[args.theme]
    color = _use_color(args)
    shades = " ░▒▓█"
    for name, (desc, make) in art.GALLERY.items():
        g = make()
        print(f"{name}{' (default)' if name == art.DEFAULT_ART else ''}: {desc} "
              f"[{g.width}x7]")
        for row in g.rows:
            if color:
                line = "".join(
                    "\x1b[38;2;{};{};{}m■\x1b[0m".format(*_rgb(palette[v])) if v
                    else " " for v in row)
            else:
                line = "".join(shades[v] for v in row)
            print("  " + line.rstrip())
        print()
    for font in fonts.FONTS:
        print(f"font {font}: {fonts.charset(font)}")
    return 0


def cmd_wipe(args) -> int:
    repo = os.path.abspath(os.path.expanduser(args.repo))
    if not os.path.isdir(os.path.join(repo, ".git")):
        raise CliError(f"{repo} isn't a git repo painted by Tessera. Run this on your art "
                       "folder. If that folder is gone, delete the art repo on GitHub by hand: "
                       "its Settings page, Danger zone.")
    if not painter.has_commits(repo):
        raise CliError(f"nothing has been painted in {repo} yet, so there's nothing to wipe")
    foreign = painter.foreign_commit(repo)
    if foreign:
        raise CliError(f"{repo} isn't an art repo: it has commits Tessera didn't make (the "
                       f"newest is {foreign!r}). Deleting it would destroy more than a drawing, "
                       "so Tessera won't help with that.")
    slug = github.repo_from_remote(painter.remote_url(repo))
    print("Deleting the GitHub repo removes every square it drew; nothing else on your "
          "profile is touched. (Force-pushing a new history isn't enough: GitHub can keep "
          "counting the old commits.)")
    if not slug:
        print("I can't see a GitHub remote here. Delete the art repo from its Settings page "
              "(Danger zone), then remove this folder.")
        return 0
    if not args.delete_remote:
        print(f"\nTo delete it: https://github.com/{slug}/settings  (Danger zone)\n"
              f"or: {shown('tessera', 'wipe', args.repo, '--delete-remote')}   "
              "(uses the GitHub CLI)\n"
              f"Afterwards you can remove {repo}.")
        return 0
    if not shutil.which("gh"):
        raise CliError(f"the GitHub CLI isn't installed; use https://github.com/{slug}/settings")
    # The local folder is an art repo; make sure the one on GitHub is the same one.
    if painter.is_shallow(repo):
        raise CliError(f"{repo} is a shallow clone, so Tessera can't see everything that is in "
                       f"{slug}. Run `{shown('git', '-C', repo, 'fetch', '--unshallow')}` and try "
                       "again.")
    tips = painter.remote_tips(repo)
    if not tips:
        raise CliError(f"{slug} is empty on GitHub: this drawing was never pushed there")
    if not all(painter.is_known(repo, sha) for sha in tips):
        raise CliError(f"{slug} has commits on GitHub that aren't in {repo}, so it may not be "
                       f"just a drawing. Look at https://github.com/{slug} first. If it is your "
                       f"art repo, run `{shown('git', '-C', repo, 'fetch', '--tags', 'origin')}` "
                       "and try again.")
    print(f"handing over to `gh repo delete {slug}`; it will ask you to confirm. If it says "
          "you need the delete_repo scope, run `gh auth refresh -s delete_repo` first. That "
          "permission then stays on your GitHub CLI login; when you're done, "
          "`gh auth refresh -r delete_repo` takes it away again.", flush=True)
    code = subprocess.call(["gh", "repo", "delete", slug])
    if code == 0:
        print(f"the local copy is still in {repo}; delete that folder when you no longer need it")
    return code


# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tessera",
        description="Draw on your GitHub contribution graph with backdated commits in one "
                    "throwaway repo. Delete the repo and the drawing is gone.",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EXAMPLES)
    p.add_argument("--version", action="version", version=f"tessera {__version__}")
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    calib = argparse.ArgumentParser(add_help=False)
    cg = calib.add_argument_group("shading")
    cg.add_argument("--unit", type=_int_between(1, 1250, "--unit"), metavar="N",
                    help=f"commits per ladder step (default {DEFAULT_UNIT}). In `paint`, "
                         "--baseline and --auto-unit can raise it, never lower it")
    cg.add_argument("--ladder", type=_ladder, metavar="A,B,C,D",
                    help="how many steps each of the shades 1-4 gets (default 1,3,5,8); a day "
                         "gets steps x unit commits")

    sp = sub.add_parser("preview", parents=[calib], 
                        help="show the drawing; writes nothing unless you add --svg",
                        formatter_class=argparse.RawDescriptionHelpFormatter)
    add_source(sp)
    add_where(sp)
    add_look(sp)
    sp.add_argument("--svg", metavar="FILE",
                    help="write an SVG picture to FILE instead of drawing in the terminal; "
                         "replaces FILE if it exists")
    sp.set_defaults(func=cmd_preview)

    sp = sub.add_parser("paint", parents=[calib], help="make the commits in an art repo")
    sp.add_argument("repo", help="folder for the art repo (created if missing)")
    add_source(sp)
    add_where(sp)
    ig = sp.add_argument_group("who the commits belong to (must be you)")
    ig.add_argument("--name", help="the author name, public in every commit you push "
                                    "(default: git config user.name)")
    ig.add_argument("--email", 
                    help="the author email, public in every commit you push. It must be on your "
                         "account; the users.noreply.github.com address GitHub gives you works "
                         "and keeps your own address private (default: git config user.email)")
    ig.add_argument("--user", metavar="LOGIN", help="your GitHub username, for --auto-unit "
                                                    "(default: from the remote URL)")
    sg = sp.add_argument_group("more shading")
    sg = sg.add_mutually_exclusive_group()
    sg.add_argument("--baseline", type=_int_between(0, 100_000, "--baseline"), metavar="N",
                    help="how many contributions your busiest real day has; picks a unit big "
                         "enough that real activity stays the palest shade")
    sg.add_argument("--auto-unit", action="store_true",
                    help="like --baseline, but looks your busiest real day up on GitHub (needs "
                         "a token)")
    og = sp.add_argument_group("output")
    og.add_argument("--content", default="lorem", metavar="lorem|FILE",
                    help="text inside the commits: lorem ipsum (the default), or the lines of a "
                         "text file. The file's name goes into the art repo's README")
    og.add_argument("--seed", type=int, metavar="N",
                    help="any whole number; each gives different lorem ipsum (default 0)")
    og.add_argument("--branch", default="main", metavar="NAME",
                    help="branch to paint on (default main); squares only count on the repo's "
                         "default branch")
    og.add_argument("--allow-existing", action="store_true",
                    help="paint even if the repo has commits Tessera didn't make "
                         "(normally refused, to protect real projects)")
    og.add_argument("--push", action="store_true", 
                    help="run `git push -u origin BRANCH` when done")
    og.add_argument("--yes", "-y", action="store_true", help="don't ask before painting")
    og.add_argument("--dry-run", action="store_true", help="show the plan, then stop: writes nothing, and stays "
                                                             "offline unless --auto-unit is given")
    og.add_argument("--no-email-check", action="store_true",
                    help="don't ask GitHub whether the email is on your account (it only "
                         "asks if it finds a token, and never with --dry-run)")
    add_look(og)
    sp.set_defaults(func=cmd_paint)

    sp = sub.add_parser("verify", help="compare the art with what GitHub actually shows")
    sp.add_argument("repo", nargs="?", default=".", help="the art repo (default: here)")
    sp.add_argument("--user", metavar="LOGIN", help="GitHub username (default: from remote)")
    add_look(sp)
    add_today(sp)
    sp.set_defaults(func=cmd_verify)

    sp = sub.add_parser("gallery", help="list built-in art and fonts")
    add_look(sp)
    sp.set_defaults(func=cmd_gallery)

    sp = sub.add_parser("wipe", help="how to remove the drawing (delete the repo)")
    sp.add_argument("repo", nargs="?", default=".", help="the art repo (default: here)")
    sp.add_argument("--delete-remote", action="store_true",
                    help="delete the GitHub repo now with the GitHub CLI (asks first)")
    sp.set_defaults(func=cmd_wipe)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:  # e.g. Windows code pages that have no "■"
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (CliError, IdentityError, ValueError, painter.PaintError, github.GitHubError,
            image.ImageError) as e:
        print(f"tessera: {e}", file=sys.stderr)
        return 1
    except OSError as e:  # missing files, folders where files should be, permissions
        where = f": {e.filename}" if getattr(e, "filename", None) else ""
        print(f"tessera: {e.strerror or e}{where}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped", file=sys.stderr)
        return 130
    except BrokenPipeError:  # e.g. piped into `head`
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
