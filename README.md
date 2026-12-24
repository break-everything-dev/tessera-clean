# Tessera

**Draw on your GitHub contribution graph.** Text, pixel art, any picture, all from one throwaway repo. Delete the repo and the drawing is gone.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/snail-dark.svg">
  <img alt="A pixel snail crawling across a GitHub contribution graph towards a flower, its trail fading behind it" src="docs/snail-light.svg">
</picture>

*Drawn by `tessera preview`; not a screenshot of GitHub.*

*tessera (Latin): one small tile of a mosaic.*

Tessera is an independent project. It is not made, endorsed or supported by GitHub ([more on that](#not-part-of-github)).

## Why this works

The green squares on your profile are counted from commits, and every commit carries a date and an author that git lets you type in yourself. GitHub's graph believes whatever it's told. Tessera makes hundreds of commits with hand-picked dates in a single repo of yours, so the squares light up in the pattern you choose.

It's a toy, and also a small lesson: a contribution graph (or a commit history) only shows what someone wrote into it. That's what signed commits are for. Tessera's commits are unsigned, so none of them get GitHub's *Verified* badge.

## Install

You need Python 3.10 or newer and git. Tessera has no other dependencies. Install it from this repo:

```sh
pipx install git+https://github.com/break-everything-dev/tessera
# or: pip install git+https://github.com/break-everything-dev/tessera
```

Or run it straight from a clone: `PYTHONPATH=src python -m tessera --help`.

Tessera is not on PyPI. `pip install tessera` gets you a different project that has nothing to do with this one.

## Quick start

```sh
tessera preview                     # the snail, on your profile's last-year view
tessera gallery                     # everything built in
```

When you like what you see:

1. **Create an empty repo on GitHub** (no README, no licence, nothing, because those would add a square for today). Make it public. If you make it private, turn on *Private contributions* in your profile settings or nothing will show.
2. **Choose the name and email.** Both are written into every commit, and in a public repo anyone can read them. The email has to be one on your GitHub account, and the best choice is the private address GitHub gives you for this. It looks like `12345678+YOU@users.noreply.github.com`, you'll find yours in your [email settings](https://github.com/settings/emails), and it counts just like your own.
3. **Paint it** into a local folder:
   ```sh
   git clone https://github.com/YOU/art.git
   tessera paint art --name "Your Name" --email 12345678+YOU@users.noreply.github.com
   ```
   Tessera shows the plan, the author and the commit count, and asks before writing anything. If it finds a GitHub token, it first checks that the email is on your account ([what contacts GitHub](#what-contacts-github-and-when)).
4. **Push it**: `git -C art push -u origin main` (or add `--push` to the paint command). If GitHub refuses because the push "would publish a private email address", you painted with your own address while your email settings protect it: paint again in a new folder with the private one.
5. **Wait.** GitHub can take up to a day to redraw the graph.
6. **Check it**: `tessera verify art` compares what you painted with what GitHub actually shows.

### What ends up in the art repo

Everything in the art repo becomes public when you push it to a public repo:

- the commits, each with the **name and email** you painted with, a made-up date and one line of text;
- one small file per painted day, `canvas/YYYY/MM-DD.txt`, holding that day's last line;
- a `README.md` that says the repo is a drawing, links to this project, and says what the text is. With `--content FILE` that includes the **name of the file**.

The paths on your computer and your GitHub token are never written into it. If you painted with the wrong name or email, delete the repo and paint again; whoever copied it in the meantime still has the old one.

## What you can draw

This section and the next two cover the main options. [docs/options.md](docs/options.md) explains every one, and so does `tessera COMMAND --help`.

**Built-in art.** `--art NAME`. Every piece is either original to this project or a generic subject:

| name | what it is |
|---|---|
| `snail` (default) | Tessera's mascot, heading for a flower, its trail fading behind it |
| `hearts` | a row of hearts in every shade |
| `heartbeat` | three beats of a heart monitor trace |
| `wave` | an ocean wave |
| `gliders` | a Game of Life glider, eight real generations |
| `mosaic` | random 2x2 tiles |
| `calibration` | equal bands of all four shades, for testing how GitHub shades you |

**Text.** `--text "GIT LIES"`. Two fonts, both drawn for this project:

- `--font big` is 5x7 and fills the full height: about 8 letters a year.
- `--font small` is 3x5: about 13 letters a year.

Use `--shade 1`-`4` for a single green, or `cycle` / `pulse` to vary the green letter by letter.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/text-dark.svg">
  <img alt="GIT LIES in block letters on the 2019 graph" src="docs/text-light.svg">
</picture>

*Drawn by `tessera preview`; not a screenshot of GitHub.*

**Pictures.** `--image file.png`. Darker pixels become darker greens and transparent pixels stay empty. A PNG that is exactly **7 pixels tall** is used pixel for pixel, so you can draw a 51x7 image in any paint program and get exactly that. Taller images are shrunk (`--width N` sets the width). PNGs are decoded without any libraries. Other formats work if Pillow is installed.

**Inverted.** Add `--invert` to anything (text, art or a picture) and the whole year fills with green while the drawing is cut out of it as empty squares. `--fill 1`-`4` picks the background shade. Letters drawn with a paler `--shade` leave a faint green ghost instead of a hole.

**Text art.** A `.txt` file with up to 7 lines, using `0`-`4` for shades (or `.` `:` `+` `*` `#`). See [`examples/rocket.txt`](examples/rocket.txt).

## Where it goes

`--where` picks which graph you draw on:

- `rolling` (the default) is the view everyone sees on your profile: the last year. It **scrolls one column left every Sunday**, so the drawing slowly slides off the edge. Tessera right-aligns it so it lasts as long as possible, and tells you how long that is.
- A year, like `--where 2019`, is the view you get by picking that year on your profile. It never moves. Old years are usually empty, which makes a clean canvas.
- Several years, like `--where 2016-2017` or `--where 2014,2018`, spread a long message out. Words stay whole where they can, and a letter is never cut in half.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/years-dark.svg">
  <img alt="HISTORY IS MALLEABLE spread over the 2016 and 2017 graphs" src="docs/years-light.svg">
</picture>

*Drawn by `tessera preview`; not a screenshot of GitHub.*

Only weeks whose seven days are all visible and already over are used, so a drawing never loses a row at the edges and no commit is ever dated today or later. `--align left|center|right` moves it within the graph, or `--offset N` leaves exactly N free columns before it.

## Getting the shades right

GitHub doesn't publish how it picks a shade. Its staff have said the cut-offs are worked out for each person from their last 365 days, using quartiles once outliers are removed. In practice a day's shade depends on how it compares with your busiest days. So Tessera gives each shade a commit count from a ladder:

| shade | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| commits | 1 x unit | 3 x unit | 5 x unit | 8 x unit |

Your real commits share the graph with the art. If one real day is busier than the art's darkest squares, it sets the scale and the art comes out pale. The fix is a bigger unit:

- `--auto-unit` looks up your busiest real day on GitHub and picks a unit big enough that real activity shows as the palest shade.
- `--baseline N` does the same if you already know your busiest day had N contributions.
- `--unit N` and `--ladder 1,3,5,8` set the numbers by hand. Together with either of the first two, `--unit` is the minimum.

After pushing, `tessera verify` shows the graph as GitHub drew it, counts the squares that match, and prints the contribution counts GitHub is currently using for each shade.

## Making it go away

**Delete the repo on GitHub.** That removes every square it drew and touches nothing else. `tessera wipe art` prints the link, and `tessera wipe art --delete-remote` does it with the GitHub CLI (which asks you to confirm). The local folder stays; delete it yourself when you no longer need it.

**Undo one paint.** If the repo already has commits, Tessera prints the exact command that undoes the paint before it asks to go ahead. It looks like this:

```sh
git -C art reset --hard 1a2b3c4...
```

That also gets you out if a drawing ever ends up in the wrong repo. The place to go back to is saved too, as `before` in the last entry of `.git/tessera/plans.json`. If you had already pushed, follow it with `git -C art push --force-with-lease origin main`; anyone else who uses that repo has to fetch the change.

Force-pushing a different history into the same repo is *not* enough: GitHub can keep counting the old commits. To redraw, delete the repo, create a new empty one, and paint again.

## Uninstall

The command is `tessera`, but the installed package is called **`tessera-graph`**, so that is the name to remove:

```sh
pipx uninstall tessera-graph
# or, if you installed it with pip:
pip uninstall tessera-graph
```

That removes the program. Tessera has no settings file, cache or background service, but it can't know which drawings you want to keep, so these stay until you remove them:

| what stays | where it came from | how to remove it |
|---|---|---|
| the art repo on GitHub, and the squares it drew | `paint --push`, or your own `git push` | `tessera wipe art --delete-remote` before you uninstall, or the repo's Settings page, Danger zone |
| the local art folder: a git repo with the drawing, your name and email in every commit, a record of each paint in `.git/tessera/plans.json`, and the link to GitHub that `git push -u` saves | `paint` | delete the folder: `rm -rf art` |
| SVG files | `preview --svg FILE` | delete the files |
| the `delete_repo` permission on your GitHub CLI login | only if you ran `gh auth refresh -s delete_repo` because `wipe` suggested it | `gh auth refresh -r delete_repo` |

Nothing else on your computer or your GitHub account is changed, apart from the download cache that pip and pipx keep for everything they install.

## The rules GitHub plays by

From GitHub's documentation, a commit only counts if:

- its **author email** is on your GitHub account (your private `users.noreply.github.com` address works, and is the better choice);
- it is on the repo's **default branch** (Tessera uses `main`; change it with `--branch`);
- the repo is **not a fork**;
- the day is read from the **author date**, in the time zone written into the commit. Tessera writes noon-ish UTC with a `+0000` zone, so the day is never ambiguous.

New commits can take up to 24 hours to appear.

## What contacts GitHub, and when

Tessera works offline. These are the only commands that go online:

| command | what it asks or sends | when |
|---|---|---|
| `preview`, `gallery`, `paint --dry-run` | nothing | |
| `paint` | asks for the list of emails on your account, to warn you if the commits wouldn't count | just before "paint it?", and only if it finds a token. Never for a `users.noreply.github.com` address. `--no-email-check` turns it off |
| `paint --auto-unit` | reads your contribution calendar | before showing the plan, also with `--dry-run` |
| `paint --push` | runs `git push` | after painting |
| `verify` | reads your contribution calendar | always |
| `wipe --delete-remote` | runs `git ls-remote`, then `gh repo delete` | plain `wipe` stays offline |

Each time it uses a token, Tessera prints a line saying what it is asking and where the token came from: `GITHUB_TOKEN`, `GH_TOKEN`, or the GitHub CLI's login (`gh auth token`), in that order. It never prints or stores the token. There is no telemetry.

## Guard rails

- Tessera paints only as **you**. It refuses AI-assistant and bot identities (Claude, GitHub Actions, Dependabot, …) and addresses GitHub can't link to anyone (`@localhost`, `.local`, `example.com`), so an agent's sandbox can't quietly sign your art as itself.
- It needs no credentials to paint. Pushing uses whatever login git already has. If you do have a GitHub token around, the table above says when it is used.
- It paints only into an empty repo or one it painted before. If the repo has even one commit Tessera didn't make, on any branch, it stops (`--allow-existing` overrides that). It also refuses a folder with uncommitted changes, and asks before painting (`--yes` skips the question, `--dry-run` shows the plan and stops).
- `tessera wipe` checks the same thing before it offers to delete anything, and `--delete-remote` also checks that the repo on GitHub holds nothing your folder doesn't. If Tessera can't read a repo's history for any reason, it stops.
- The art repo gets a README saying plainly that it's a drawing.

## Under the hood

Commits are streamed into `git fast-import`, so a year of art (a thousand-odd commits) takes under a second and memory stays flat even for huge counts. Each day gets a small file, `canvas/YYYY/MM-DD.txt`, and every commit that day rewrites it with its own line of lorem ipsum, so `git log -p` shows them all. Use `--content book.txt` to fill the commits with any text file instead, such as a public-domain book; `git log --reverse` then reads it line by line.

Those lines become public along with the repo, so only use a text you are allowed to publish. Every line of the file is used. If a download comes with a header, footer or licence, check what its terms ask of you, and take out what doesn't belong to the text itself if they say you should.

## Not part of GitHub

Tessera is not affiliated with, endorsed by or supported by GitHub. It uses the name GitHub only to say which service it works with, and its previews use the same colours so that you can judge how a drawing will look. It is also unrelated to other software called Tessera, including the `tessera` package on PyPI.

Whatever you push is activity on your own account, so GitHub's [Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) and [Acceptable Use Policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies) apply to it. They include rules on automated and inauthentic activity. Read them and decide for yourself before you paint. Tessera keeps things open on its side: the art repo's README says that it is a drawing.

## Contributing art

Pull requests for new built-in art are welcome. The one rule is: **original designs or generic subjects only**. No characters, sprites or logos from games, films or brands. That keeps the project free of takedown notices.

Run the tests with `python -m unittest discover -s tests`.

## Licence

[The Unlicense](LICENSE): public domain. Do what you like with it.
