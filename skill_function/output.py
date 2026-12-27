# -*- coding: utf-8 -*-
"""
输出功能 - 把内容打印到运行日志
"""

import sys


def output(text):
    """输出文本（可引用变量，如 $hwnd）"""
    print(text)
    return True


if __name__ == "__main__":
    value = sys.argv[1] if len(sys.argv) > 1 else ""
    output(value)
