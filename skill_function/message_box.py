# -*- coding: utf-8 -*-
"""弹窗提示 - 参数1=内容，参数2=标题"""

import sys
import ctypes


def message_box(text, title="提示"):
    try:
        ctypes.windll.user32.MessageBoxW(0, str(text), str(title), 0x40)
        print(f"已弹窗: {text}")
        return True
    except Exception as e:
        print(f"弹窗失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python message_box.py <text> [title]")
        sys.exit(1)
    ok = message_box(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "提示")
    sys.exit(0 if ok else 1)
