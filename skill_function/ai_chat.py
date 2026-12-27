# -*- coding: utf-8 -*-
"""与AI对话：把参数1~6组合成提示词，返回 AI 回答。

参数：
  1 content      对话内容/题目
  2 instruction  指令，例如“这道题的答案是什么？”
  3 constraint   输出限制，例如“只给出答案，不要任何分析”
  4 role         角色/系统提示（可选）
  5 output_mode  auto | letters | text | first_line | json（可选）
  6 context      none | tree | project | changed | 相对路径/glob（可选）

示例：
  content=题目+选项, instruction=这道题的答案是什么？,
  constraint=只给出答案，不要任何分析, output_mode=letters
  返回 A
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_GA_ROOT = Path(__file__).resolve().parent.parent
if str(_GA_ROOT) not in sys.path:
    sys.path.insert(0, str(_GA_ROOT))

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from answer_bot.ai_client import (build_project_context, build_prompt, call_ai,
                                  load_ai_config, process_output)


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    content = _arg(argv, 0).strip()
    instruction = _arg(argv, 1).strip()
    constraint = _arg(argv, 2).strip()
    role = _arg(argv, 3).strip()
    output_mode = (_arg(argv, 4, "auto").strip() or "auto")
    context_spec = (_arg(argv, 5, "none").strip() or "none")

    # 按钮配置里的占位符被原样带进来时，视为空
    if content in ("content", "对话内容", "题目"):
        content = ""
    if instruction in ("instruction", "指令"):
        instruction = ""
    if constraint in ("constraint", "输出限制"):
        constraint = ""
    if role in ("role", "角色"):
        role = ""
    if output_mode in ("output_mode", "输出模式"):
        output_mode = "auto"
    if context_spec in ("context", "项目上下文"):
        context_spec = "none"

    if not content:
        print("错误：参数1“对话内容”为空")
        print("RETURN:")
        return 1

    cfg = load_ai_config()
    if not instruction:
        instruction = "请回答下面的内容："

    try:
        ctx = build_project_context(str(_GA_ROOT), context_spec, cfg)
    except Exception as exc:
        ctx = ""
        print(f"项目上下文构建失败（忽略）：{exc}")

    prompt = build_prompt(content, instruction, "", role,
                          str(cfg.get("system_role") or ""))
    if ctx:
        prompt += "\n\n" + ctx
    if constraint:
        prompt += "\n\n输出要求：\n" + constraint

    print(f"AI profile: {cfg.get('profile')} | 模式: {output_mode} | "
          f"上下文: {context_spec} ({len(ctx)} chars) | 提示词: {len(prompt)} chars")
    try:
        raw, model, meta = call_ai(prompt, cfg, logger=None)
    except Exception as exc:
        print(f"AI 调用失败: {exc}")
        print("RETURN:")
        return 1

    safe_raw = raw.replace("RETURN:", "RETURN_")
    print(f"AI model: {model} | profile: {meta.get('profile')}")
    print("AI 原始回答（截断）:")
    print(safe_raw[:4000])
    answer = process_output(raw, output_mode, constraint, instruction)
    print(f"RETURN:{answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
