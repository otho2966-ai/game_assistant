# -*- coding: utf-8 -*-
"""按下按键（不松开）- 参数1=按键名"""

import sys
import pyautogui


def key_down(key):
    try:
        pyautogui.keyDown(str(key))
        print(f"按下: {key}")
        return True
    except Exception as e:
        print(f"按下失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python key_down.py <key>")
        sys.exit(1)
    sys.exit(0 if key_down(sys.argv[1]) else 1)
