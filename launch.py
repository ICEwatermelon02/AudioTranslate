"""PyInstaller 入口。

audio_translate 内部用相对导入，必须作为包导入；直接打包 main.py 会失败，
所以单独放一个脚本，只负责把 main() 拉起来。
"""

import sys

from audio_translate.main import main

if __name__ == "__main__":
    sys.exit(main())
