# -*- coding: utf-8 -*-
"""获取鼠标位置 - 返回 (x,y)"""

import sys
import pyautogui


def get_mouse_pos():
    x, y = pyautogui.position()
    print(f"鼠标位置: ({x}, {y})")
    print(f"RETURN:({x}, {y})")
    return x, y


if __name__ == "__main__":
    get_mouse_pos()
