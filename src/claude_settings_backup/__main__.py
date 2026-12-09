"""`python -m claude_settings_backup` で実行するための入口。"""

import sys

from claude_settings_backup.cli import main

if __name__ == "__main__":
    sys.exit(main())
