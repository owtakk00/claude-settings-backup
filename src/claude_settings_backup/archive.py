"""zip を作り、古い zip を消す。"""

from __future__ import annotations

import json
import logging
import re
import socket
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from claude_settings_backup import __version__
from claude_settings_backup.collect import BackupEntry

logger = logging.getLogger(__name__)

ARCHIVE_PREFIX = "claude-backup_"
"""zip のファイル名の頭につける文字列。"""

ARCHIVE_NAME_PATTERN = re.compile(r"^claude-backup_\d{8}-\d{6}\.zip$")
"""このスクリプトが作った zip の名前。古いものを消すときは、この名前のものにしか触らない。"""

PARTIAL_SUFFIX = ".part"
"""書きかけの zip につける拡張子。"""

INFO_ARCNAME = "BACKUP_INFO.json"
"""zip に入れる、バックアップについての情報のファイル名。"""

READ_ATTEMPTS = 3
"""ファイルを読むのに失敗したとき、何回まで読み直すか(最初の1回を含む)。"""


class BackupDestinationError(Exception):
    """保存先が使えないときに送出する。"""


class EmptyBackupError(Exception):
    """入れられたファイルが1つもないときに送出する。"""


@dataclass(frozen=True)
class ArchiveResult:
    """zip を作った結果。

    Attributes:
        path: 作った zip のパス。
        file_count: zip に入れたファイルの数(BACKUP_INFO.json を除く)。
        skipped: 読めずに飛ばしたファイルの、zip の中でのパス。
    """

    path: Path
    file_count: int
    skipped: tuple[str, ...]


def archive_name(now: datetime) -> str:
    """バックアップの zip のファイル名を作る。

    Args:
        now: バックアップした日時。

    Returns:
        `claude-backup_YYYYMMDD-HHMMSS.zip` の形のファイル名。
    """
    return f"{ARCHIVE_PREFIX}{now:%Y%m%d-%H%M%S}.zip"


def read_file_stable(path: Path, attempts: int = READ_ATTEMPTS, retry_delay: float = 1.0) -> bytes:
    """ファイルを読む。他のプロセスが書き込んでいる途中なら、少し待って読み直す。

    .json のファイルは、JSON として読めるかも確かめる。Claude Code が書き込んでいる
    途中の .claude.json を読んでしまうのを防ぐため。

    Args:
        path: 読むファイル。
        attempts: 何回まで読むか(最初の1回を含む)。1以上。
        retry_delay: 読み直すまでに待つ秒数。

    Returns:
        ファイルの中身。何回読んでも JSON として読めないときは、最後に読んだ中身を返す。

    Raises:
        ValueError: attempts が1未満のとき。
        OSError: 何回読んでもファイルを読めなかったとき。
    """
    if attempts < 1:
        raise ValueError(f"attempts は1以上にしてください: {attempts}")
    is_json = path.suffix.lower() == ".json"
    for attempt in range(1, attempts + 1):
        is_last = attempt == attempts
        try:
            data = path.read_bytes()
        except PermissionError:  # 他のプロセスが書き込み中でロックされている
            if is_last:
                raise
        else:
            if not is_json or _is_valid_json(data):
                return data
            if is_last:
                logger.warning("JSON として読めませんが、そのまま入れます: %s", path)
                return data
        time.sleep(retry_delay)
    raise AssertionError("ここには来ない")


