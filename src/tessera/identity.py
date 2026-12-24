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

from .gitenv import git_env

class IdentityError(ValueError):
    pass


@dataclass(frozen=True)
class Identity:
    name: str
    email: str

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"


# Names refused only together with a no-reply style address (a person can be
# called Claude; Claude the assistant commits from no-reply addresses).
_ASSISTANT_NAMES = {"claude", "claude code", "claude agent", "copilot", "github copilot"}
_BOT_NAMES = {"github-actions", "dependabot"}
_BOT_EMAIL_DOMAINS = ("anthropic.com",)
_BOT_EMAILS = {"noreply@github.com", "actions@github.com",
               "41898282+github-actions[bot]@users.noreply.github.com"}
_GENERIC = re.compile(r"@(localhost|.*\.local|.*\.localdomain|example\.(com|org|net))$", re.I)


def git_config(key: str, cwd: Optional[str] = None) -> Optional[str]:
    """Read a git setting. With no ``cwd`` only global/system config is used, so
    the identity of whatever repo you happen to be standing in can't leak in."""
    cmd = ["git", "config", "--get", key] if cwd else ["git", "config", "--global", "--get", key]
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False,
                             env=git_env())
        value = out.stdout.strip()
        if not value and not cwd:
            out = subprocess.run(["git", "config", "--system", "--get", key],
                                 capture_output=True, text=True, check=False)
            value = out.stdout.strip()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return value or None


def resolve(name: Optional[str], email: Optional[str], repo: Optional[str] = None) -> Identity:
    import os
    cwd = repo if repo and os.path.isdir(os.path.join(repo, ".git")) else None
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
    name, email = identity.name.strip(), identity.email.strip()
    if not name:
        raise IdentityError("the name is empty; pass --name")
    for field, value in (("name", name), ("email", email)):
        if any(c in value for c in "<>\n\r"):
            raise IdentityError(f"the {field} can't contain <, > or line breaks")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise IdentityError(f"the {field} has characters that can't be saved") from None
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise IdentityError(f"{email!r} doesn't look like an email address")
    lowered = email.lower()
    lname = " ".join(name.lower().split())
    local = lowered.split("@", 1)[0]
    noreply = (("noreply" in lowered or "no-reply" in lowered)
               and not lowered.endswith("@users.noreply.github.com"))
    if (lname in _BOT_NAMES or lname.endswith("[bot]") or "[bot]" in local
            or (lname in _ASSISTANT_NAMES and noreply)
            or lowered in _BOT_EMAILS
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
    return Identity(name, email)
