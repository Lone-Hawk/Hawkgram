#  Hawkgram - Telegram MTProto API Client Library for Python
#  Copyright (C) 2026-present Lone Hawk <https://github.com/Lone-Hawk>
#
#  This file is part of Hawkgram.
#
#  Hawkgram is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as published
#  by the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Hawkgram is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public License
#  along with Hawkgram.  If not, see <http://www.gnu.org/licenses/>.

"""What the release is built with: whoever controls that controls the package every bot installs"""

import re
from pathlib import Path

import pytest

GITHUB = Path(__file__).resolve().parents[1] / ".github"
WORKFLOWS = sorted((GITHUB / "workflows").glob("*.yml"))


def jobs(workflow: str) -> dict:
    """The text of each job of a workflow, by name"""
    parts = re.split(r"^  (\w+):\n", workflow.split("\njobs:\n")[1], flags=re.M)

    return dict(zip(parts[1::2], parts[2::2]))


def commands(text: str) -> list:
    return [line.split("#")[0].strip() for line in text.splitlines() if not line.strip().startswith("#")]


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.stem)
def test_actions_are_pinned_to_a_commit(workflow):
    used = re.findall(r"uses: (\S+)", workflow.read_text(encoding="utf-8"))

    assert used and all(re.search(r"@[0-9a-f]{40}$", action) for action in used)


def test_the_release_is_built_with_locked_tools():
    build = jobs((GITHUB / "workflows" / "python-publish.yml").read_text(encoding="utf-8"))["build"]
    installs = [command for command in commands(build) if "pip install" in command]

    # The newest version of hatch and all it needs used to be installed, whatever it was at that moment
    assert len(installs) == 1
    assert "--require-hashes" in installs[0] and "--only-binary :all:" in installs[0]

    (path,) = re.findall(r"-r (\S+)", installs[0])
    locked = (GITHUB.parent / path).read_text(encoding="utf-8").replace("\\\n", " ")
    requirements = [line for line in locked.splitlines() if line.strip() and not line.startswith("#")]

    assert any(line.startswith("hatchling==") for line in requirements)
    assert all(re.match(r"[\w-]+==[\w.]+ .*--hash=sha256:[0-9a-f]{64}", line) for line in requirements)


def test_the_release_waits_for_the_tests():
    publish = jobs((GITHUB / "workflows" / "python-publish.yml").read_text(encoding="utf-8"))

    assert "needs: test" in publish["build"] and "needs: build" in publish["publish"]
    assert any("tox" in command for command in commands(publish["test"]))
    # Only the job that runs nothing but the upload may publish
    assert [name for name, text in publish.items() if "id-token: write" in text] == ["publish"]
    assert "run:" not in publish["publish"]


def test_actions_and_build_tools_are_kept_up_to_date():
    dependabot = (GITHUB / "dependabot.yml").read_text(encoding="utf-8")

    assert 'package-ecosystem: "github-actions"' in dependabot
    assert 'directory: "/.github/requirements"' in dependabot


def test_old_versions_of_cryptography_are_not_accepted():
    project = (GITHUB.parent / "pyproject.toml").read_text(encoding="utf-8")
    (minimum,) = re.findall(r'"cryptography>=(\d+)\.', project)

    # Every version before 50.0.0 has known vulnerabilities (OSV, 2026-12-19). pip keeps an installed version that is
    # accepted, so without this an old one stays
    assert int(minimum) >= 50
