"""Tests for Tessera. Run with: python -m unittest discover -s tests"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from tessera import art, cli, content, fonts, github, image, painter  # noqa: E402
from tessera.calendar import parse_where, rolling_page, year_page  # noqa: E402
from tessera.grid import HEIGHT, Grid, hconcat  # noqa: E402
from tessera.identity import Identity, IdentityError, validate  # noqa: E402
from tessera.plan import Plan, place, split_for_pages, unit_for_baseline  # noqa: E402

TODAY = dt.date(2026, 6, 19)  # a Friday
ARTIST = Identity("Ada Artist", "ada@tessera-tests.invalid")


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class GridTests(unittest.TestCase):
    def test_from_strings_and_back(self):
        g = Grid.from_strings(["1234", "#..#"])
        self.assertEqual(g.width, 4)
        self.assertEqual(g.rows[0], [1, 2, 3, 4])
        self.assertEqual(g.rows[1], [4, 0, 0, 4])
        self.assertEqual(g.rows[6], [0, 0, 0, 0])

    def test_rejects_tall_art_and_bad_levels(self):
        with self.assertRaises(ValueError):
            Grid.from_strings(["#"] * 8)
        with self.assertRaises(ValueError):
            Grid([[5]] * HEIGHT)
        with self.assertRaises(ValueError):
            Grid.from_strings(["x"])

    def test_hconcat_and_trim(self):
        a = Grid.from_strings(["#"])
        b = Grid.from_strings(["..#.."])
        g = hconcat([a, b], gap=2)
        self.assertEqual(g.width, 1 + 2 + 5)
        self.assertEqual(g.trimmed().width, 6)


class FontTests(unittest.TestCase):
    def test_glyph_shapes(self):
        for name, glyphs in fonts.FONTS.items():
            tall = 7 if name == "big" else 5
            for ch, rows in glyphs.items():
                self.assertEqual(len(rows), tall, f"{name} {ch!r} height")
                self.assertEqual(len({len(r) for r in rows}), 1, f"{name} {ch!r} ragged")
                self.assertTrue(set("".join(rows)) <= {".", "#"}, f"{name} {ch!r} chars")

    def test_fonts_cover_letters_and_digits(self):
        for font in fonts.FONTS:
            for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !?.":
                fonts.glyph(ch, font)

    def test_lowercase_maps_to_capitals(self):
        self.assertEqual(fonts.render("hi").rows, fonts.render("HI").rows)

    def test_width_matches_render(self):
        for text in ("HELLO", "GIT LIES", "A1!"):
            for font in fonts.FONTS:
                self.assertEqual(fonts.text_width(text, font), fonts.render(text, font).width)

    def test_unknown_character(self):
        with self.assertRaises(fonts.UnsupportedCharacter):
            fonts.render("snow ☃")

    def test_small_font_sits_in_the_middle(self):
        g = fonts.render("H", "small")
        self.assertEqual(g.rows[0], [0, 0, 0])
        self.assertEqual(g.rows[6], [0, 0, 0])
        self.assertEqual(g.rows[1], [4, 0, 4])

    def test_pages_keep_words_whole(self):
        pages = fonts.render_pages("HELLO WORLD", [40, 40])
        self.assertEqual(pages[0].width, fonts.text_width("HELLO"))
        self.assertEqual(pages[1].width, fonts.text_width("WORLD"))

    def test_pages_break_words_when_they_must(self):
        pages = fonts.render_pages("ABCDEFGHIJ", [30, 30, 30], font="big")
        total = sum(p.width for p in pages)
        self.assertGreater(total, 0)
        self.assertTrue(all(p.width <= 30 for p in pages))

    def test_pages_too_long(self):
        with self.assertRaises(ValueError) as ctx:
            fonts.render_pages("THIS WILL NEVER FIT IN ONE YEAR", [51])
        self.assertIn("--font small", str(ctx.exception))

    def test_cycle_shading_continues_across_pages(self):
        a, b = fonts.render_pages("AA BB", [11, 11], shade="cycle")
        levels_a = sorted({v for _, _, v in a.cells()})
        levels_b = sorted({v for _, _, v in b.cells()})
        self.assertEqual(levels_a, [2, 3])
        self.assertEqual(levels_b, [2, 4])  # A=2 A=3 | B=4 B=2


class ArtTests(unittest.TestCase):
    def test_every_builtin_fits_a_year(self):
        for name in art.GALLERY:
            g = art.get(name)
            self.assertGreater(g.count(), 0, name)
            self.assertLessEqual(g.width, 51, f"{name} is too wide for some years")

    def test_default_is_snail(self):
        self.assertEqual(art.DEFAULT_ART, "snail")

    def test_unknown_art(self):
        with self.assertRaises(ValueError):
            art.get("nope")

    def test_gliders_really_glide(self):
        # Generation 4 of a glider is generation 0 moved one down and one right.
        g = art.gliders()
        frame0 = {(x, y) for x, y, _ in g.slice(0, 5).cells()}
        frame4 = {(x, y) for x, y, _ in g.slice(24, 29).cells()}
        self.assertEqual({(x + 1, y + 1) for x, y in frame0}, frame4)


class CalendarTests(unittest.TestCase):
    def test_rolling_page(self):
        page = rolling_page(TODAY)
        self.assertEqual(page.ncols, 53)
        self.assertEqual(page.first_sunday.weekday(), 6)
        cols = page.usable
        self.assertEqual(cols, list(range(cols[0], cols[-1] + 1)), "usable columns contiguous")
        for c in cols:
            for r in range(7):
                d = page.date_of(c, r)
                self.assertTrue(TODAY - dt.timedelta(days=364) <= d <= TODAY)
        # The current week isn't over yet on a Friday.
        self.assertNotIn(52, cols)

    def test_today_is_never_painted(self):
        # Saturday: this week ends today, so it still isn't paintable.
        sat = dt.date(2026, 6, 20)
        self.assertNotIn(52, rolling_page(sat).usable)
        # Sunday: last week is complete and in the past, so it is.
        sun = dt.date(2026, 6, 21)
        page = rolling_page(sun)
        self.assertIn(51, page.usable)
        self.assertEqual(page.date_of(51, 6), sat)
        for today in (sat, sun, TODAY, dt.date(2026, 1, 3)):
            for page in parse_where("rolling", today) + [year_page(today.year, today)]:
                for c in page.usable:
                    self.assertLess(page.date_of(c, 6), today)

    def test_year_pages(self):
        y2023 = year_page(2023, TODAY)  # starts on a Sunday
        self.assertEqual(y2023.first_sunday, dt.date(2023, 1, 1))
        self.assertEqual(y2023.width, 52)
        y2024 = year_page(2024, TODAY)  # starts on a Monday
        self.assertEqual(y2024.width, 51)
        for page in (y2023, y2024):
            for c in page.usable:
                self.assertEqual(page.date_of(c, 0).year, page.date_of(c, 6).year)

    def test_current_year_stops_today(self):
        page = year_page(2026, TODAY)
        last = page.usable[-1]
        self.assertLessEqual(page.date_of(last, 6), TODAY)

    def test_parse_where(self):
        self.assertEqual([p.label for p in parse_where("2014-2016", TODAY)],
                         ["2014", "2015", "2016"])
        self.assertEqual([p.label for p in parse_where("2018,2014", TODAY)], ["2014", "2018"])
        self.assertEqual(parse_where("rolling", TODAY)[0].label, "rolling")
        with self.assertRaises(ValueError):
            parse_where("2031", TODAY)


class PlanTests(unittest.TestCase):
    def test_counts_follow_the_ladder(self):
        pages = parse_where("2019", TODAY)
        grid = art.calibration()
        plan = Plan(place(pages, [grid]), unit=3)
        counts = set(plan.counts.values())
        self.assertEqual(counts, {3, 9, 15, 24})

    def test_unit_for_baseline(self):
        self.assertEqual(unit_for_baseline(0), 1)
        self.assertEqual(unit_for_baseline(2), 1)
        self.assertEqual(unit_for_baseline(9), 5)

    def test_alignment(self):
        pages = parse_where("2019", TODAY)
        g = Grid.from_strings(["#"])
        left = place(pages, [g], align="left")[0]
        right = place(pages, [g], align="right")[0]
        self.assertEqual(left.offset, 0)
        self.assertEqual(right.offset, pages[0].width - 1)
        with self.assertRaises(ValueError):
            place(pages, [g], offset=999)

    def test_split_across_years(self):
        pages = parse_where("2014-2015", TODAY)
        wide = Grid.blank(80)
        parts = split_for_pages(wide, pages)
        self.assertEqual(sum(p.width for p in parts), 80)
        with self.assertRaises(ValueError):
            split_for_pages(Grid.blank(500), pages)

    def test_every_painted_day_is_visible(self):
        for where in ("rolling", "2024", "2015-2016"):
            pages = parse_where(where, TODAY)
            grids = split_for_pages(art.snail(), pages)
            plan = Plan(place(pages, grids))
            for d in plan.levels:
                self.assertTrue(any(p.is_visible(d) for p in pages), f"{where}: {d}")

    def test_round_trip(self):
        pages = parse_where("2019", TODAY)
        plan = Plan(place(pages, [art.hearts()]), unit=4)
        again = Plan.from_json(plan.to_json())
        self.assertEqual(again.levels, plan.levels)
        self.assertEqual(again.unit, 4)


class ImageTests(unittest.TestCase):
    def write_png(self, w, h, pixels):
        f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        f.write(image.encode_png(w, h, pixels))
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_png_round_trip(self):
        px = [(x * 40 % 256, y * 30 % 256, 100, 255) for y in range(5) for x in range(6)]
        w, h, back = image.decode_png(image.encode_png(6, 5, px))
        self.assertEqual((w, h), (6, 5))
        self.assertEqual(back, px)

    def test_seven_pixel_tall_png_is_exact(self):
        shades = [(255, 255, 255, 255), (200, 200, 200, 255), (130, 130, 130, 255),
                  (70, 70, 70, 255), (0, 0, 0, 255)]
        px = [shades[x % 5] for y in range(7) for x in range(10)]
        g = image.load(self.write_png(10, 7, px))
        self.assertEqual(g.width, 10)
        self.assertEqual(g.rows[3], [0, 1, 2, 3, 4] * 2)

    def test_tall_image_is_shrunk(self):
        px = [(0, 0, 0, 255)] * (70 * 140)
        g = image.load(self.write_png(140, 70, px))
        self.assertEqual(g.width, 14)
        self.assertEqual({v for row in g.rows for v in row}, {4})

    def test_transparent_is_empty_and_invert(self):
        px = [(0, 0, 0, 0)] * 7 + [(255, 255, 255, 255)] * 7
        name = self.write_png(1, 14, px)
        g = image.load(name)
        self.assertEqual({v for row in g.rows for v in row}, {0})
        inv = image.load(name, invert=True)
        self.assertEqual([row[0] for row in inv.rows][-1], 4)
        self.assertEqual([row[0] for row in inv.rows][0], 0)

    def test_palette_png_matches_pillow(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        im = Image.new("P", (9, 7))
        im.putpalette([0, 0, 0, 255, 255, 255, 120, 120, 120] + [0] * 759)
        for x in range(9):
            for y in range(7):
                im.putpixel((x, y), (x + y) % 3)
        f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        f.close()
        self.addCleanup(os.unlink, f.name)
        im.save(f.name)
        with open(f.name, "rb") as fh:
            w, h, ours = image.decode_png(fh.read())
        with Image.open(f.name) as im2:
            rgba = im2.convert("RGBA")
            get = getattr(rgba, "get_flattened_data", None) or rgba.getdata
            theirs = [tuple(p) for p in get()]
        self.assertEqual(ours, theirs)

    def test_text_art_file(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        f.write("1234\n#..#\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        g = image.load(f.name)
        self.assertEqual(g.rows[0], [1, 2, 3, 4])


class IdentityTests(unittest.TestCase):
    def test_refuses_assistants_and_bots(self):
        for who in (Identity("Claude", "noreply@anthropic.com"),
                    Identity("Someone", "someone@anthropic.com"),
                    Identity("claude[bot]", "bot-one@tessera-tests.invalid"),
                    Identity("github-actions[bot]", "bot-two@tessera-tests.invalid")):
            with self.assertRaises(IdentityError):
                validate(who)

    def test_accepts_people(self):
        validate(ARTIST)
        validate(Identity("Claude Monet", "monet@tessera-tests.invalid"))
        validate(Identity("Me", "1234+me@users.noreply.github.com"))

    def test_rejects_unlinkable_emails(self):
        for email in ("me@localhost", "me@laptop.local", "nope", "me@example.com"):
            with self.assertRaises(IdentityError):
                validate(Identity("Me", email))


class ContentTests(unittest.TestCase):
    def test_lorem_is_reproducible(self):
        a = content.lorem(3)
        b = content.lorem(3)
        self.assertEqual([next(a) for _ in range(20)], [next(b) for _ in range(20)])
        self.assertTrue(next(content.lorem()).startswith("Lorem ipsum"))

    def test_file_lines_cycle(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        f.write("one\n\ntwo\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        src = content.source(f.name)
        self.assertEqual([next(src) for _ in range(5)], ["one", "two", "one", "two", "one"])


class PainterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "art")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True,
                              check=True).stdout

    def paint(self, grid, where="2019", unit=1):
        pages = parse_where(where, TODAY)
        plan = Plan(place(pages, split_for_pages(grid, pages)), unit=unit)
        n = painter.paint(self.repo, plan, ARTIST, content.lorem())
        return plan, n

    def test_commit_dates_and_authors(self):
        plan, n = self.paint(art.hearts(), unit=1)
        log = self.git("log", "--format=%an|%ae|%cn|%ce|%ad", "--date=format:%Y-%m-%d %z")
        lines = log.strip().splitlines()
        self.assertEqual(len(lines), n)
        per_day = {}
        for line in lines:
            an, ae, cn, ce, ad = line.split("|")
            self.assertEqual((an, ae, cn, ce), (ARTIST.name, ARTIST.email,
                                               ARTIST.name, ARTIST.email))
            day, zone = ad.split()
            self.assertEqual(zone, "+0000")
            per_day[day] = per_day.get(day, 0) + 1
        expected = {d.isoformat(): c for d, c in plan.counts.items()}
        self.assertEqual(per_day, expected)

    def test_working_tree_and_readme(self):
        self.paint(art.calibration(), unit=1)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "README.md")))
        self.assertEqual(self.git("status", "--porcelain"), "")
        files = self.git("ls-files").split()
        self.assertTrue(any(f.startswith("canvas/2019/") for f in files))

    def test_second_paint_layers_on_top(self):
        _, n1 = self.paint(fonts.render("HI"), where="2019")
        _, n2 = self.paint(fonts.render("HI"), where="2018")
        count = int(self.git("rev-list", "--count", "HEAD").strip())
        self.assertEqual(count, n1 + n2)
        self.assertEqual(len(painter.load_plans(self.repo)), 2)

    def test_same_days_twice_get_separate_files(self):
        self.paint(fonts.render("I"), where="2019")
        self.paint(fonts.render("I"), where="2019")
        files = self.git("ls-files").split()
        self.assertTrue(any(f.endswith(".2.txt") for f in files))

    def test_refuses_dirty_repo(self):
        self.paint(fonts.render("I"))
        with open(os.path.join(self.repo, "README.md"), "a") as f:
            f.write("edit")
        with self.assertRaises(painter.PaintError):
            self.paint(fonts.render("I"))

    def test_refuses_non_empty_folder(self):
        os.makedirs(self.repo)
        open(os.path.join(self.repo, "keep.txt"), "w").close()
        with self.assertRaises(painter.PaintError):
            self.paint(fonts.render("I"))

    def test_empty_clone_gets_our_branch(self):
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/master"], cwd=self.repo,
                       check=True)
        self.paint(fonts.render("I"))
        self.assertEqual(self.git("symbolic-ref", "HEAD").strip(), "refs/heads/main")
        self.assertEqual(self.git("status", "--porcelain"), "")


class ArtRepoTests(unittest.TestCase):
    """paint and wipe must leave repos alone that hold somebody's real work."""

    IDENT = ["--name", ARTIST.name, "--email", ARTIST.email, "--no-email-check"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "art")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=Ada", "-c", f"user.email={ARTIST.email}",
                               "-c", "commit.gpgsign=false", "-c", "gc.auto=0",
                               "-c", "maintenance.auto=false", *args], cwd=cwd or self.repo,
                              capture_output=True, text=True, check=True).stdout.strip()

    def real_project(self, path=None, branch="main"):
        path = path or self.repo
        os.makedirs(path)
        self.git("init", "-q", cwd=path)
        self.git("symbolic-ref", "HEAD", f"refs/heads/{branch}", cwd=path)
        with open(os.path.join(path, "app.py"), "w") as f:
            f.write("print('real work')\n")
        self.git("add", "app.py", cwd=path)
        self.git("commit", "-q", "-m", "Real work", cwd=path)
        return self.git("rev-parse", "HEAD", cwd=path)

    def cli_paint(self, *extra, text="I", where="2019"):
        return run_cli("paint", self.repo, "--yes", "--ascii", "--unit", "1", "--text", text,
                       "--where", where, *self.IDENT, "--today", TODAY.isoformat(), *extra)

    def test_paint_refuses_a_real_project(self):
        tip = self.real_project()
        for extra in ([], ["--dry-run"]):
            code, out, err = self.cli_paint(*extra)
            self.assertEqual(code, 1)
            self.assertIn("isn't an art repo", err)
            self.assertIn("Real work", err)
            self.assertIn("--allow-existing", err)
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_paint_refuses_when_the_real_work_is_on_another_branch(self):
        self.real_project(branch="develop")
        code, _, err = self.cli_paint()
        self.assertEqual(code, 1)
        self.assertIn("isn't an art repo", err)
        self.assertEqual(self.git("branch", "--format=%(refname:short)"), "develop")

    def test_library_paint_refuses_too(self):
        self.real_project()
        pages = parse_where("2019", TODAY)
        plan = Plan(place(pages, [fonts.render("I")]), unit=1)
        with self.assertRaises(painter.PaintError):
            painter.paint(self.repo, plan, ARTIST, content.lorem())

    def test_real_work_on_top_of_art_is_noticed(self):
        self.assertEqual(self.cli_paint()[0], 0)
        with open(os.path.join(self.repo, "notes.txt"), "w") as f:
            f.write("mine\n")
        self.git("add", "notes.txt")
        self.git("commit", "-q", "-m", "My notes")
        code, _, err = self.cli_paint(where="2018")
        self.assertEqual(code, 1)
        self.assertIn("My notes", err)

    def test_override_paints_and_the_undo_command_works(self):
        tip = self.real_project()
        code, out, err = self.cli_paint("--allow-existing")
        self.assertEqual(code, 0, err)
        self.assertIn("1 commit already there", out)
        self.assertIn(f"reset --hard {tip}", out)
        self.assertNotEqual(self.git("rev-parse", "HEAD"), tip)
        self.git("reset", "--hard", tip)
        self.assertEqual(os.listdir(self.repo).count("canvas"), 0)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(painter.load_plans(self.repo), [], "an undone paint isn't expected")

    def test_undo_command_for_a_new_branch(self):
        self.real_project(branch="develop")
        undo = painter.undo_commands(self.repo, "main")
        self.assertEqual(len(undo), 1)
        self.assertIn("branch -D main", undo[0])
        self.assertEqual(painter.undo_commands(os.path.join(self.tmp.name, "new"), "main"), [])

    def test_undoing_one_paint_keeps_the_others(self):
        self.assertEqual(self.cli_paint(where="2018")[0], 0)
        tip = self.git("rev-parse", "HEAD")
        code, out, _ = self.cli_paint(where="2019")
        self.assertEqual(code, 0)
        self.assertIn(f"reset --hard {tip}", out)
        self.assertEqual(len(painter.load_plans(self.repo)), 2)
        self.git("reset", "--hard", tip)
        plans = painter.load_plans(self.repo)
        self.assertEqual([p.page_labels for p in plans], [["2018"]])

    def test_records_written_without_tips_still_count(self):
        self.assertEqual(self.cli_paint()[0], 0)
        f = painter.plan_file(self.repo)
        entries = json.loads(f.read_text())
        for e in entries:
            for key in ("branch", "before", "after"):
                del e[key]
        f.write_text(json.dumps(entries))
        self.assertEqual(len(painter.load_plans(self.repo)), 1)
        self.assertEqual(self.cli_paint(where="2018")[0], 0)

    def test_an_unreadable_history_is_refused(self):
        self.real_project()
        self.git("remote", "add", "origin", "https://github.com/ada/app.git")
        with open(os.path.join(self.repo, ".git", "refs", "heads", "broken"), "w"):
            pass
        code, _, err = self.cli_paint()
        self.assertEqual(code, 1)
        self.assertIn("couldn't read the history", err)
        with mock.patch("subprocess.call") as call:
            self.assertEqual(run_cli("wipe", self.repo, "--delete-remote")[0], 1)
        call.assert_not_called()

    def test_git_settings_cannot_fool_the_check(self):
        tip = self.real_project()
        for key, value in (("diff.orderFile", "missing"), ("log.showRoot", "false"),
                           ("i18n.logOutputEncoding", "UTF-16"), ("log.showSignature", "true"),
                           ("color.ui", "always")):
            self.git("config", key, value)
            code, _, err = self.cli_paint()
            self.assertEqual(code, 1, key)
            self.assertTrue("isn't an art repo" in err or "couldn't read" in err, (key, err))
            self.git("config", "--unset", key)
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)

    def test_git_settings_do_not_get_in_the_way_of_art(self):
        self.assertEqual(self.cli_paint()[0], 0)
        for key, value in (("log.showRoot", "false"), ("log.showSignature", "true"),
                           ("i18n.logOutputEncoding", "UTF-16"), ("color.ui", "always")):
            self.git("config", key, value)
            self.assertIsNone(painter.foreign_commit(self.repo), key)
            self.git("config", "--unset", key)

    def test_merges_are_not_ours(self):
        self.assertEqual(self.cli_paint()[0], 0)
        base = self.git("rev-list", "--max-parents=0", "HEAD")
        self.git("checkout", "-q", "-b", "side", base)
        self.assertEqual(self.cli_paint("--branch", "side", where="2018")[0], 0)
        self.git("merge", "-q", "--no-edit", "main")
        self.assertIn("Merge", painter.foreign_commit(self.repo))

    def test_a_stash_is_not_real_work(self):
        self.assertEqual(self.cli_paint()[0], 0)
        with open(os.path.join(self.repo, "README.md"), "a") as f:
            f.write("edit\n")
        self.git("stash")
        self.assertEqual(self.cli_paint(where="2018")[0], 0)

    def test_a_shallow_clone_can_be_painted_but_not_wiped(self):
        self.assertEqual(self.cli_paint()[0], 0)
        clone = os.path.join(self.tmp.name, "clone")
        self.git("clone", "-q", "--depth", "3", "file://" + self.repo.replace(os.sep, "/"), clone)
        self.repo = clone
        code, _, err = self.cli_paint(where="2018")
        self.assertEqual(code, 0, err)
        self.git("remote", "set-url", "origin", "https://github.com/ada/art.git")
        code, _, err, call = self.wipe_remote([self.git("rev-parse", "HEAD")])
        self.assertEqual(code, 1)
        self.assertIn("--unshallow", err)
        call.assert_not_called()

    def test_undo_when_nothing_was_checked_out(self):
        self.assertEqual(self.cli_paint()[0], 0)
        other = os.path.join(self.tmp.name, "other")
        os.makedirs(other)
        self.git("init", "-q", cwd=other)
        self.git("symbolic-ref", "HEAD", "refs/heads/main", cwd=other)
        self.git("fetch", "-q", self.repo, "main:refs/remotes/origin/art", cwd=other)
        self.repo = other
        undo = painter.undo_commands(self.repo, "main")
        self.assertEqual(self.cli_paint(where="2018")[0], 0)
        self.assertEqual(len(painter.load_plans(self.repo)), 1)
        self.assertEqual(len(undo), 2)
        for command in undo:
            if os.name != "nt":
                subprocess.run(command, shell=True, check=True, capture_output=True)
        if os.name != "nt":
            self.assertEqual(os.listdir(self.repo), [".git"])
            self.assertIsNone(painter.branch_tip(self.repo, "main"))
            self.assertEqual(painter.load_plans(self.repo), [])

    @unittest.skipIf(os.name == "nt", "POSIX quoting")
    def test_undo_command_survives_odd_names(self):
        self.repo = os.path.join(self.tmp.name, "my $HOME `art` \"x\" it's")
        self.assertEqual(self.cli_paint(where="2018")[0], 0)
        tip = self.git("rev-parse", "HEAD")
        undo = painter.undo_commands(self.repo, "main")
        self.assertEqual(self.cli_paint()[0], 0)
        subprocess.run(undo[0], shell=True, check=True, capture_output=True)
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)

    def test_a_rewritten_paint_is_still_expected(self):
        self.assertEqual(self.cli_paint()[0], 0)
        self.git("commit", "-q", "--amend", "-m", "Another message")  # same day, new id
        self.assertEqual(len(painter.load_plans(self.repo)), 1)
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(painter.load_plans(self.repo), [], "its last day lost a commit")

    def test_a_branch_open_in_another_worktree_is_left_alone(self):
        self.assertEqual(self.cli_paint()[0], 0)
        self.git("checkout", "-q", "-b", "other")
        self.git("worktree", "add", "-q", os.path.join(self.tmp.name, "wt"), "main")
        code, _, err = self.cli_paint(where="2018")
        self.assertEqual(code, 1)
        self.assertIn("checked out in", err)

    def test_files_git_ignores_are_not_overwritten(self):
        os.makedirs(self.repo)
        self.git("init", "-q")
        readme = os.path.join(self.repo, "README.md")
        with open(readme, "w") as f:
            f.write("not saved anywhere else\n")
        self.git("config", "status.showUntrackedFiles", "no")
        self.assertEqual(self.cli_paint()[0], 1)
        with open(os.path.join(self.repo, ".git", "info", "exclude"), "a") as f:
            f.write("README.md\n")
        code, _, err = self.cli_paint()
        self.assertEqual(code, 1)
        self.assertIn("isn't in git", err)
        with open(readme) as f:
            self.assertEqual(f.read(), "not saved anywhere else\n")

    def test_git_variables_from_a_hook_are_ignored(self):
        project = os.path.join(self.tmp.name, "project")
        tip = self.real_project(project)
        with mock.patch.dict(os.environ, {"GIT_DIR": os.path.join(project, ".git"),
                                          "GIT_WORK_TREE": project}):
            code, _, err = self.cli_paint()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=project), tip)
        self.assertTrue(os.path.isdir(os.path.join(self.repo, "canvas")))

    def test_a_fresh_clone_of_an_art_repo_can_be_painted(self):
        self.assertEqual(self.cli_paint()[0], 0)
        clone = os.path.join(self.tmp.name, "clone")
        self.git("clone", "-q", self.repo, clone)
        self.repo = clone
        code, _, err = self.cli_paint(where="2018")
        self.assertEqual(code, 0, err)

    def test_folder_inside_a_real_project_is_a_new_repo(self):
        parent = os.path.join(self.tmp.name, "project")
        tip = self.real_project(parent)
        self.repo = os.path.join(parent, "art")
        os.makedirs(self.repo)
        code, out, err = self.cli_paint()
        self.assertEqual(code, 0, err)
        self.assertIn("no commits yet", out)
        self.assertNotIn("to undo", out)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=parent), tip)

    def test_wipe_gives_no_advice_for_other_repos(self):
        self.real_project()
        self.git("remote", "add", "origin", "https://github.com/ada/app.git")
        with mock.patch("subprocess.call") as call:
            for extra in ([], ["--delete-remote"]):
                code, out, err = run_cli("wipe", self.repo, *extra)
                self.assertEqual(code, 1)
                self.assertNotIn("ada/app", out + err)
                self.assertNotIn("removes every square", out)
                self.assertIn("isn't an art repo", err)
        call.assert_not_called()

    def test_wipe_needs_something_painted(self):
        code, _, err = run_cli("wipe", self.tmp.name)
        self.assertEqual(code, 1)
        self.assertIn("isn't a git repo painted by Tessera", err)
        os.makedirs(self.repo)
        self.git("init", "-q")
        code, _, err = run_cli("wipe", self.repo)
        self.assertEqual(code, 1)
        self.assertIn("nothing has been painted", err)

    def wipe_remote(self, heads):
        with mock.patch("shutil.which", return_value="gh"), \
                mock.patch.object(painter, "remote_tips", return_value=heads), \
                mock.patch("subprocess.call", return_value=0) as call:
            code, out, err = run_cli("wipe", self.repo, "--delete-remote")
        return code, out, err, call

    def test_wipe_hands_over_an_art_repo(self):
        self.assertEqual(self.cli_paint()[0], 0)
        self.git("remote", "add", "origin", "https://github.com/ada/art.git")
        code, out, _ = run_cli("wipe", self.repo)
        self.assertEqual(code, 0)
        self.assertIn("https://github.com/ada/art/settings", out)
        code, out, err, call = self.wipe_remote([self.git("rev-parse", "HEAD")])
        self.assertEqual(code, 0, err)
        self.assertIn(f"the local copy is still in {self.repo}", out)
        self.assertIn("gh auth refresh -r delete_repo", out)
        call.assert_called_once_with(["gh", "repo", "delete", "ada/art"])

    def test_wipe_stops_if_github_holds_something_else(self):
        self.assertEqual(self.cli_paint()[0], 0)
        self.git("remote", "add", "origin", "https://github.com/ada/app.git")
        for heads, message in ((["1" * 40], "aren't in"), ([], "never pushed")):
            code, _, err, call = self.wipe_remote(heads)
            self.assertEqual(code, 1)
            self.assertIn(message, err)
            call.assert_not_called()

    def test_remote_tips_reads_the_remote(self):
        self.assertEqual(self.cli_paint()[0], 0)
        clone = os.path.join(self.tmp.name, "clone")
        self.git("clone", "-q", self.repo, clone)
        self.assertEqual(painter.remote_tips(clone), [self.git("rev-parse", "HEAD")])