def create_archive(
    entries: list[BackupEntry],
    dest_dir: Path,
    home: Path,
    now: datetime,
    retry_delay: float = 1.0,
) -> ArchiveResult:
    """ファイルを zip にまとめて保存先に置く。

    書きかけのファイルを同期されないよう、`.part` をつけた名前で書き終えてから名前を変える。
    失敗したときは書きかけのファイルを消す。

    Args:
        entries: zip に入れるファイル。
        dest_dir: zip を置くフォルダ。無ければ作る。
        home: ユーザーのホームフォルダ。BACKUP_INFO.json に書く。
        now: バックアップした日時。ファイル名と BACKUP_INFO.json に使う。
        retry_delay: ファイルを読み直すまでに待つ秒数。

    Returns:
        作った zip の情報。

    Raises:
        BackupDestinationError: 保存先のドライブが無いとき。
        FileExistsError: 同じ名前の zip がもうあるとき。
        EmptyBackupError: 入れられたファイルが1つもないとき。
        OSError: zip を書けなかったとき。
    """
    _prepare_dest_dir(dest_dir)
    final_path = dest_dir / archive_name(now)
    if final_path.exists():
        raise FileExistsError(f"同じ名前の zip がもうあります: {final_path}")
    part_path = final_path.with_name(final_path.name + PARTIAL_SUFFIX)

    file_count = 0
    skipped: list[str] = []
    try:
        with zipfile.ZipFile(part_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for entry in entries:
                try:
                    data = read_file_stable(entry.source, retry_delay=retry_delay)
                    info = zipfile.ZipInfo.from_file(
                        entry.source, entry.arcname, strict_timestamps=False
                    )
                except OSError as e:
                    logger.warning("読めなかったので飛ばします: %s (%s)", entry.source, e)
                    skipped.append(entry.arcname)
                    continue
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, data)
                file_count += 1
            if file_count == 0:
                raise EmptyBackupError("zip に入れられたファイルが1つもありません")
            zf.writestr(INFO_ARCNAME, _backup_info_json(home, now, file_count, skipped))
        part_path.replace(final_path)
    except BaseException:
        part_path.unlink(missing_ok=True)
        raise
    return ArchiveResult(path=final_path, file_count=file_count, skipped=tuple(skipped))


def rotate_archives(dest_dir: Path, keep: int) -> list[Path]:
    """新しい zip を keep 個だけ残して、古い zip を消す。

    このスクリプトが作った名前の zip と、途中で止まって残った書きかけのファイルだけを消す。
    ほかのファイルには触らない。

    Args:
        dest_dir: zip を置いているフォルダ。
        keep: 残す zip の数。1以上。

    Returns:
        消したファイルのパス。

    Raises:
        ValueError: keep が1未満のとき。
        OSError: ファイルを消せなかったとき。
    """
    if keep < 1:
        raise ValueError(f"keep は1以上にしてください: {keep}")
    files = [p for p in dest_dir.iterdir() if p.is_file()]
    archives = sorted(p for p in files if ARCHIVE_NAME_PATTERN.match(p.name))
    stale_parts = [
        p
        for p in files
        if p.name.endswith(PARTIAL_SUFFIX)
        and ARCHIVE_NAME_PATTERN.match(p.name.removesuffix(PARTIAL_SUFFIX))
    ]
    # 名前に日時が固定の桁数で入っているので、名前順に並べれば古い順になる
    to_delete = archives[:-keep] + sorted(stale_parts)
    for path in to_delete:
        path.unlink()
    return to_delete


def _prepare_dest_dir(dest_dir: Path) -> None:
    """保存先のフォルダを用意する。

    Args:
        dest_dir: zip を置くフォルダ。

    Raises:
        BackupDestinationError: 保存先のドライブが無いとき。
    """
    anchor = dest_dir.anchor
    if anchor and not Path(anchor).exists():
        raise BackupDestinationError(
            f"保存先のドライブが見つかりません: {anchor}"
            "(Google Drive などがまだつながっていない可能性があります)"
        )
    dest_dir.mkdir(parents=True, exist_ok=True)


def _is_valid_json(data: bytes) -> bool:
    """JSON として読めるかを返す。

    Args:
        data: 確かめるバイト列。

    Returns:
        JSON として読めれば True。
    """
    try:
        json.loads(data)
    except ValueError:  # UnicodeDecodeError も ValueError の仲間
        return False
    return True


def _backup_info_json(home: Path, now: datetime, file_count: int, skipped: list[str]) -> str:
    """BACKUP_INFO.json(zip に入れる、バックアップについての情報)の中身を作る。

    新しいPCで、古いユーザー名の入った絶対パスを書き換えるときの手がかりにする。

    Args:
        home: ユーザーのホームフォルダ。
        now: バックアップした日時。
        file_count: zip に入れたファイルの数。
        skipped: 読めずに飛ばしたファイル。

    Returns:
        JSON の文字列。
    """
    info = {
        "created_at": now.astimezone().isoformat(timespec="seconds"),
        "home": str(home),
        "hostname": socket.gethostname(),
        "file_count": file_count,
        "skipped": skipped,
        "tool_version": __version__,
    }
    return json.dumps(info, ensure_ascii=False, indent=2) + "\n"
