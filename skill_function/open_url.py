# -*- coding: utf-8 -*-
"""打开网址 - 参数1=URL"""

import sys
import webbrowser


def open_url(url):
    url = str(url).strip()
    if not url:
        print("错误：未指定网址")
        return False
    try:
        webbrowser.open(url)
        print(f"已打开网址: {url}")
        return True
    except Exception as e:
        print(f"打开网址失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python open_url.py <url>")
        sys.exit(1)
    sys.exit(0 if open_url(sys.argv[1]) else 1)
