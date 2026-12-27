# -*- coding: utf-8 -*-
"""网页搜索 - 参数1=关键词，参数2=最大字符（可选）"""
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

from doubao_bot.pcsense import web_search


def main(argv):
    query = argv[0] if argv else ""
    max_chars = int(float(argv[1])) if len(argv) > 1 and argv[1] else 8000
    if not query.strip():
        print("错误：参数1 搜索关键词为空")
        print("RETURN:")
        return 1
    res = web_search(query, max_chars=max_chars)
    if res.get("error"):
        print("错误：" + str(res["error"]))
        print("RETURN:")
        return 1
    print("引擎: " + str(res.get("engine")))
    print((res.get("text") or "").strip())
    print("RETURN:ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