class GitHubTests(unittest.TestCase):
    def test_remote_parsing(self):
        for url in ("https://github.com/ada/art.git", "git@github.com:ada/art.git",
                    "https://github.com/ada/art", "ssh://git@github.com/ada/art.git"):
            self.assertEqual(github.owner_from_remote(url), "ada", url)
            self.assertEqual(github.repo_from_remote(url), "ada/art", url)
        for url in ("ssh://git@ssh.github.com:443/ada/art.git", "ada@github.com:ada/art",
                    "https://token@github.com/ada/art.git/"):
            self.assertEqual(github.repo_from_remote(url), "ada/art", url)
        for url in ("https://gitlab.com/ada/art", "https://notgithub.com/ada/art", None, "",
                    "/backup/github.com/ada/art.git", "https://evil.example/github.com/ada/art"):
            self.assertIsNone(github.owner_from_remote(url), url)
            self.assertIsNone(github.repo_from_remote(url), url)

    def test_calendar_parsing(self):
        fake = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {
            "weeks": [{"contributionDays": [
                {"date": "2019-01-06", "contributionCount": 0, "contributionLevel": "NONE"},
                {"date": "2019-01-07", "contributionCount": 8,
                 "contributionLevel": "FOURTH_QUARTILE"},
            ]}]}}}}}
        with mock.patch.object(github, "_request", return_value=fake):
            cal = github.calendar("ada", dt.date(2019, 1, 1), dt.date(2019, 12, 31), "t")
        self.assertEqual(cal[dt.date(2019, 1, 7)], (8, 4))


