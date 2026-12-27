# -*- coding: utf-8 -*-
"""系统信息 - 硬件/系统/显卡/磁盘/已装软件（无参数）"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from doubao_bot.pcsense import system_info


def main(argv):
    res = system_info()
    if res.get("error"):
        print("错误：" + str(res["error"]))
        print("RETURN:")
        return 1
    print(json.dumps(res.get("info"), ensure_ascii=False, indent=2))
    print("RETURN:ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
