from pathlib import Path

import pytest

from claude_settings_backup.config import DEFAULT_BACKUP_DIR, Config, ConfigError, load_config


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_all_keys(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        "backup_dir = 'D:\\Backups'\nkeep = 5\ninclude_history = true\nextra_paths = ['hooks']\n",
    )

    assert load_config(path) == Config(
        backup_dir=Path("D:\\Backups"), keep=5, include_history=True, extra_paths=("hooks",)
    )


def test_missing_keys_use_defaults(tmp_path: Path) -> None:
    assert load_config(write_config(tmp_path, "")) == Config(backup_dir=DEFAULT_BACKUP_DIR)


def test_environment_variables_are_expanded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BACKUP_ROOT", str(tmp_path))

    config = load_config(write_config(tmp_path, "backup_dir = '%BACKUP_ROOT%/claude'\n"))

    assert config.backup_dir == tmp_path / "claude"


@pytest.mark.parametrize(
    "text",
    [
        "backup_dri = 'D:\\Backups'\n",
        "keep = 0\n",
        "keep = '30'\n",
        "keep = true\n",
        "include_history = 'no'\n",
        "extra_paths = 'hooks'\n",
        "backup_dir = ''\n",
        "keep = \n",
    ],
)
def test_invalid_config(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, text))
