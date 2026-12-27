# -*- coding: utf-8 -*-
"""组合键 - 参数1=按键组合，如 ctrl,c 或 alt,f4"""

import sys
import pyautogui


def hotkey(keys):
    keys = [k.strip() for k in str(keys).split(',') if k.strip()]
    if not keys:
        print("错误：未指定按键组合")
        return False
    try:
        pyautogui.hotkey(*keys)
        print(f"组合键: {'+'.join(keys)}")
        return True
    except Exception as e:
        print(f"组合键失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python hotkey.py <key1,key2,...>")
        print("示例: python hotkey.py ctrl,c")
        sys.exit(1)
    sys.exit(0 if hotkey(sys.argv[1]) else 1)
