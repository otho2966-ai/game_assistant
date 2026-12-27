# -*- coding: utf-8 -*-
"""松开按键 - 参数1=按键名"""

import sys
import pyautogui


def key_up(key):
    try:
        pyautogui.keyUp(str(key))
        print(f"松开: {key}")
        return True
    except Exception as e:
        print(f"松开失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python key_up.py <key>")
        sys.exit(1)
    sys.exit(0 if key_up(sys.argv[1]) else 1)
