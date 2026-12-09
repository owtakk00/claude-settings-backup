"""Claude Code の設定(~/.claude)のうち、自分で作ったものだけを zip にバックアップする。"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("claude-settings-backup")
except PackageNotFoundError:  # パッケージとしてインストールせずに動かしたとき
    __version__ = "0.0.0"
