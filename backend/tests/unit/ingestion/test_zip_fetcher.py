import stat
import zipfile
from pathlib import Path

import pytest

from app.core.errors import IngestError
from app.ingestion.fetchers.zip import ZipFetcher
from app.schemas.repo import RepoSource


def make_zip(path: Path, entries: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return path


async def fetch(zip_path: Path, dest: Path, max_repo_mb: int = 1) -> list[str]:
    fetcher = ZipFetcher(max_repo_mb=max_repo_mb, max_files=10)
    repo = await fetcher.fetch(RepoSource(kind="zip", zip_path=str(zip_path)), dest)
    assert repo.root == dest
    return extracted_files(dest)


def extracted_files(dest: Path) -> list[str]:
    return sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())


async def test_zip_strips_single_top_level_folder(tmp_path: Path) -> None:
    archive = make_zip(
        tmp_path / "proj.zip",
        {"proj-main/app.py": "x", "proj-main/pkg/m.py": "y", "__MACOSX/._app.py": "junk"},
    )
    assert await fetch(archive, tmp_path / "out") == ["app.py", "pkg/m.py"]


async def test_zip_keeps_layout_when_files_at_top_level(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "p.zip", {"a.py": "x", "src/b.py": "y"})
    assert await fetch(archive, tmp_path / "out") == ["a.py", "src/b.py"]


async def test_zip_name_comes_from_stem(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "my-project.zip", {"a.py": "x"})
    repo = await ZipFetcher(max_repo_mb=1, max_files=10).fetch(
        RepoSource(kind="zip", zip_path=str(archive)), tmp_path / "out"
    )
    assert repo.name == "my-project"


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/etc/evil.py", "C:/evil.py"])
async def test_zip_rejects_path_traversal(tmp_path: Path, name: str) -> None:
    archive = make_zip(tmp_path / "bad.zip", {"ok.py": "x", name: "boom"})
    with pytest.raises(IngestError, match="unsafe paths"):
        await fetch(archive, tmp_path / "out")
    assert not (tmp_path / "evil.py").exists()


async def test_zip_rejects_symlinks(tmp_path: Path) -> None:
    path = tmp_path / "link.zip"
    with zipfile.ZipFile(path, "w") as archive:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "/etc/passwd")
    with pytest.raises(IngestError, match="symbolic links"):
        await fetch(path, tmp_path / "out")


async def test_zip_rejects_too_large_uncompressed(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "bomb.zip", {"big.txt": "0" * (1024 * 1024 + 1)})
    with pytest.raises(IngestError, match="too large"):
        await fetch(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


async def test_zip_rejects_too_many_entries(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "many.zip", {f"f{i}.txt": "x" for i in range(201)})
    with pytest.raises(IngestError, match="too many entries"):
        await fetch(archive, tmp_path / "out")


async def test_zip_corrupt_file_is_ingest_error(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.zip"
    path.write_bytes(b"not a zip at all")
    with pytest.raises(IngestError, match="corrupt"):
        await fetch(path, tmp_path / "out")


async def test_zip_file_missing_on_disk_is_ingest_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="no longer available"):
        await fetch(tmp_path / "gone.zip", tmp_path / "out")


async def test_zip_missing_path_is_ingest_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="No zip"):
        await ZipFetcher(max_repo_mb=1, max_files=10).fetch(RepoSource(kind="zip"), tmp_path)


async def test_zip_file_and_directory_name_clash_is_ingest_error(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "clash.zip", {"a": "x", "a/b": "y"})
    with pytest.raises(IngestError, match="cannot be extracted"):
        await fetch(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


async def test_zip_overlong_entry_name_is_ingest_error(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "long.zip", {"x" * 300: "y"})
    with pytest.raises(IngestError, match="cannot be extracted"):
        await fetch(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()