class InvertTests(unittest.TestCase):
    def setUp(self):
        self.pages = parse_where("2026", TODAY)
        self.placements = place(self.pages, [fonts.render("HI")])

    def test_fills_every_paintable_day_and_cuts_the_text_out(self):
        from tessera.plan import negative
        levels = negative(self.placements, fill=4)
        page = self.pages[0]
        letters = {d for d, _ in self.placements[0].cells()}
        day = dt.date(2026, 1, 1)
        while day.year == 2026:
            if day >= TODAY:
                self.assertNotIn(day, levels, "never paints today or later")
            elif day in letters:
                self.assertNotIn(day, levels, "letters are cut out")
            else:
                self.assertEqual(levels.get(day), 4, day)
            day += dt.timedelta(days=1)
        self.assertTrue(page.is_paintable(dt.date(2026, 1, 1)))

    def test_paler_letters_leave_a_ghost(self):
        from tessera.plan import negative
        placements = place(self.pages, [fonts.render("HI", shade="3")])
        levels = negative(placements, fill=4)
        letter_days = [d for d, _ in placements[0].cells()]
        self.assertTrue(all(levels[d] == 1 for d in letter_days))

    def test_cli_invert(self):
        code, out, err = run_cli("preview", "--text", "HI", "--where", "2025", "--invert",
                                 "--fill", "3", "--ascii", "--today", TODAY.isoformat())
        self.assertEqual(code, 0, err)
        self.assertIn("shade 3", out)


