# -*- coding: utf-8 -*-
"""读取剪贴板 - 返回文本"""

import sys
import win32clipboard


def get_clipboard():
    text = ""
    try:
        win32clipboard.OpenClipboard()
        try:
            if win32clipboard.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
                text = win32clipboard.GetClipboardData(13)
        finally:
            win32clipboard.CloseClipboard()
    except Exception as e:
        print(f"读取剪贴板失败: {e}")
        return None
    print(f"剪贴板: {text}")
    print(f"RETURN:{text}")
    return text


if __name__ == "__main__":
    get_clipboard()
