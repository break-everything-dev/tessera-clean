"""The environment git commands run in."""

from __future__ import annotations

import os
import shlex
import subprocess
from typing import Dict

# Set inside git hooks and by some tools. They would make git work on another
# repo than the folder it is run in.
_REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_NAMESPACE",
              "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")


def git_env() -> Dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in _REPO_VARS}


def shown(*args: str) -> str:
    """A command as the user can paste it into a terminal."""
    if os.name == "nt":
        return subprocess.list2cmdline(args)
    return " ".join(shlex.quote(a) for a in args)
