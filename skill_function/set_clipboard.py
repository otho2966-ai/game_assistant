# -*- coding: utf-8 -*-
"""复制到剪贴板 - 参数1=文本"""

import sys
import win32clipboard
import win32con


def set_clipboard(text):
    try:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(str(text), win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        print("已复制到剪贴板")
        return True
    except Exception as e:
        print(f"写入剪贴板失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python set_clipboard.py <text>")
        sys.exit(1)
    sys.exit(0 if set_clipboard(sys.argv[1]) else 1)
