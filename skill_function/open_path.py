# -*- coding: utf-8 -*-
"""打开文件/程序/文件夹 - 参数1=路径"""

import sys
import os


def open_path(path):
    path = str(path).strip().lstrip('@')
    if not os.path.exists(path):
        print(f"错误：路径不存在: {path}")
        return False
    try:
        os.startfile(path)
        print(f"已打开: {path}")
        return True
    except Exception as e:
        print(f"打开失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python open_path.py <path>")
        sys.exit(1)
    sys.exit(0 if open_path(sys.argv[1]) else 1)
