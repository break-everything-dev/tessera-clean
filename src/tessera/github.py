"""Talking to GitHub (optional): reading your contribution calendar back.

Painting never needs GitHub; `git push` uses whatever login git already has.
A token is only needed for `verify`, `--auto-unit` and the email check. It
is read from $GITHUB_TOKEN or $GH_TOKEN, or borrowed from the GitHub CLI
(`gh auth token`) if that is installed and logged in. No scopes are needed
to read a public calendar; the email check needs `user:email` and is skipped
quietly without it.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

API = "https://api.github.com"
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

CALENDAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""


class GitHubError(RuntimeError):
    pass


def get_token() -> Optional[str]:
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var):
            return os.environ[var].strip()
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def _request(url: str, token: str, body: Optional[dict] = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "tessera",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise GitHubError(f"GitHub said {e.code} {e.reason} for {url}") from None
    except urllib.error.URLError as e:
        raise GitHubError(f"couldn't reach GitHub: {e.reason}") from None
    except (OSError, http.client.HTTPException) as e:  # timeouts, resets, TLS
        raise GitHubError(f"couldn't reach GitHub: {e or type(e).__name__}") from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise GitHubError(f"unexpected reply from {url} (not JSON; a proxy in the way?)") \
            from None


def calendar(login: str, start: dt.date, end: dt.date, token: str
             ) -> Dict[dt.date, Tuple[int, int]]:
    """{date: (count, level)} for start..end (at most a year apart)."""
    variables = {
        "login": login,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{end.isoformat()}T23:59:59Z",
    }
    result = _request(f"{API}/graphql", token, {"query": CALENDAR_QUERY, "variables": variables})
    try:
        if result.get("errors"):
            raise GitHubError("; ".join(str(e.get("message", "?")) for e in result["errors"]))
        user = (result.get("data") or {}).get("user")
        if not user:
            raise GitHubError(f"no GitHub user called {login!r}")
        out: Dict[dt.date, Tuple[int, int]] = {}
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                d = dt.date.fromisoformat(day["date"])
                out[d] = (int(day["contributionCount"]), LEVELS.get(day["contributionLevel"], 0))
        return out
    except (AttributeError, KeyError, TypeError, ValueError):
        raise GitHubError("GitHub's calendar reply wasn't in the expected shape") from None


def account_emails(token: str) -> Optional[List[str]]:
    """Verified emails on the token's account, or None if the token can't see them."""
    try:
        emails = _request(f"{API}/user/emails", token)
        return [e["email"].lower() for e in emails if e.get("verified")]
    except (GitHubError, AttributeError, KeyError, TypeError):
        return None


_REMOTE = re.compile(
    r"(?:(?:https?|ssh|git)://(?:[^@/]+@)?(?:www\.|ssh\.)?github\.com(?::\d+)?/"  # a URL
    r"|(?:[^@/:]+@)?github\.com:)"                                               # git@...:
    r"/*([^/]+/[^/]+?)(?:\.git)?/?", re.I)


def repo_from_remote(url: Optional[str]) -> Optional[str]:
    """'you/art' from https://github.com/you/art.git or git@github.com:you/art.git."""
    m = _REMOTE.fullmatch(url or "")
    return m.group(1) if m else None


def owner_from_remote(url: Optional[str]) -> Optional[str]:
    slug = repo_from_remote(url)
    return slug.split("/")[0] if slug else None
