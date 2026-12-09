from pathlib import Path

import pytest
from conftest import EXPECTED_DEFAULT_ARCNAMES

from claude_settings_backup.collect import collect_entries
from claude_settings_backup.config import Config, ConfigError


def arcnames(home: Path, config: Config) -> set[str]:
    return {entry.arcname for entry in collect_entries(home, config)}


def test_default_whitelist(fake_home: Path) -> None:
    assert arcnames(fake_home, Config()) == EXPECTED_DEFAULT_ARCNAMES


def test_entries_point_to_source_files(fake_home: Path) -> None:
    entries = collect_entries(fake_home, Config())

    assert [e.arcname for e in entries] == sorted(e.arcname for e in entries)
    for entry in entries:
        assert entry.source == fake_home / entry.arcname


def test_include_history(fake_home: Path) -> None:
    result = arcnames(fake_home, Config(include_history=True))

    assert result == EXPECTED_DEFAULT_ARCNAMES | {".claude/history.jsonl"}


def test_extra_paths_file_and_dir(fake_home: Path) -> None:
    result = arcnames(fake_home, Config(extra_paths=("hooks", "CLAUDE.md", "missing.py")))

    assert result == EXPECTED_DEFAULT_ARCNAMES | {
        ".claude/hooks/statusline.py",
        ".claude/hooks/lib/util.py",
    }


def test_credentials_are_never_included(fake_home: Path) -> None:
    result = arcnames(fake_home, Config(extra_paths=(".credentials.json", ".")))

    assert ".claude/.credentials.json" not in result


def test_extra_path_outside_home_is_rejected(fake_home: Path) -> None:
    with pytest.raises(ConfigError):
        collect_entries(fake_home, Config(extra_paths=("../../outside",)))


def test_missing_claude_dir_returns_nothing(tmp_path: Path) -> None:
    assert collect_entries(tmp_path, Config()) == []
