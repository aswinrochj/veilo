import subprocess

import pytest

from veilo import synthetic
from veilo.models import Entity
from veilo.scanners import GitError, scan_diff
from veilo.scanners.repo_diff import added_lines


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    def commit(files):
        for name, text in files.items():
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        git("add", "-A")
        git("commit", "-q", "--no-gpg-sign", "-m", "x")

    git("init", "-q", "-b", "main")
    return tmp_path, git, commit


def test_only_added_lines_with_new_line_numbers(engine, rng, repo):
    path, git, commit = repo
    old, new, upi = synthetic.pan(rng), synthetic.pan(rng), synthetic.upi(rng)
    lines = [f"line {n}" for n in range(1, 21)]
    lines[2] = f"pan {old}"
    commit({"a.txt": "\n".join(lines) + "\n"})
    git("checkout", "-q", "-b", "feature")
    lines[9] = f"pan {new}"  # changed, line 10
    lines.insert(0, "a new first line")  # everything moves down by one
    lines.append(f"upi {upi}")
    commit({"a.txt": "\n".join(lines) + "\n", "dir with space/tamil தமிழ்.txt": f"pan {new}\n"})
    result = scan_diff(engine, path, "main", "feature")
    assert [(f.path, f.line, f.entity) for f in result.findings] == [
        ("a.txt", 11, Entity.PAN),
        ("a.txt", 22, Entity.UPI),
        ("dir with space/tamil தமிழ்.txt", 1, Entity.PAN),
    ]


def test_deleted_leak_and_ignored_file(engine, rng, repo):
    path, git, commit = repo
    pan, old = synthetic.pan(rng), synthetic.pan(rng)
    commit({"old.txt": f"pan {old}\n" * 5, ".veiloignore": "skip/\n"})
    git("checkout", "-q", "-b", "feature")
    (path / "old.txt").unlink()
    commit({"skip/a.txt": f"pan {pan}\n", "b.txt": f"pan {pan} veilo: ignore\n"})
    result = scan_diff(engine, path, "main", "feature")
    assert result.findings == []
    assert (result.suppressed, result.files_ignored) == (1, 1)


def test_moving_a_file_does_not_report_its_old_lines(engine, rng, repo):
    path, git, commit = repo
    commit({"old.txt": f"pan {synthetic.pan(rng)}\n" * 5})
    git("checkout", "-q", "-b", "feature")
    git("mv", "old.txt", "new.txt")
    commit({"other.txt": "hello\n"})
    assert scan_diff(engine, path, "main", "feature").findings == []


def test_added_line_that_looks_like_a_header():
    diff = [
        "--- a/x.txt",
        "+++ b/x.txt",
        "@@ -1 +1,2 @@",
        "--- old",
        "+++ b/fake.txt",
        "+second",
    ]
    assert list(added_lines(diff)) == [("x.txt", 1, "++ b/fake.txt"), ("x.txt", 2, "second")]


def test_quoted_path():
    diff = ['+++ "b/a\\"b.txt"', "@@ -0,0 +1 @@", "+x"]
    assert list(added_lines(diff)) == [('a"b.txt', 1, "x")]


@pytest.mark.parametrize("bad", ["missing-branch", "--output=stolen.txt"])
def test_bad_ref_is_an_error(engine, repo, bad):
    path, _, commit = repo
    commit({"a.txt": "x\n"})
    with pytest.raises(GitError):
        scan_diff(engine, path, bad, "main")
    assert not (path / "stolen.txt").exists()
