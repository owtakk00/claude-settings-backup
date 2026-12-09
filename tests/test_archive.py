import json
import os
import string
import zipfile
from datetime import datetime
from pathlib import Path

import pytest
from conftest import EXPECTED_DEFAULT_ARCNAMES, FAKE_HOME_FILES

from claude_settings_backup import archive
from claude_settings_backup.archive import (
    INFO_ARCNAME,
    BackupDestinationError,
    EmptyBackupError,
    archive_name,
    create_archive,
    read_file_stable,
    rotate_archives,
)
from claude_settings_backup.collect import BackupEntry, collect_entries
from claude_settings_backup.config import Config

NOW = datetime(2026, 12, 9, 12, 0, 0)


def test_archive_name() -> None:
    assert archive_name(NOW) == "claude-backup_20261209-120000.zip"


def test_create_archive_contents(fake_home: Path, tmp_path: Path) -> None:
    dest = tmp_path / "dest" / "nested"
    entries = collect_entries(fake_home, Config())

    result = create_archive(entries, dest, fake_home, NOW, retry_delay=0)

    assert result.path == dest / "claude-backup_20261209-120000.zip"
    assert result.file_count == len(EXPECTED_DEFAULT_ARCNAMES)
    assert result.skipped == ()
    assert [p.name for p in dest.iterdir()] == [result.path.name]
    with zipfile.ZipFile(result.path) as zf:
        assert set(zf.namelist()) == EXPECTED_DEFAULT_ARCNAMES | {INFO_ARCNAME}
        for name in EXPECTED_DEFAULT_ARCNAMES:
            assert zf.read(name).decode("utf-8") == FAKE_HOME_FILES[name]
        info = json.loads(zf.read(INFO_ARCNAME))
    assert info["home"] == str(fake_home)
    assert info["file_count"] == len(EXPECTED_DEFAULT_ARCNAMES)
    assert info["skipped"] == []


def test_create_archive_skips_vanished_file(fake_home: Path, tmp_path: Path) -> None:
    entries = collect_entries(fake_home, Config())
    (fake_home / ".claude" / "agents" / "reviewer.md").unlink()

    result = create_archive(entries, tmp_path / "dest", fake_home, NOW, retry_delay=0)

    assert result.skipped == (".claude/agents/reviewer.md",)
    assert result.file_count == len(EXPECTED_DEFAULT_ARCNAMES) - 1


def test_create_archive_with_no_readable_files(tmp_path: Path) -> None:
    dest = tmp_path / "dest"
    entries = [BackupEntry(source=tmp_path / "missing.md", arcname=".claude/missing.md")]

    with pytest.raises(EmptyBackupError):
        create_archive(entries, dest, tmp_path, NOW, retry_delay=0)

    assert list(dest.iterdir()) == []


def test_create_archive_refuses_to_overwrite(fake_home: Path, tmp_path: Path) -> None:
    dest = tmp_path / "dest"
    entries = collect_entries(fake_home, Config())
    create_archive(entries, dest, fake_home, NOW, retry_delay=0)

    with pytest.raises(FileExistsError):
        create_archive(entries, dest, fake_home, NOW, retry_delay=0)


@pytest.mark.skipif(os.name != "nt", reason="ドライブ文字は Windows だけ")
def test_create_archive_fails_when_drive_is_missing(fake_home: Path) -> None:
    unused = next(d for d in reversed(string.ascii_uppercase) if not Path(f"{d}:\\").exists())
    dest = Path(f"{unused}:\\Backups\\Claude")
    entries = collect_entries(fake_home, Config())

    with pytest.raises(BackupDestinationError):
        create_archive(entries, dest, fake_home, NOW, retry_delay=0)


def test_read_file_stable_waits_for_valid_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".claude.json"
    path.write_text('{"half": ', encoding="utf-8")
    # 1回目に読んだあと待っている間に、書き込みが終わったことにする
    monkeypatch.setattr(archive.time, "sleep", lambda _: path.write_text('{"done": 1}'))

    assert read_file_stable(path) == b'{"done": 1}'


def test_read_file_stable_returns_broken_json_at_last(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")

    assert read_file_stable(path, retry_delay=0) == b"{not json"


def test_rotate_keeps_newest(tmp_path: Path) -> None:
    # 2026年12月の30個と2027年1月の5個で、合わせて35個
    names = [f"claude-backup_202612{day:02d}-120000.zip" for day in range(1, 31)]
    names += [f"claude-backup_202701{day:02d}-120000.zip" for day in range(1, 6)]
    others = ["notes.txt", "claude-backup_manual.zip", "claude-backup_20250101-000000.zip.bak"]
    for name in names + others:
        (tmp_path / name).write_bytes(b"")

    deleted = rotate_archives(tmp_path, keep=30)

    assert [p.name for p in deleted] == sorted(names)[:5]
    remaining = {p.name for p in tmp_path.iterdir()}
    assert remaining == set(sorted(names)[5:]) | set(others)


def test_rotate_with_fewer_archives_than_keep(tmp_path: Path) -> None:
    (tmp_path / "claude-backup_20261209-120000.zip").write_bytes(b"")

    assert rotate_archives(tmp_path, keep=30) == []


def test_rotate_removes_stale_part_files(tmp_path: Path) -> None:
    (tmp_path / "claude-backup_20261208-120000.zip.part").write_bytes(b"")
    (tmp_path / "claude-backup_20261209-120000.zip").write_bytes(b"")

    deleted = rotate_archives(tmp_path, keep=30)

    assert [p.name for p in deleted] == ["claude-backup_20261208-120000.zip.part"]
