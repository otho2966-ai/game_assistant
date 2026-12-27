# -*- coding: utf-8 -*-
"""屏幕取色 - 参数 x,y，返回 (r,g,b)"""

import sys
import pyautogui


def get_pixel_color(x, y):
    try:
        r, g, b = pyautogui.pixel(int(float(x)), int(float(y)))
        print(f"像素 ({int(float(x))},{int(float(y))}) 颜色: ({r}, {g}, {b})")
        print(f"RETURN:({r}, {g}, {b})")
        return r, g, b
    except Exception as e:
        print(f"取色失败: {e}")
        return None


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python get_pixel_color.py <x> <y>")
        sys.exit(1)
    sys.exit(0 if get_pixel_color(sys.argv[1], sys.argv[2]) else 1)
