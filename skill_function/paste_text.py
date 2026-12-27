# -*- coding: utf-8 -*-
"""粘贴文字 - 参数1=文本（支持中文，走剪贴板+Ctrl+V）"""

import sys
import time
import win32clipboard
import win32con
import pyautogui


def paste_text(text):
    try:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(str(text), win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        time.sleep(0.05)
        pyautogui.hotkey('ctrl', 'v')
        print(f"粘贴文字: {text}")
        return True
    except Exception as e:
        print(f"粘贴失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python paste_text.py <text>")
        sys.exit(1)
    sys.exit(0 if paste_text(sys.argv[1]) else 1)
