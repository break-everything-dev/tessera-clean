# Every option

This is the full list. `tessera COMMAND --help` prints the same options.

If you give an option that has no effect with the others you chose (say, `--font` with a picture), Tessera prints a `note:` saying it is ignored and carries on. The one exception is `--dry-run`: it stops before anything is painted or pushed, so options for those steps can stay on the command line.

## What to draw

For `preview` and `paint`. Pick one of the first three; with none of them you get the snail.

| option | what it does |
|---|---|
| `--art NAME` | A built-in picture. `tessera gallery` shows them all. |
| `--text TEXT` | Block letters. If the text starts with a dash, write it as `--text=-TEXT`. |
| `--image FILE` | A PNG, or `.txt` art. Other formats need Pillow. A PNG 7 pixels tall is used pixel for pixel. |
| `--font big\|small` | Only with `--text`. `big` (the default) is 5x7, `small` is 3x5. |
| `--shade 1-4\|cycle\|pulse` | Only with `--text`. One shade for every letter (default `4`, the darkest), or `cycle` / `pulse` to vary it letter by letter. |
| `--spacing N` | Only with `--text`. Empty columns between letters, 0 to 10 (default 1). |
| `--width N` | Only with `--image`, and not for `.txt` art. Resizes the picture to N columns. By default it keeps its proportions. |
| `--cutoff 0-0.99` | Only with `--image`, and not for `.txt` art. How dark a pixel must be to get a square: `0` gives every pixel one, values near 1 only the blackest (default 0.12). |
| `--invert` | Fills the whole year with green and cuts the drawing out of it. |
| `--fill 1-4` | Only with `--invert`. The background shade (default 4, the darkest). |

## Where it goes

For `preview` and `paint`.

| option | what it does |
|---|---|
| `--where rolling\|YEAR\|Y1-Y2\|Y1,Y2` | Which graph to draw on: the last-year view of your profile (`rolling`, the default; `recent` and `last-year` mean the same), one year, or several. |
| `--align left\|center\|right` | Where the drawing sits in the space it has. The default is `right` on `rolling` and `center` on years. |
| `--offset N` | Leaves N columns free on the left, and replaces `--align`. It counts from the first full week, so 0 may not be the very edge of the graph. |
| `--today YYYY-MM-DD` | Works as if it were this date: for tests, and for pictures that come out the same every time. The default is today in UTC. `paint` refuses a date in the future. `verify` has this option too. |

## Shading

| option | commands | what it does |
|---|---|---|
| `--unit N` | `preview`, `paint` | Commits per step of the ladder (default 2). |
| `--ladder A,B,C,D` | `preview`, `paint` | How many steps each of the shades 1 to 4 gets (default `1,3,5,8`). A day gets steps x unit commits. |
| `--baseline N` | `paint` | Your busiest real day has N contributions; picks a unit big enough that real activity stays the palest shade. |
| `--auto-unit` | `paint` | Like `--baseline`, but looks the number up on GitHub. Needs a token. Can't be combined with `--baseline`. |

**Which one wins?** `--baseline` and `--auto-unit` work out a unit. If you also give `--unit N`, the larger of the two is used, so `--unit` sets the minimum.

## Painting

For `paint`, which also needs the folder of the art repo: `tessera paint FOLDER`. The folder is created if it doesn't exist.

| option | what it does |
|---|---|
| `--name NAME` | The author name. The default is `git config user.name`. |
| `--email EMAIL` | The author email, which must be on your GitHub account. The default is `git config user.email`. |
| `--user LOGIN` | Your GitHub username, used by `--auto-unit`. The default comes from the remote URL. `verify` has this option too. |
| `--content lorem\|FILE` | The text inside the commits: lorem ipsum (the default), or the lines of a text file. The file's name goes into the art repo's README. |
| `--seed N` | Any whole number; each gives different lorem ipsum (default 0). No effect with `--content FILE`. |
| `--branch NAME` | The branch to paint on (default `main`). Squares only count on the repo's default branch. |
| `--allow-existing` | Paints even if the repo has commits Tessera didn't make. This is normally refused, to protect real projects. |
| `--push` | Runs `git push -u origin BRANCH` when done. |
| `--yes`, `-y` | Doesn't ask before painting. |
| `--dry-run` | Shows the plan, then stops. Writes nothing, and stays offline unless you add `--auto-unit`. |
| `--no-email-check` | Doesn't ask GitHub whether the email is on your account. |

## Looks

| option | commands | what it does |
|---|---|---|
| `--theme dark\|light` | `preview`, `paint`, `verify`, `gallery` | Which of GitHub's two colour sets to draw with (default `dark`). Tessera can't tell which background your terminal has, so pick the one that suits it. |
| `--ascii` | `preview`, `paint`, `verify`, `gallery` | Plain characters, no colour. You also get this when the output isn't a terminal, or when `NO_COLOR` is set. |
| `--svg FILE` | `preview` | Writes an SVG picture to FILE instead of drawing in the terminal. Replaces FILE if it exists. |

## Wiping

| option | what it does |
|---|---|
| `--delete-remote` | For `wipe`. Deletes the art repo on GitHub with the GitHub CLI, which asks you to confirm. |

`wipe` and `verify` take the folder of the art repo, and use the current folder if you don't give one.

`tessera --version` prints the version, and `--help` (`-h`) works on every command.
