# -*- coding: utf-8 -*-
"""写入文件 - 参数 path,text[,mode]；mode=a 追加、w 覆盖(默认)"""

import sys
import os


def write_file(path, text, mode='w'):
    path = str(path).strip().lstrip('@')
    try:
        m = 'a' if str(mode).strip().lower() in ('a', 'append', '追加') else 'w'
        with open(path, m, encoding='utf-8') as f:
            f.write(str(text))
            if m == 'a':
                f.write("\n")
        print(f"已写入文件({m}): {path}")
        return True
    except Exception as e:
        print(f"写入文件失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python write_file.py <path> <text> [w|a]")
        sys.exit(1)
    ok = write_file(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'w')
    sys.exit(0 if ok else 1)
