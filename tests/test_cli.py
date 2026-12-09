import zipfile
from pathlib import Path

import pytest
from conftest import EXPECTED_DEFAULT_ARCNAMES

from claude_settings_backup.archive import INFO_ARCNAME
from claude_settings_backup.cli import main


@pytest.fixture
def env(fake_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """ホームとログの置き場所を仮のフォルダに向け、設定ファイルのパスを返す。"""
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    config = tmp_path / "config.toml"
    config.write_text(f"backup_dir = '{tmp_path / 'dest'}'\nkeep = 2\n", encoding="utf-8")
    return config


def test_backup_end_to_end(env: Path, tmp_path: Path) -> None:
    assert main(["--config", str(env)]) == 0

    archives = list((tmp_path / "dest").iterdir())
    assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as zf:
        assert set(zf.namelist()) == EXPECTED_DEFAULT_ARCNAMES | {INFO_ARCNAME}
    log = tmp_path / "localappdata" / "claude-settings-backup" / "backup.log"
    assert "バックアップしました" in log.read_text(encoding="utf-8")


def test_dry_run_writes_nothing(
    env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--config", str(env), "--dry-run"]) == 0

    assert not (tmp_path / "dest").exists()
    out = capsys.readouterr().out
    for name in EXPECTED_DEFAULT_ARCNAMES:
        assert name in out
    assert ".credentials.json" not in out


def test_command_line_overrides_config(env: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"

    assert main(["--config", str(env), "--dest", str(other)]) == 0

    assert len(list(other.iterdir())) == 1
    assert not (tmp_path / "dest").exists()


def test_invalid_keep_returns_error(env: Path, tmp_path: Path) -> None:
    assert main(["--config", str(env), "--keep", "0"]) == 1

    log = tmp_path / "localappdata" / "claude-settings-backup" / "backup.log"
    assert "バックアップに失敗しました" in log.read_text(encoding="utf-8")