class RegressionTests(unittest.TestCase):
    """Bugs found in review; each must stay fixed."""

    def test_text_is_never_silently_dropped(self):
        with self.assertRaises(ValueError):
            fonts.render_pages("ABCDEFGHI J", [51])
        code, _, err = run_cli("preview", "--text", "ABCDEFGHI J", "--where", "2019",
                               "--today", TODAY.isoformat())
        self.assertEqual(code, 1)
        self.assertIn("tessera:", err)
        # Trailing spaces alone are fine.
        self.assertEqual(fonts.render_pages("HI   ", [51])[0].width, fonts.text_width("HI"))

    def test_network_failures_are_clean(self):
        import http.client
        for exc in (TimeoutError("timed out"), ConnectionResetError("reset"),
                    http.client.RemoteDisconnected("gone"), OSError("ssl")):
            with mock.patch("urllib.request.urlopen", side_effect=exc):
                with self.assertRaises(github.GitHubError):
                    github.calendar("ada", dt.date(2019, 1, 1), dt.date(2019, 2, 1), "t")
                self.assertIsNone(github.account_emails("t"))

    def test_odd_replies_are_clean(self):
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        for body in (b"<html>proxy</html>", b"[]", b'{"data": {"user": {"x": 1}}}'):
            with mock.patch("urllib.request.urlopen", return_value=Resp(body)):
                with self.assertRaises(github.GitHubError):
                    github.calendar("ada", dt.date(2019, 1, 1), dt.date(2019, 2, 1), "t")
        with mock.patch("urllib.request.urlopen", return_value=Resp(b'{"a": 1}')):
            self.assertIsNone(github.account_emails("t"))

    def test_missing_content_file_fails_before_anything_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "art")
            code, _, err = run_cli("paint", repo, "--yes", "--text", "I", "--where", "2019",
                                   "--content", os.path.join(d, "nope.txt"),
                                   "--name", ARTIST.name, "--email", ARTIST.email,
                                   "--no-email-check", "--today", TODAY.isoformat())
            self.assertEqual(code, 1)
            self.assertIn("no such file", err)
            self.assertFalse(os.path.exists(repo))

    def test_file_system_mistakes_are_clean(self):
        with tempfile.TemporaryDirectory() as d:
            afile = os.path.join(d, "afile")
            open(afile, "w").close()
            t = ["--today", TODAY.isoformat()]
            ident = ["--name", ARTIST.name, "--email", ARTIST.email, "--no-email-check", "--yes"]
            for argv in (["preview", "--image", d] + t,
                         ["preview", "--svg", d] + t,
                         ["preview", "--svg", os.path.join(d, "no", "x.svg")] + t,
                         ["preview", "--image", afile] + t,
                         ["preview", "--image", "examples/smile.png", "--cutoff", "1.0"] + t,
                         ["verify", os.path.join(d, "missing")],
                         ["verify", afile],
                         ["paint", afile] + ident + t):
                code, _, err = run_cli(*argv)
                self.assertEqual(code, 1, argv)
                self.assertTrue(err.startswith("tessera:"), (argv, err))

    def test_bad_numbers_are_rejected_by_the_parser(self):
        for argv in (["preview", "--unit", "-3"], ["preview", "--unit", "0"],
                     ["preview", "--ladder", "1,2"], ["preview", "--shade", "abc"],
                     ["preview", "--spacing", "-20"]):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                cli.main(argv)
            self.assertNotIn("Traceback", err.getvalue())

    def test_where_errors_are_readable(self):
        with self.assertRaises(ValueError) as ctx:
            parse_where("abc", TODAY)
        self.assertIn("2014-2016", str(ctx.exception))

    def test_bad_branch_names(self):
        for bad in ("-x", "a..b", "with space"):
            with self.assertRaises(painter.PaintError):
                painter.check_branch_name(bad)
        painter.check_branch_name("main")

    def test_big_days_stream_and_stay_in_their_day(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "art")
            pages = parse_where("2019", TODAY)
            plan = Plan(place(pages, [Grid.from_strings(["#"])]), unit=250)  # 2000 commits
            painter.paint(repo, plan, ARTIST, content.lorem())
            days = subprocess.run(["git", "log", "--format=%ad", "--date=format:%Y-%m-%d"],
                                  cwd=repo, capture_output=True, text=True).stdout.split()
            self.assertEqual(len(days), 2000)
            self.assertEqual(set(days), {next(iter(plan.levels)).isoformat()})


