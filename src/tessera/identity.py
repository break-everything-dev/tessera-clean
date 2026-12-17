"""Whose name goes on the commits.

GitHub only counts a commit towards your graph when its author email is one
of the addresses on your account (your private
``ID+username@users.noreply.github.com`` address works too). So Tessera
always paints as *you*: --name/--email if given, otherwise the repo's or your
global ``git config user.name`` / ``user.email``.

It refuses to paint as an AI assistant or bot. If you run Tessera from an
agent's sandbox, that sandbox's git identity is not yours, and the whole point
is that the drawing shows up on your profile.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import Optional


class IdentityError(ValueError):
    pass


@dataclass(frozen=True)
class Identity:
    name: str
    email: str

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"


_BOT_NAMES = {"claude", "claude code", "claude agent", "claude[bot]", "github-actions",
              "github-actions[bot]", "dependabot[bot]", "copilot", "copilot[bot]"}
_BOT_EMAIL_DOMAINS = ("anthropic.com",)
_BOT_EMAILS = {"noreply@github.com", "actions@github.com",
               "41898282+github-actions[bot]@users.noreply.github.com"}
_GENERIC = re.compile(r"@(localhost|.*\.local|.*\.localdomain|example\.(com|org|net))$", re.I)


def git_config(key: str, cwd: Optional[str] = None) -> Optional[str]:
    try:
        out = subprocess.run(["git", "config", "--get", key], cwd=cwd, capture_output=True,
                             text=True, check=False)
    except (FileNotFoundError, NotADirectoryError):
        return None
    value = out.stdout.strip()
    return value or None


def resolve(name: Optional[str], email: Optional[str], repo: Optional[str] = None) -> Identity:
    import os
    cwd = repo if repo and os.path.isdir(repo) else None
    name = name or git_config("user.name", cwd)
    email = email or git_config("user.email", cwd)
    if not name or not email:
        raise IdentityError(
            "no git identity found. Pass --name and --email, or run\n"
            "  git config --global user.name 'Your Name'\n"
            "  git config --global user.email you@example.com\n"
            "using an email that is on your GitHub account."
        )
    return Identity(name.strip(), email.strip())


def validate(identity: Identity, allow_example: bool = False) -> Identity:
    name, email = identity.name, identity.email
    for field, value in (("name", name), ("email", email)):
        if any(c in value for c in "<>\n\r"):
            raise IdentityError(f"the {field} can't contain <, > or line breaks")
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise IdentityError(f"{email!r} doesn't look like an email address")
    lowered = email.lower()
    if (name.lower() in _BOT_NAMES or lowered in _BOT_EMAILS
            or any(lowered.endswith("@" + d) or lowered.endswith("." + d)
                   for d in _BOT_EMAIL_DOMAINS)):
        raise IdentityError(
            f"refusing to paint as {identity}: that's an assistant or bot identity, not yours.\n"
            "Pass --name and --email with the address on your GitHub account."
        )
    if _GENERIC.search(email) and not allow_example:
        raise IdentityError(
            f"{email} can't be linked to a GitHub account, so nothing would show up.\n"
            "Use an email from https://github.com/settings/emails."
        )
    return identity
