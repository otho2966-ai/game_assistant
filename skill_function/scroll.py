# -*- coding: utf-8 -*-
"""滚动滚轮 - 参数 clicks[,x,y]；clicks 正数向上、负数向下"""

import sys
import pyautogui


def scroll(clicks, x=None, y=None):
    try:
        if x not in (None, '') and y not in (None, ''):
            pyautogui.moveTo(int(float(x)), int(float(y)))
        pyautogui.scroll(int(float(clicks)))
        print(f"滚动滚轮: {int(float(clicks))}")
        return True
    except Exception as e:
        print(f"滚动失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python scroll.py <clicks> [x] [y]")
        sys.exit(1)
    ok = scroll(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None,
                sys.argv[3] if len(sys.argv) > 3 else None)
    sys.exit(0 if ok else 1)