class IdentityRegressionTests(unittest.TestCase):
    def test_people_called_claude_are_fine(self):
        validate(Identity("Claude", "claude@tessera-tests.invalid"))
        validate(Identity("Claude", "1234+claude@users.noreply.github.com"))

    def test_more_bots_refused(self):
        for who in (Identity("Ada", "209825114+claude[bot]@users.noreply.github.com"),
                    Identity("renovate[bot]", "2+renovate[bot]@users.noreply.github.com"),
                    Identity("Claude", "noreply@claude.ai"),
                    Identity("  ", "me@tessera-tests.invalid")):
            with self.assertRaises(IdentityError, msg=str(who)):
                validate(who)

    def test_outside_a_repo_only_global_config_is_read(self):
        from tessera import identity
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(["git", "init", "-q"], cwd=work, check=True)
            subprocess.run(["git", "config", "user.name", "Work Person"], cwd=work, check=True)
            old = os.getcwd()
            os.chdir(work)
            try:
                self.assertNotEqual(identity.git_config("user.name"), "Work Person")
                self.assertEqual(identity.git_config("user.name", cwd=work), "Work Person")
            finally:
                os.chdir(old)

    def test_sixteen_bit_transparency_uses_all_sixteen_bits(self):
        import struct
        import zlib
        raw = b"\x00" + struct.pack(">HH", 0x1234, 0x1299)
        ihdr = struct.pack(">IIBBBBB", 2, 1, 16, 0, 0, 0, 0)

        def chunk(kind, body):
            return (struct.pack(">I", len(body)) + kind + body
                    + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

        png = (image.PNG_SIGNATURE + chunk(b"IHDR", ihdr)
               + chunk(b"tRNS", struct.pack(">H", 0x1234))
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        _, _, px = image.decode_png(png)
        self.assertEqual(px[0][3], 0)
        self.assertEqual(px[1][3], 255)

    def test_damaged_png_is_a_clean_error(self):
        with self.assertRaises(image.ImageError):
            image.decode_png(image.PNG_SIGNATURE + b"\x00\x00\x00\x0dIHDR\x00\x01")


class NetworkTests(unittest.TestCase):
    """paint contacts GitHub only when it has to, and says so when it does."""

    def paint(self, *extra, email=ARTIST.email, emails=None, env=None):
        self.requests = []

        def request(url, token, body=None, timeout=30):
            self.requests.append(url)
            if isinstance(emails, Exception):
                raise emails
            return [{"email": e, "verified": True} for e in emails or []]

        env = {"GITHUB_TOKEN": "secret-token"} if env is None else env
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, env), \
                mock.patch.object(github, "_request", side_effect=request):
            return run_cli("paint", os.path.join(d, "art"), "--ascii", "--text", "I",
                           "--where", "2019", "--unit", "1", "--name", ARTIST.name,
                           "--email", email, "--today", TODAY.isoformat(), *extra)

    def test_dry_run_stays_offline(self):
        with mock.patch.object(github, "find_token", side_effect=AssertionError("looked")):
            code, out, err = self.paint("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.requests, [])
        self.assertNotIn("asking GitHub", out)

    def test_the_check_is_announced_without_the_token(self):
        code, out, err = self.paint("--yes", emails=[ARTIST.email])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.requests, ["https://api.github.com/user/emails"])
        self.assertIn("asking GitHub", out)
        self.assertIn("GITHUB_TOKEN", out)
        self.assertIn("--no-email-check", out)
        self.assertNotIn("secret-token", out + err)
        self.assertLess(out.index("squares from"), out.index("asking GitHub"), "plan first")

    def test_an_unknown_email_is_a_warning(self):
        code, _, err = self.paint("--yes", emails=["someone@tessera-tests.invalid"])
        self.assertEqual(code, 0)
        self.assertIn("isn't a verified email", err)

    def test_a_failed_check_says_so_and_carries_on(self):
        code, out, _ = self.paint("--yes", emails=github.GitHubError("down"))
        self.assertEqual(code, 0)
        self.assertIn("couldn't find out", out)

    def test_ways_to_skip_the_check(self):
        for extra, email in ((["--no-email-check"], ARTIST.email),
                             ([], "1234+ada@users.noreply.github.com")):
            code, out, err = self.paint("--yes", *extra, email=email)
            self.assertEqual(code, 0, err)
            self.assertEqual(self.requests, [])
            self.assertNotIn("asking GitHub", out)

    def test_a_broken_token_is_never_shown(self):
        env = {"GITHUB_TOKEN": "secret-token\nmore"}
        code, out, err = self.paint("--yes", env=env)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.requests, [])
        self.assertIn("skipping the email check", out)
        self.assertNotIn("secret-token", out + err)
        code, out, err = self.paint("--yes", "--auto-unit", "--user", "ada", env=env)
        self.assertEqual(code, 1)
        self.assertNotIn("secret-token", out + err)

    def test_token_sources(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "a", "GH_TOKEN": "b"}):
            self.assertEqual(github.find_token(), ("a", "GITHUB_TOKEN"))
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": " ", "GH_TOKEN": "b"}):
            self.assertEqual(github.find_token(), ("b", "GH_TOKEN"))
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "GH_TOKEN": ""}):
            done = subprocess.CompletedProcess([], 0, "c\n", "")
            with mock.patch("subprocess.run", return_value=done):
                self.assertEqual(github.find_token(), ("c", "the GitHub CLI"))
            with mock.patch("subprocess.run", side_effect=FileNotFoundError):
                self.assertIsNone(github.find_token())


