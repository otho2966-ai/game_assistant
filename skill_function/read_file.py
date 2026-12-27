# -*- coding: utf-8 -*-
"""读取文件 - 参数1=路径，返回文件内容"""

import sys
import os


def read_file(path):
    path = str(path).strip().lstrip('@')
    if not os.path.isfile(path):
        print(f"错误：文件不存在: {path}")
        return None
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        print(f"读取文件: {path} ({len(content)} 字符)")
        print(f"RETURN:{content}")
        return content
    except Exception as e:
        print(f"读取文件失败: {e}")
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python read_file.py <path>")
        sys.exit(1)
    sys.exit(0 if read_file(sys.argv[1]) is not None else 1)
