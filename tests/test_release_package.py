import hashlib
import zipfile

import pytest

from tools.package_release import CLI_DIRNAME, CLI_EXECUTABLES, GUI_EXECUTABLES, package_release


def _make_dist(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    for index, name in enumerate((*GUI_EXECUTABLES, *CLI_EXECUTABLES)):
        (dist / name).write_bytes(f"binary-{index}".encode())
    readme = tmp_path / "CLI-README.txt"
    readme.write_text("CLI readme\n", encoding="utf-8")
    return dist, readme


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_package_release_groups_cli_files_and_checksums(tmp_path):
    dist, readme = _make_dist(tmp_path)
    result = package_release(dist, "v2.1.0", readme)

    assert result["zip"] == dist / "gxr-tools-cli-v2.1.0.zip"
    assert result["checksums"] == dist / "SHA256SUMS.txt"

    with zipfile.ZipFile(result["zip"]) as archive:
        assert archive.namelist() == [
            *CLI_EXECUTABLES,
            "CLI-README.txt",
            "CLI-SHA256SUMS.txt",
        ]
        lines = archive.read("CLI-SHA256SUMS.txt").decode("ascii").splitlines()
        for name in CLI_EXECUTABLES:
            assert f"{_digest(dist / CLI_DIRNAME / name)}  {name}" in lines
            assert not (dist / name).exists()
            assert (dist / CLI_DIRNAME / name).is_file()
        assert archive.read("CLI-README.txt").decode("utf-8").strip() == "CLI readme"

    top_level = result["checksums"].read_text(encoding="ascii").splitlines()
    for name in GUI_EXECUTABLES:
        assert f"{_digest(dist / name)}  {name}" in top_level
    assert f"{_digest(result['zip'])}  {result['zip'].name}" in top_level


def test_package_release_accepts_cli_builds_already_moved(tmp_path):
    dist, readme = _make_dist(tmp_path)
    package_release(dist, "v2.1.0", readme)

    result = package_release(dist, "v2.1.0", readme)
    assert result["zip"].is_file()
    assert result["checksums"].is_file()
    assert all((dist / CLI_DIRNAME / name).is_file() for name in CLI_EXECUTABLES)


@pytest.mark.parametrize("missing", ["gxr-profiler.exe", "gxr-manager-cli.exe"])
def test_package_release_rejects_missing_executables(tmp_path, missing):
    dist, readme = _make_dist(tmp_path)
    (dist / missing).unlink()

    with pytest.raises(FileNotFoundError, match=missing):
        package_release(dist, "v2.1.0", readme)


def test_package_release_requires_cli_readme(tmp_path):
    dist, _readme = _make_dist(tmp_path)
    missing_readme = tmp_path / "missing.txt"

    with pytest.raises(FileNotFoundError, match="CLI readme"):
        package_release(dist, "v2.1.0", missing_readme)


def test_package_release_rejects_unsafe_tags(tmp_path):
    dist, readme = _make_dist(tmp_path)

    with pytest.raises(ValueError, match="tag"):
        package_release(dist, "../v2.1.0", readme)
