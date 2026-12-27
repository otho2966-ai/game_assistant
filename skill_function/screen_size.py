# -*- coding: utf-8 -*-
"""获取屏幕尺寸 - 返回 (width,height)"""

import sys
import pyautogui


def screen_size():
    w, h = pyautogui.size()
    print(f"屏幕尺寸: {w}x{h}")
    print(f"RETURN:({w}, {h})")
    return w, h


if __name__ == "__main__":
    screen_size()