class OptionTests(unittest.TestCase):
    """Every option explains itself, and none is silently ignored."""

    ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    IDENT = ["--name", ARTIST.name, "--email", ARTIST.email, "--no-email-check"]

    def commands(self):
        parser = cli.build_parser()
        return next(a for a in parser._actions if hasattr(a, "choices") and a.choices).choices

    def test_every_option_has_help(self):
        for name, sp in self.commands().items():
            for a in sp._actions:
                label = f"{name} {'/'.join(a.option_strings) or a.dest}"
                self.assertTrue(a.help, f"{label} has no help text")
                self.assertNotEqual(a.help, "==SUPPRESS==", f"{label} is hidden")

    def test_the_option_list_is_complete(self):
        import re
        with open(os.path.join(self.ROOT, "docs", "options.md"), encoding="utf-8") as f:
            listed = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", f.read()))
        real = {s for sp in self.commands().values() for a in sp._actions
                for s in a.option_strings if s.startswith("--")} | {"--version"}
        self.assertEqual(listed, real)

    def preview(self, *argv):
        code, out, err = run_cli("preview", "--ascii", "--where", "2019",
                                 "--today", TODAY.isoformat(), *argv)
        self.assertEqual(code, 0, err)
        return out, err

    def test_options_without_effect_are_mentioned(self):
        smile = os.path.join(self.ROOT, "examples", "smile.png")
        rocket = os.path.join(self.ROOT, "examples", "rocket.txt")
        for argv, word in ((["--font", "small"], "--font"),
                           (["--image", smile, "--shade", "2"], "--shade"),
                           (["--art", "hearts", "--spacing", "2"], "--spacing"),
                           (["--text", "HI", "--width", "9"], "--width"),
                           (["--text", "HI", "--cutoff", "0.5"], "--cutoff"),
                           (["--image", rocket, "--width", "9"], ".txt art"),
                           (["--fill", "2"], "--fill"),
                           (["--text", "HI", "--align", "left", "--offset", "3"], "--align"),
                           (["--theme", "light"], "--theme")):
            _, err = self.preview(*argv)
            self.assertTrue(err.startswith("note: "), argv)
            self.assertIn(word, err)

    def test_svg_and_theme_notes(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.svg")
            _, err = self.preview("--svg", f, "--theme", "light", "--unit", "3")
            self.assertIn("--ascii", err)
            self.assertIn("--unit", err)
            self.assertNotIn("--theme", err)
            with open(f, encoding="utf-8") as fh:
                self.assertIn("#216e39", fh.read(), "the light theme is used")
        self.assertIn("--theme", run_cli("gallery", "--ascii", "--theme", "light")[2])

    def test_options_with_effect_are_not(self):
        smile = os.path.join(self.ROOT, "examples", "smile.png")
        for argv in ([], ["--text", "HI", "--font", "small", "--shade", "2", "--spacing", "2"],
                     ["--image", smile, "--width", "9", "--cutoff", "0.5"],
                     ["--invert", "--fill", "2"], ["--text", "HI", "--offset", "3"]):
            self.assertEqual(self.preview(*argv)[1], "", argv)

    def plan(self, *argv):
        with tempfile.TemporaryDirectory() as d:
            return run_cli("paint", os.path.join(d, "art"), "--dry-run", "--ascii", "--text", "I",
                           "--where", "2019", *self.IDENT, *argv)

    def test_paint_mentions_them_too(self):
        with tempfile.TemporaryDirectory() as d:
            book = os.path.join(d, "book.txt")
            with open(book, "w") as f:
                f.write("a line\n")
            code, _, err = self.plan("--content", book, "--seed", "3", "--user", "ada")
        self.assertEqual(code, 0, err)
        self.assertIn("--seed", err)
        self.assertIn("--user", err)

    def test_unit_is_the_minimum(self):
        for argv, unit in ((["--unit", "3"], 3), (["--baseline", "9"], 5),
                           (["--baseline", "9", "--unit", "3"], 5),
                           (["--baseline", "9", "--unit", "7"], 7),
                           (["--baseline", "1"], 1), ([], 2)):
            code, out, err = self.plan(*argv)
            self.assertEqual(code, 0, err)
            self.assertIn(f"days x {8 * unit})", out, argv)

    def test_baseline_and_auto_unit_exclude_each_other(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()) as err:
            cli.main(["paint", "art", "--baseline", "9", "--auto-unit"])
        self.assertIn("not allowed with", err.getvalue())

    def test_paint_refuses_a_future_today(self):
        future = dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=2)
        code, _, err = self.plan("--today", future.isoformat())
        self.assertEqual(code, 1)
        self.assertIn("can't be in the future", err)

    def test_bad_today_is_readable(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()) as err:
            cli.main(["preview", "--today", "soon"])
        self.assertIn("2025-12-31", err.getvalue())

    def test_themes_differ_on_every_command(self):
        with mock.patch.object(cli, "_use_color", return_value=True):
            for argv in (["preview", "--where", "2019"], ["gallery"]):
                dark, light = (run_cli(*argv, "--theme", t)[1] for t in ("dark", "light"))
                self.assertEqual(dark, run_cli(*argv)[1])
                self.assertNotEqual(dark, light)
            self.assertNotEqual(self.plan("--theme", "light"), self.plan("--theme", "dark"))


