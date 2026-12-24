"""The repo holds tools only: no script, and no film-specific dossier or code, may get into git (D-081)."""

import shutil
import subprocess

import pytest

from storyforge.core.config import ROOT


@pytest.mark.skipif(not (ROOT / ".git").exists() or not shutil.which("git"), reason="not a git checkout")
def test_no_scripts_in_git():
    git = lambda *a: subprocess.run(["git", "ls-files", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")[:-1]
    assert git("examples") in ([], ["examples/README.md"])
    assert git("-ci", "--exclude-standard") == []  # also catches `git add -f` of a file that should stay local
