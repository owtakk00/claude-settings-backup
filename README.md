# claude-settings-backup

Claude Code の設定フォルダ(`~/.claude`)から、自分で作ったものだけを日付つきの zip にバックアップする Python スクリプト。新しい PC への移行と、定期的なバックアップに使う。

- 入れるものはホワイトリストで決める。ログイン情報(`.credentials.json`)、キャッシュ、会話の記録は入らない
- 実行するたびに `claude-backup_YYYYMMDD-HHMMSS.zip` を1つ作り、新しいものから決めた数だけ残す
- タスクスケジューラに登録して、毎日とログオン時に自動で実行する

## バックアップするもの

`~/.claude` の中:

| パス | 中身 |
| --- | --- |
| `CLAUDE.md` | すべてのプロジェクトに共通の指示 |
| `settings.json` | 権限ルール、hooks、env、既定のモデル |
| `keybindings.json` | キーの割り当て |
| `skills/` | 自作のスキル(`.trash/` と、claude.ai から同期している `synced/` は除く) |
| `commands/` `agents/` `rules/` `output-styles/` `workflows/` `themes/` | 自作のコマンド、サブエージェントなど |
| `agent-memory/` | `memory: user` のサブエージェントの記憶 |
| `projects/*/memory/` | 各プロジェクトの自動メモリ(会話の記録 `*.jsonl` は入らない) |
| `plugins/installed_plugins.json` `plugins/known_marketplaces.json` | インストールしたプラグインとマーケットプレイスの記録(本体は入れ直す) |

`~/.claude` の外: `~/.claude.json`(user スコープの MCP サーバー、プロジェクトの信頼設定、UI の設定、アカウント情報)

`history.jsonl`(プロンプト履歴)は既定では入れない。入れるものを変えるには、[collect.py](src/claude_settings_backup/collect.py) の定数を書き換える。

zip の中のパスはホームからの相対パス(`.claude/...`、`.claude.json`)になっている。`BACKUP_INFO.json` には、作った日時、元のホームのパス、PC 名、入れたファイルの数が入っている。

## 準備

[uv](https://docs.astral.sh/uv/) を入れておく。

```powershell
git clone https://github.com/owtakk00/claude-settings-backup.git
cd claude-settings-backup
uv sync
```

## 設定

[config.toml](config.toml) に書く。パスには `~` と `%USERPROFILE%` のような環境変数が使える。

| 項目 | 既定値 | 意味 |
| --- | --- | --- |
| `backup_dir` | `G:\マイドライブ\Backups\Claude` | zip を置くフォルダ。無ければ作る(ドライブそのものが無ければエラーにする) |
| `keep` | `30` | 残す zip の数 |
| `include_history` | `false` | `history.jsonl` を入れるか |
| `extra_paths` | `[]` | 追加で入れるファイル・フォルダ(`~/.claude` からの相対パス)。hooks や statusline 用に自分で置いたスクリプトなど |

毎日の実行とログオン時の実行で1日に2個できることがあるので、30個はおよそ2〜4週間分になる。

## 使い方

```powershell
# 何が入るかを確かめる(何も書き込まない)
uv run claude-settings-backup --dry-run

# バックアップする
uv run claude-settings-backup

# 保存先や残す数を、その回だけ変える
uv run claude-settings-backup --dest D:\tmp\claude --keep 5
```

ログは `%LOCALAPPDATA%\claude-settings-backup\backup.log` に書く。失敗したときは終了コード1を返す。

### タスクスケジューラに登録する

```powershell
.\scripts\register_task.ps1                  # 毎日 12:00 と、ログオンの5分後
.\scripts\register_task.ps1 -DailyAt 21:00   # 時刻を変える
Start-ScheduledTask -TaskName ClaudeSettingsBackup   # すぐに試す
Get-ScheduledTaskInfo -TaskName ClaudeSettingsBackup # LastTaskResult が 0 なら成功
Unregister-ScheduledTask -TaskName ClaudeSettingsBackup -Confirm:$false  # やめる
```

- 決まった時刻に PC が動いていなかったときは、次に起動したあとで実行する
- ログオン時は Google Drive がつながるのを待つため、少し遅らせる
- `uvw.exe`(コンソール窓を出さない uv)から実行するので、窓は開かない
- リポジトリを別の場所に移したら、登録し直す

## 新しい PC へ戻す

1. Claude Code を入れて `/login` する(ログイン情報はバックアップに入っていない)。claude.ai から同期しているスキル・プラグインは、ログインすれば戻る
2. 一番新しい zip を、適当なフォルダに展開する
3. `.claude/` の中身を `%USERPROFILE%\.claude\` にコピーする
4. 自動メモリのフォルダ名はプロジェクトのパスから作られる(例: `C--Users-<username>-src-myrepo`)。パスが変わったら、新しい PC でそのプロジェクトを一度 Claude Code で開き、新しくできた `projects\<フォルダ>\` に `memory\` を移す
5. `settings.json` の hooks・statusLine と、`.claude.json` の MCP 設定にある絶対パス(旧ユーザー名、Python・uv・node の実行ファイルのパス)を書き換え、必要なツールを新しい PC に入れる。旧ホームのパスは `BACKUP_INFO.json` の `home` でわかる
6. `.claude.json` は上書きしない。新しい PC のファイルに、`mcpServers` の部分だけを統合する
7. `plugins/known_marketplaces.json` と `installed_plugins.json` を見ながら、マーケットプレイスを追加し直し、プラグインを入れ直す
8. `settings.json` の `env` に API キーを書いているなら、バックアップ先の管理に気をつける

## 開発

```powershell
uv run pytest
uv run ruff check
uv run ruff format --check
```