class PublicDetailsTests(unittest.TestCase):
    """People should know what a painted repo shows about them."""

    def test_the_plan_says_the_author_is_public(self):
        with tempfile.TemporaryDirectory() as d:
            _, out, _ = run_cli("paint", os.path.join(d, "art"), "--dry-run", "--ascii",
                                "--text", "I", "--where", "2019", "--name", ARTIST.name,
                                "--email", ARTIST.email)
        self.assertIn(str(ARTIST), out)
        self.assertIn("anyone can read it", out)

    def test_the_art_readme_says_it_is_not_from_github(self):
        self.assertIn("not affiliated with or endorsed by GitHub", painter.ART_README)
        self.assertIn("not affiliated with or endorsed by GitHub", cli.EXAMPLES)

    def test_nothing_else_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "art")
            book = os.path.join(d, "my-book.txt")
            with open(book, "w") as f:
                f.write("a line\n")
            code, _, err = run_cli("paint", repo, "--yes", "--ascii", "--text", "I", "--unit", "1",
                                   "--where", "2019", "--content", book, "--name", ARTIST.name,
                                   "--email", ARTIST.email, "--no-email-check")
            self.assertEqual(code, 0, err)
            files = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True,
                                   text=True).stdout.split()
            others = [f for f in files if not f.startswith("canvas/")]
            self.assertEqual(others, ["README.md"])
            log = subprocess.run(["git", "log", "-p"], cwd=repo, capture_output=True,
                                 text=True).stdout
            self.assertIn("lines from my-book.txt", log)
            self.assertNotIn(os.path.basename(d), log, "no local paths")

    def test_failed_push_explains_the_private_email_rule(self):
        done = subprocess.CompletedProcess([], 1)
        with mock.patch.object(painter, "remote_url", return_value="x"), \
                mock.patch("subprocess.run", return_value=done):
            with self.assertRaises(painter.PaintError) as ctx:
                painter.push("art")
        self.assertIn("users.noreply.github.com", str(ctx.exception))


