"""Getting the source: a folder where it is, or a clone of any git address, never asking
for a password and never showing one."""

import subprocess
from pathlib import Path
from typing import Any

import pytest

from mobile_screen_graph import SetupError, checkout
from mobile_screen_graph.checkout import clone_url, ensure_checkout, local_folder, mask


@pytest.mark.parametrize(("repo", "url"), [
    ("wikimedia/apps-android-wikipedia", "https://github.com/wikimedia/apps-android-wikipedia.git"),
    ("https://gitlab.com/team/app.git", "https://gitlab.com/team/app.git"),
    ("git@git.acme.internal:mobile/shop.git", "git@git.acme.internal:mobile/shop.git"),
    ("ssh://git@git.acme.internal:2222/mobile/shop.git",
     "ssh://git@git.acme.internal:2222/mobile/shop.git"),
])
def test_any_git_address_is_cloned_as_given(repo: str, url: str) -> None:
    assert clone_url(repo) == url
    assert local_folder(repo) is None


def test_a_folder_is_read_where_it_is(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    folder = str(tmp_path / "app")
    assert local_folder(folder) == tmp_path / "app"
    assert local_folder("~/code/app") == Path.home() / "code" / "app"
    assert ensure_checkout(folder, tmp_path / "unused") == tmp_path / "app"
    with pytest.raises(SetupError, match="does not exist"):
        ensure_checkout(str(tmp_path / "nowhere"), tmp_path / "unused")


def test_a_token_in_a_url_never_shows_in_a_message() -> None:
    url = "https://ci-bot:s3cret@git.acme.internal/mobile/shop-ios.git"
    assert "s3cret" not in mask(f"fatal: could not read from {url}")


def test_git_never_stops_to_ask_for_a_password(monkeypatch: Any) -> None:
    seen: dict[str, Any] = {}

    def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.update(kwargs["env"])
        return subprocess.CompletedProcess(cmd, 128, "", "fatal: https://bot:tok@h/x: denied")

    monkeypatch.setattr(checkout.subprocess, "run", run)
    with pytest.raises(SetupError) as err:
        ensure_checkout("https://bot:tok@h/x.git", Path("/nonexistent/dest"))
    assert seen["GIT_TERMINAL_PROMPT"] == "0"
    assert "BatchMode=yes" in seen["GIT_SSH_COMMAND"]
    assert "tok" not in str(err.value)
    assert "your own git sign-in" in str(err.value)


def git_repo(folder: Path, origin: str) -> Path:
    folder.mkdir(parents=True)
    for args in (["init", "-q"], ["remote", "add", "origin", origin],
                 ["-c", "user.name=t", "-c", "user.email=t@example.org",
                  "commit", "-q", "--allow-empty", "-m", "one"]):
        subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True)
    return folder


def test_a_folder_that_is_a_clone_of_the_same_address_is_reused(tmp_path: Path) -> None:
    clone = git_repo(tmp_path / "a_b_c", "https://github.com/a/b_c.git")
    assert ensure_checkout("a/b_c", clone) == clone


def test_another_repositorys_clone_in_the_same_folder_is_refused(tmp_path: Path) -> None:
    """`a/b_c` and `a_b/c` are one folder name: the second must not read the first."""
    clone = git_repo(tmp_path / "a_b_c", "https://github.com/a/b_c.git")
    with pytest.raises(SetupError, match=r"not a whole clone of https://github\.com/a_b/c"):
        ensure_checkout("a_b/c", clone)


def test_a_clone_stopped_half_way_is_not_read_as_the_app(tmp_path: Path) -> None:
    half = tmp_path / "half"
    half.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=half, check=True)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/x/y.git"],
                   cwd=half, check=True)
    with pytest.raises(SetupError, match="stopped half-way"):
        ensure_checkout("x/y", half)


def test_a_folder_inside_another_repository_is_not_taken_for_a_clone(tmp_path: Path) -> None:
    outer = git_repo(tmp_path / "outer", "https://github.com/x/y.git")
    (outer / "sources" / "x_y").mkdir(parents=True)
    (outer / "sources" / "x_y" / "README").write_text("not a clone")
    with pytest.raises(SetupError, match="not a whole clone"):
        ensure_checkout("x/y", outer / "sources" / "x_y")


def test_git_that_never_answers_is_stopped(monkeypatch: Any) -> None:
    def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs["timeout"] == checkout.GIT_SECONDS
        assert kwargs["env"]["GIT_LFS_SKIP_SMUDGE"] == "1"
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(checkout.subprocess, "run", run)
    with pytest.raises(SetupError, match="no answer after"):
        checkout.git("ls-remote", "--tags", "--", "https://bot:tok@h/x.git")
