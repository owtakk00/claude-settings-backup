"""バックアップの設定を TOML ファイルから読む。"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BACKUP_DIR = Path(r"G:\マイドライブ\Backups\Claude")
"""設定ファイルで指定がないときの保存先。"""

DEFAULT_KEEP = 30
"""設定ファイルで指定がないときに残す zip の数。"""

KNOWN_KEYS = frozenset({"backup_dir", "keep", "include_history", "extra_paths"})
"""設定ファイルに書ける項目。"""


class ConfigError(Exception):
    """設定の値が正しくないときに送出する。"""


@dataclass(frozen=True)
class Config:
    """バックアップの設定。

    Attributes:
        backup_dir: zip を置くフォルダ。
        keep: 残す zip の数。1以上。
        include_history: history.jsonl(プロンプト履歴)を含めるか。
        extra_paths: 追加で含めるファイル・フォルダ。~/.claude からの相対パス。
    """

    backup_dir: Path = DEFAULT_BACKUP_DIR
    keep: int = DEFAULT_KEEP
    include_history: bool = False
    extra_paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """値を検証する。

        Raises:
            ConfigError: keep が1未満のとき。
        """
        if self.keep < 1:
            raise ConfigError(f"keep は1以上にしてください: {self.keep}")


def load_config(path: Path) -> Config:
    """TOML ファイルから設定を読む。書かれていない項目は既定値にする。

    Args:
        path: 設定ファイルのパス。

    Returns:
        読み込んだ設定。

    Raises:
        FileNotFoundError: 設定ファイルが無いとき。
        ConfigError: TOML として読めないとき、知らない項目があるとき、値の型が違うとき。
    """
    with path.open("rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"{path}: TOML として読めません: {e}") from e

    unknown = sorted(set(data) - KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{path}: 知らない設定項目があります: {', '.join(unknown)}")

    backup_dir = data.get("backup_dir", str(DEFAULT_BACKUP_DIR))
    if not isinstance(backup_dir, str) or not backup_dir:
        raise ConfigError(f"{path}: backup_dir は空でない文字列にしてください")

    keep = data.get("keep", DEFAULT_KEEP)
    if not isinstance(keep, int) or isinstance(keep, bool):
        raise ConfigError(f"{path}: keep は整数にしてください")

    include_history = data.get("include_history", False)
    if not isinstance(include_history, bool):
        raise ConfigError(f"{path}: include_history は true か false にしてください")

    extra_paths = data.get("extra_paths", [])
    if not isinstance(extra_paths, list) or not all(isinstance(p, str) for p in extra_paths):
        raise ConfigError(f"{path}: extra_paths は文字列の配列にしてください")

    return Config(
        backup_dir=expand_path(backup_dir),
        keep=keep,
        include_history=include_history,
        extra_paths=tuple(extra_paths),
    )


def expand_path(value: str) -> Path:
    """パスの中の ~ と環境変数を展開する。

    Args:
        value: 展開するパス。

    Returns:
        展開したパス。
    """
    return Path(os.path.expandvars(os.path.expanduser(value)))