class ReadmeTests(unittest.TestCase):
    def test_uninstall_uses_the_real_package_name(self):
        import re
        root = OptionTests.ROOT
        with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as f:
            name = re.search(r'^name = "(.+)"$', f.read(), re.M).group(1)
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn(f"pipx uninstall {name}\n", readme)
        self.assertIn(f"pip uninstall {name}\n", readme)


class CliTests(unittest.TestCase):
    def test_preview_default(self):
        code, out, _ = run_cli("preview", "--ascii", "--today", TODAY.isoformat())
        self.assertEqual(code, 0)
        self.assertIn("rolling", out)
        self.assertIn("commits", out)

    def test_preview_svg(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.svg")
            code, _, _ = run_cli("preview", "--text", "HI", "--where", "2019", "--svg", path,
                                 "--today", TODAY.isoformat())
            self.assertEqual(code, 0)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(text.startswith("<svg"))
            self.assertIn("#39d353", text)  # darkest green, dark theme

    def test_gallery(self):
        code, out, _ = run_cli("gallery", "--ascii")
        self.assertEqual(code, 0)
        for name in art.GALLERY:
            self.assertIn(name, out)

    def test_bad_input_is_a_clean_error(self):
        code, _, err = run_cli("preview", "--text", "☃", "--today", TODAY.isoformat())
        self.assertEqual(code, 1)
        self.assertIn("tessera:", err)

    def test_paint_refuses_assistant_identity(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, err = run_cli("paint", os.path.join(d, "art"), "--yes", "--name", "Claude",
                                   "--email", "noreply@anthropic.com", "--no-email-check",
                                   "--today", TODAY.isoformat())
            self.assertEqual(code, 1)
            self.assertIn("refusing", err)
            self.assertFalse(os.path.exists(os.path.join(d, "art")))

    def test_paint_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "art")
            code, out, _ = run_cli("paint", repo, "--dry-run", "--ascii", "--name", ARTIST.name,
                                   "--email", ARTIST.email, "--no-email-check",
                                   "--today", TODAY.isoformat())
            self.assertEqual(code, 0)
            self.assertIn("dry run", out)
            self.assertFalse(os.path.exists(repo))

    def test_paint_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "art")
            code, out, err = run_cli("paint", repo, "--yes", "--ascii", "--where", "2019",
                                     "--art", "hearts", "--unit", "1",
                                     "--name", ARTIST.name, "--email", ARTIST.email,
                                     "--no-email-check", "--today", TODAY.isoformat())
            self.assertEqual(code, 0, err)
            plan = painter.load_plans(repo)[0]

            def fake_calendar(login, start, end, token):
                self.assertEqual(login, "ada")
                days = {}
                d0 = start
                while d0 <= end:
                    lv = plan.levels.get(d0, 0)
                    days[d0] = (plan.count_for(lv) if lv else 0, lv)
                    d0 += dt.timedelta(days=1)
                return days

            with mock.patch.object(github, "calendar", side_effect=fake_calendar), \
                    mock.patch.object(github, "find_token", return_value=("t", "GH_TOKEN")):
                code, out, err = run_cli("verify", repo, "--user", "ada", "--ascii",
                                         "--today", TODAY.isoformat())
            self.assertEqual(code, 0, out + err)
            self.assertIn(f"{len(plan.levels)}/{len(plan.levels)} squares match", out)


if __name__ == "__main__":
    unittest.main()
