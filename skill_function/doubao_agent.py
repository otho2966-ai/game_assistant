# -*- coding: utf-8 -*-
"""豆包 Agent 按钮 - 把这套「豆包当大脑 + 本机当手脚」的闭环包成一个按钮。

参数：
  1 task       自然语言任务（必填）
  2 workspace  工作区（可空）
  3 max_steps  最大步数（可空）
  4 route      code | qa（默认 code）
  5 readonly   yes | no（默认 no）
  6 json       yes | no（默认 no）
返回：final 回答（即 Agent 的最终文字）
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main(argv):
    task = argv[0] if argv else ""
    if not task.strip():
        print("错误：参数1 任务为空")
        print("RETURN:")
        return 1
    workspace = argv[1] if len(argv) > 1 and argv[1] else None
    max_steps = int(float(argv[2])) if len(argv) > 2 and argv[2] else None
    route = argv[3] if len(argv) > 3 and argv[3] in ("qa", "code") else "code"
    readonly = len(argv) > 4 and str(argv[4]).lower() in ("yes", "1", "true")
    as_json = len(argv) > 5 and str(argv[5]).lower() in ("yes", "1", "true")

    from doubao_bot.agent_core import agent_loop

    def log(msg):
        print(msg, file=sys.stderr, flush=True)

    result = agent_loop(task, workspace=workspace, max_steps=max_steps,
                        route=route, readonly=readonly, logger=log)
    content = str(result.get("content") or "")
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(content)
    print("RETURN:" + content)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
