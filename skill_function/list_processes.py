# -*- coding: utf-8 -*-
"""进程列表 - 参数1=数量（可选，默认40，按内存降序）"""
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

from doubao_bot.pcsense import list_processes


def main(argv):
    top = int(float(argv[0])) if argv and argv[0] else 40
    res = list_processes(top)
    if res.get("error"):
        print("错误：" + str(res["error"]))
        print("RETURN:")
        return 1
    print(json.dumps(res.get("processes"), ensure_ascii=False, indent=2))
    print("RETURN:ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
