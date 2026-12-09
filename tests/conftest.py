import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

# 仮のホームフォルダに置くファイル(ホームからの相対パス → 中身)
FAKE_HOME_FILES: dict[str, str] = {
    ".claude.json": '{"mcpServers": {}}',
    ".claude/.credentials.json": '{"token": "secret"}',
    ".claude/CLAUDE.md": "# global",
    ".claude/settings.json": '{"model": "opus"}',
    ".claude/history.jsonl": '{"display": "hello"}\n',
    ".claude/stats-cache.json": "{}",
    ".claude/cache/x.json": "{}",
    ".claude/file-history/abc/1.txt": "old",
    ".claude/skills/my-skill/SKILL.md": "skill",
    ".claude/skills/my-skill/scripts/run.py": "print('hi')",
    ".claude/skills/my-skill/scripts/__pycache__/run.cpython-314.pyc": "bytecode",
    ".claude/skills/.trash/old-skill/SKILL.md": "deleted",
    ".claude/skills/synced/remote-skill/SKILL.md": "synced",
    ".claude/agents/reviewer.md": "agent",
    ".claude/plugins/known_marketplaces.json": "{}",
    ".claude/plugins/marketplaces/foo/plugin.json": "{}",
    ".claude/projects/c--proj/memory/MEMORY.md": "- [fact](fact.md)",
    ".claude/projects/c--proj/memory/fact.md": "fact",
    ".claude/projects/c--proj/abc.jsonl": '{"type": "user"}\n',
    ".claude/projects/c--other/def.jsonl": '{"type": "user"}\n',
    ".claude/hooks/statusline.py": "print('status')",
    ".claude/hooks/lib/util.py": "x = 1",
}

# 既定の設定でバックアップされるべきもの
EXPECTED_DEFAULT_ARCNAMES: set[str] = {
    ".claude.json",
    ".claude/CLAUDE.md",
    ".claude/settings.json",
    ".claude/skills/my-skill/SKILL.md",
    ".claude/skills/my-skill/scripts/run.py",
    ".claude/agents/reviewer.md",
    ".claude/plugins/known_marketplaces.json",
    ".claude/projects/c--proj/memory/MEMORY.md",
    ".claude/projects/c--proj/memory/fact.md",
}


@pytest.fixture
def fake_home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    for rel, content in FAKE_HOME_FILES.items():
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return home


@pytest.fixture(autouse=True)
def _close_log_handlers() -> Iterator[None]:
    # Windows では開いたままのログファイルを消せないので、テストのあとで閉じる
    yield
    logger = logging.getLogger("claude_settings_backup")
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
