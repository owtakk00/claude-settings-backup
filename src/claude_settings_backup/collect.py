"""バックアップするファイル(ホワイトリスト)を列挙する。

ホワイトリストに載っているものだけを集める。ログイン情報やキャッシュ、会話の記録など、
載っていないものは入らない。何を入れるかを変えるときは、このファイルの定数を書き換える。
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from claude_settings_backup.config import Config, ConfigError

logger = logging.getLogger(__name__)

CLAUDE_DIR_NAME = ".claude"
"""ホーム直下にある Claude Code の設定フォルダの名前。"""

CLAUDE_JSON_NAME = ".claude.json"
"""ホーム直下にある設定ファイル(user スコープの MCP サーバー、プロジェクトの信頼設定など)。"""

SINGLE_FILES: tuple[str, ...] = (
    "CLAUDE.md",
    "settings.json",
    "keybindings.json",
    "plugins/installed_plugins.json",
    "plugins/known_marketplaces.json",
)
"""そのまま入れるファイル。~/.claude からの相対パス。"""

WHOLE_DIRS: tuple[str, ...] = (
    "skills",
    "commands",
    "agents",
    "rules",
    "output-styles",
    "workflows",
    "themes",
    "agent-memory",
)
"""中身をすべて入れるフォルダ。~/.claude からの相対パス。"""

SKIPPED_SUBDIRS: dict[str, frozenset[str]] = {
    # .trash は削除したスキル、synced は claude.ai から同期したスキル(ログインすれば戻る)
    "skills": frozenset({".trash", "synced"}),
}
"""WHOLE_DIRS のフォルダごとに、直下で除外するフォルダ。"""

SKIPPED_DIR_NAMES = frozenset({"__pycache__"})
"""どの深さにあっても除外するフォルダ。"""

PROJECTS_DIR = "projects"
"""プロジェクトごとのフォルダが並ぶフォルダ。この中の memory フォルダだけを入れる。"""

MEMORY_DIR_NAME = "memory"
"""プロジェクトごとの自動メモリのフォルダの名前。"""

HISTORY_FILE = "history.jsonl"
"""プロンプト履歴。設定で include_history を true にしたときだけ入れる。"""

FORBIDDEN_FILE_NAMES = frozenset({".credentials.json"})
"""どこにあっても、extra_paths に書いても、必ず除外するファイル(ログイン情報)。"""


@dataclass(frozen=True)
class BackupEntry:
    """バックアップする1つのファイル。

    Attributes:
        source: 元のファイルのパス。
        arcname: zip の中でのパス。ホームからの相対パスを / 区切りで表したもの。
    """

    source: Path
    arcname: str


def collect_entries(home: Path, config: Config) -> list[BackupEntry]:
    """ホワイトリストに載っていて、実際にあるファイルを列挙する。

    Args:
        home: ユーザーのホームフォルダ。
        config: バックアップの設定。

    Returns:
        バックアップするファイル。zip の中のパスの順に並べ、重複は除く。

    Raises:
        ConfigError: extra_paths にホームの外を指すパスがあるとき。
    """
    claude_dir = home / CLAUDE_DIR_NAME

    candidates: list[Path] = [home / CLAUDE_JSON_NAME]
    candidates.extend(claude_dir / rel for rel in SINGLE_FILES)
    for rel in WHOLE_DIRS:
        candidates.extend(_walk_files(claude_dir / rel, SKIPPED_SUBDIRS.get(rel, frozenset())))
    candidates.extend(_memory_files(claude_dir / PROJECTS_DIR))
    if config.include_history:
        candidates.append(claude_dir / HISTORY_FILE)
    for rel in config.extra_paths:
        candidates.extend(_expand_extra_path(home, claude_dir, rel))

    entries: dict[str, BackupEntry] = {}
    for path in candidates:
        if path.name in FORBIDDEN_FILE_NAMES:
            if path.exists():
                logger.warning("ログイン情報なので除外します: %s", path)
            continue
        if not path.is_file():
            logger.debug("無いので飛ばします: %s", path)
            continue
        arcname = path.relative_to(home).as_posix()
        entries.setdefault(arcname, BackupEntry(source=path, arcname=arcname))
    return sorted(entries.values(), key=lambda entry: entry.arcname)


def _walk_files(root: Path, skipped_top_dirs: frozenset[str]) -> Iterator[Path]:
    """フォルダの中のファイルを、下の階層まですべて列挙する。

    Args:
        root: 列挙するフォルダ。無ければ何も返さない。
        skipped_top_dirs: root の直下で除外するフォルダの名前。

    Yields:
        見つかったファイルのパス。
    """
    if not root.is_dir():
        logger.debug("無いので飛ばします: %s", root)
        return
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        skipped = SKIPPED_DIR_NAMES | skipped_top_dirs if current == root else SKIPPED_DIR_NAMES
        # os.walk はこのリストを書き換えると、その下に降りなくなる
        dirnames[:] = sorted(d for d in dirnames if d not in skipped)
        for filename in sorted(filenames):
            yield current / filename


def _memory_files(projects_dir: Path) -> Iterator[Path]:
    """各プロジェクトのフォルダにある memory フォルダの中身だけを列挙する。

    会話の記録(*.jsonl)などは入れない。

    Args:
        projects_dir: ~/.claude/projects のパス。

    Yields:
        memory フォルダの中のファイルのパス。
    """
    if not projects_dir.is_dir():
        return
    for project in sorted(p for p in projects_dir.iterdir() if p.is_dir()):
        yield from _walk_files(project / MEMORY_DIR_NAME, frozenset())


def _expand_extra_path(home: Path, claude_dir: Path, rel: str) -> list[Path]:
    """extra_paths の1項目を、ファイルのパスの一覧にする。

    Args:
        home: ユーザーのホームフォルダ。
        claude_dir: ~/.claude のパス。
        rel: ~/.claude からの相対パス。フォルダなら中身をすべて入れる。

    Returns:
        ファイルのパスの一覧。フォルダでなければ、そのパス1つだけ。

    Raises:
        ConfigError: パスがホームの外を指すとき。
    """
    path = Path(os.path.normpath(claude_dir / rel))
    if not path.is_relative_to(home):
        raise ConfigError(f"extra_paths にはホームの中のパスを書いてください: {rel}")
    if path.is_dir():
        return list(_walk_files(path, frozenset()))
    return [path]
