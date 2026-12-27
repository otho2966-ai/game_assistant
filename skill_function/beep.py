# -*- coding: utf-8 -*-
"""蜂鸣提示 - 参数1=频率Hz(默认800)，参数2=时长毫秒(默认300)"""

import sys
import winsound


def beep(freq=800, duration=300):
    try:
        winsound.Beep(int(float(freq)), int(float(duration)))
        print(f"蜂鸣: {freq}Hz {duration}ms")
        return True
    except Exception as e:
        print(f"蜂鸣失败: {e}")
        return False


if __name__ == "__main__":
    f = sys.argv[1] if len(sys.argv) > 1 else 800
    d = sys.argv[2] if len(sys.argv) > 2 else 300
    sys.exit(0 if beep(f, d) else 1)
