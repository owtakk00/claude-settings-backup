# claude-settings-backup

~/.claude のうち自分で作ったものだけを、日付つき zip にバックアップするスクリプト。使い方と復元の手順は README.md にある。

## 開発
- 環境は uv で管理する。テストは `uv run pytest`、lint は `uv run ruff check` と `uv run ruff format --check`
- コードは python-conventions スキルに従う。docstring は日本語で書くため、ruff の D415 は無効にしている
- 何をバックアップするか(ホワイトリスト)は `src/claude_settings_backup/collect.py` の定数で決める。変えたら `tests/conftest.py` の `FAKE_HOME_FILES` と `EXPECTED_DEFAULT_ARCNAMES` も直す
- `scripts/register_task.ps1` は Windows PowerShell 5.1 でも動くよう、BOM つき UTF-8 で保存し、PowerShell 7 だけの構文(`?.` など)を使わない
- テストで実際の `~/.claude` や `G:\` に書き込まない。ホームは tmp_path に作り、`USERPROFILE`・`LOCALAPPDATA` を差し替える(`tests/test_cli.py` を参照)
