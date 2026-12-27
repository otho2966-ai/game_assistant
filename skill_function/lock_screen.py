# -*- coding: utf-8 -*-
"""锁屏 - 锁定当前 Windows 桌面"""

import sys
import ctypes


def lock_screen():
    try:
        ctypes.windll.user32.LockWorkStation()
        print("已锁屏")
        return True
    except Exception as e:
        print(f"锁屏失败: {e}")
        return False


if __name__ == "__main__":
    sys.exit(0 if lock_screen() else 1)
