"""コマンドラインから実行するときの入口。"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import replace
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from claude_settings_backup import __version__
from claude_settings_backup.archive import create_archive, rotate_archives
from claude_settings_backup.collect import collect_entries
from claude_settings_backup.config import Config, expand_path, load_config

logger = logging.getLogger("claude_settings_backup")

DEFAULT_CONFIG_PATH = Path("config.toml")
"""--config を指定しないときに読む設定ファイル(今いるフォルダからの相対パス)。"""

LOG_FILE_NAME = "backup.log"
LOG_MAX_BYTES = 1_000_000
LOG_BACKUP_COUNT = 3
LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


def main(argv: list[str] | None = None) -> int:
    """バックアップを1回行う。

    Args:
        argv: コマンドライン引数。None なら sys.argv を使う。

    Returns:
        終了コード。成功は0、失敗は1。
    """
    args = build_parser().parse_args(argv)
    setup_logging(default_log_dir(), verbose=args.verbose)
    try:
        return run(args)
    except Exception:
        logger.exception("バックアップに失敗しました")
        return 1


def build_parser() -> argparse.ArgumentParser:
    """コマンドライン引数の定義を作る。

    Returns:
        引数のパーサー。
    """
    parser = argparse.ArgumentParser(
        prog="claude-settings-backup",
        description="~/.claude のうち自分で作った設定だけを、日付つきの zip にバックアップする。",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help=f"設定ファイル(既定: ./{DEFAULT_CONFIG_PATH}。無ければ組み込みの既定値を使う)",
    )
    parser.add_argument("--dest", help="zip を置くフォルダ(設定ファイルの backup_dir より優先)")
    parser.add_argument("--keep", type=int, help="残す zip の数(設定ファイルの keep より優先)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="バックアップするファイルの一覧を出すだけで、何も書き込まない",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="詳しいログを出す")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def default_log_dir() -> Path:
    r"""ログを書くフォルダを返す。

    Returns:
        %LOCALAPPDATA%\claude-settings-backup。
    """
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "claude-settings-backup"


def setup_logging(log_dir: Path, verbose: bool) -> None:
    """ログをファイルと標準エラー出力に出すよう設定する。

    タスクスケジューラからコンソールなしで実行したときは、標準エラー出力が無いので
    ファイルにだけ出す。

    Args:
        log_dir: ログファイルを置くフォルダ。無ければ作る。
        verbose: True なら DEBUG 以上、False なら INFO 以上を出す。
    """
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    formatter = logging.Formatter(LOG_FORMAT)

    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)


def resolve_config(args: argparse.Namespace) -> Config:
    """設定ファイルを読み、コマンドライン引数で上書きする。

    Args:
        args: コマンドライン引数。

    Returns:
        使う設定。

    Raises:
        FileNotFoundError: --config で指定した設定ファイルが無いとき。
        ConfigError: 設定の値が正しくないとき。
    """
    if args.config is not None:
        config = load_config(args.config)
    elif DEFAULT_CONFIG_PATH.is_file():
        config = load_config(DEFAULT_CONFIG_PATH)
    else:
        config = Config()
    if args.dest is not None:
        config = replace(config, backup_dir=expand_path(args.dest))
    if args.keep is not None:
        config = replace(config, keep=args.keep)
    return config


def run(args: argparse.Namespace) -> int:
    """設定を読んでバックアップを行う。

    Args:
        args: コマンドライン引数。

    Returns:
        終了コード。成功は0、バックアップするファイルが無いときは1。

    Raises:
        Exception: 設定の誤り、保存先が使えない、zip を書けないなど、失敗したとき。
    """
    config = resolve_config(args)
    home = Path.home()
    entries = collect_entries(home, config)
    if not entries:
        logger.error("バックアップするファイルが1つもありません: %s", home)
        return 1

    if args.dry_run:
        total_bytes = 0
        for entry in entries:
            print(entry.arcname)
            total_bytes += entry.source.stat().st_size
        print(
            f"{len(entries)} 個のファイル(合計 {total_bytes / 1024:.1f} KB)。"
            f"保存先: {config.backup_dir}(残す数: {config.keep})"
        )
        return 0

    result = create_archive(entries, config.backup_dir, home, datetime.now())
    logger.info("バックアップしました: %s(%d 個のファイル)", result.path, result.file_count)
    if result.skipped:
        logger.warning("読めずに飛ばしたファイル: %s", ", ".join(result.skipped))
    for path in rotate_archives(config.backup_dir, config.keep):
        logger.info("古いバックアップを削除しました: %s", path.name)
    return 0
