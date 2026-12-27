# -*- coding: utf-8 -*-
"""独立豆包 Agent：豆包当脑子，Python 当手和眼睛。

用法：
  python -m doubao_bot.agent "列出 D:/code/game_assistant 下最近修改的 10 个文件"
  python -m doubao_bot.agent "读取 teacher_answer.md 前 20 行，并总结"
  python -m doubao_bot.agent --workspace D:/tmp/ws --readonly "看看当前目录结构"
  python -m doubao_bot.agent --json "在 workspace 创建 hello.py 并运行"
"""
from __future__ import annotations

import argparse
import json
import sys

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from .agent_core import agent_loop, classify_output, load_agent_config


def _progress(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="豆包 Agent（本地文件/命令/屏幕 OCR）")
    p.add_argument("task", nargs="+", help="要完成的任务")
    p.add_argument("--workspace", default="", help="工作目录，默认 agent_config.json 的 workspace")
    p.add_argument("--max-steps", type=int, default=0)
    p.add_argument("--route", choices=["qa", "code"], default="code",
                   help="用哪个专用话题：qa=答题专用，code=编程专用")
    p.add_argument("--readonly", action="store_true", help="禁止 write_file 写入")
    p.add_argument("--quiet", "-q", action="store_true", help="不打印中间步骤")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    task = " ".join(args.task).strip()
    if not task:
        print("错误：任务为空", file=sys.stderr)
        return 2
    cfg = load_agent_config()
    logger = None if args.quiet else _progress
    result = agent_loop(task,
                        workspace=args.workspace or str(cfg.get("workspace") or ""),
                        max_steps=args.max_steps or None,
                        route=args.route,
                        readonly=bool(args.readonly),
                        logger=logger or (lambda m: None))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    content = str(result.get("content") or "")
    tuples = result.get("tuples") or classify_output(content)
    print(content)
    if tuples:
        print("\n--- 分类 ---", file=sys.stderr)
        for i, part in enumerate(tuples, 1):
            kind = part.get("kind")
            if kind == "code":
                print(f"[{i}] code({part.get('language') or '?'}): {len(part.get('code') or '')} chars", file=sys.stderr)
            else:
                print(f"[{i}] text: {str(part.get('text') or '')[:120]}", file=sys.stderr)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
