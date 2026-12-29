from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git") or "/usr/bin/git"
SCRIPT = ROOT / "scripts" / "check-commits.sh"


def check_message(tmp_path: Path, message: str) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(message, encoding="utf-8")
    return subprocess.run(
        [BASH, str(SCRIPT), "--message", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "subject",
    [
        "feat(raw): read captures packed in any bit order",
        "fix: refuse a side past 255 files",
        "chore(release): 1.6.0 [skip ci]",
        "feat!: drop the old capture format",
    ],
)
def test_a_conventional_subject_passes(tmp_path: Path, subject: str) -> None:
    # Arrange
    expected = 0

    # Act
    result = check_message(tmp_path, f"{subject}\n\nbody\n")

    # Assert
    assert result.returncode == expected, result.stderr


@pytest.mark.parametrize(
    ("subject", "reason"),
    [
        ("Fixed the parser", "type"),
        ("fix(parse): Refuse a side", "lowercase"),
        ("fix(parse): refuse a side.", "full stop"),
        ("fix(parse): refuse a side whose declared file count is wrong", "50"),
        ("draft: try something", "type"),
    ],
)
def test_a_subject_that_breaks_the_convention_is_refused(
    tmp_path: Path, subject: str, reason: str
) -> None:
    # Arrange
    expected = 1

    # Act
    result = check_message(tmp_path, f"{subject}\n")

    # Assert
    assert result.returncode == expected
    assert reason in result.stderr


def test_git_comment_lines_are_ignored(tmp_path: Path) -> None:
    # Arrange
    expected = 0

    # Act
    result = check_message(tmp_path, "# Please enter the message\nfix: keep the finish reason\n")

    # Assert
    assert result.returncode == expected, result.stderr


def run_git(repository: Path, *arguments: str) -> None:
    subprocess.run([GIT, "-C", str(repository), *arguments], check=True, capture_output=True)


def test_a_range_is_refused_when_any_commit_in_it_breaks_the_convention(tmp_path: Path) -> None:
    # Arrange
    run_git(tmp_path, "init", "-q")
    run_git(tmp_path, "config", "user.email", "check@example.invalid")
    run_git(tmp_path, "config", "user.name", "check")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "chore: start")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "feat: add a thing")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "Added another thing")

    # Act
    result = subprocess.run(
        [BASH, str(SCRIPT), "--range", "HEAD~2..HEAD"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )

    # Assert
    assert result.returncode == 1
    assert "Added another thing" in result.stderr
    assert "feat: add a thing" not in result.stderr


def test_a_dependabot_subject_in_a_range_may_break_the_convention(tmp_path: Path) -> None:
    # Arrange
    subject = "build: bump the python group across 1 directory with 9 updates"
    run_git(tmp_path, "init", "-q")
    run_git(tmp_path, "config", "user.email", "check@example.invalid")
    run_git(tmp_path, "config", "user.name", "check")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "chore: start")
    run_git(tmp_path, "config", "user.name", "dependabot[bot]")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", subject)

    # Act
    result = subprocess.run(
        [BASH, str(SCRIPT), "--range", "HEAD~1..HEAD"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )

    # Assert
    assert result.returncode == 0, result.stderr


def test_an_unknown_argument_is_refused(tmp_path: Path) -> None:
    # Arrange
    capture_output = True
    text = True
    check = False

    # Act
    result = subprocess.run(
        [BASH, str(SCRIPT), "--what"],
        capture_output=capture_output,
        text=text,
        check=check,
        cwd=tmp_path,
    )

    # Assert
    assert result.returncode == 2
    assert "usage" in result.stderr


def test_a_range_git_cannot_read_fails_instead_of_passing(tmp_path: Path) -> None:
    # Arrange
    run_git(tmp_path, "init", "-q")
    run_git(tmp_path, "config", "user.email", "check@example.invalid")
    run_git(tmp_path, "config", "user.name", "check")
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "chore: start")

    # Act
    result = subprocess.run(
        [BASH, str(SCRIPT), "--range", f"{'d' * 40}..HEAD"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )

    # Assert
    assert result.returncode == 2
    assert "cannot read the commit range" in result.stderr
