# -*- coding: utf-8 -*-
"""AI 项目看门狗：定期检查文件变化，只有变化时才调用 AI 审核。

参数：
  1 watch_dir    监控目录，默认 D:\\code\\game_assistant
  2 interval     检查间隔秒数，默认 60
  3 prompt       审核提示词（默认检查错误/参数不匹配/路径问题）
  4 max_cycles   最多检查多少轮，默认 6（6*60=360s，低于 game_assistant 600s 超时）
  5 context      changed | project | tree | none，默认 changed
  6 output_mode  first_line | text | json，默认 first_line

返回：
  最后一次 AI 回答（正常为 OK / ALERT: ...）；没有变化则为 NO_CHANGE。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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

from answer_bot.ai_client import (_iter_project_files, build_project_context,
                                  call_ai, load_ai_config, process_output)

DEFAULT_PROMPT = (
    r"你是 D:\code\game_assistant 项目的看门狗。"
    "请检查下面发生变化的文件是否有明显错误、参数不匹配、路径错误、未完成项或风险。"
    "如果一切正常，只输出 OK；否则只输出一行 ALERT: <原因>。"
)


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def _state_path(root: Path) -> Path:
    return root / "state" / "ai_watchdog.json"


def _snapshot(root: Path, cfg: Dict[str, Any]) -> Dict[str, List[int]]:
    snap: Dict[str, List[int]] = {}
    for rel, path in _iter_project_files(root, cfg):
        try:
            st = path.stat()
            snap[rel] = [int(st.st_mtime_ns), int(st.st_size)]
        except Exception:
            continue
    return snap


def _load_old_state(root: Path, cfg: Dict[str, Any]) -> Dict[str, Any]:
    p = _state_path(root)
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(root: Path, cfg: Dict[str, Any], snap: Dict[str, List[int]],
                last_answer: str) -> None:
    p = _state_path(root)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        payload = {"updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "files": snap, "last_answer": last_answer}
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def _syntax_errors(root: Path, changed: List[str]) -> List[str]:
    errs: List[str] = []
    for rel in changed:
        if not rel.lower().endswith(".py"):
            continue
        path = root / rel
        if not path.exists():
            continue
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
            compile(source, str(path), "exec")
        except SyntaxError as exc:
            errs.append(f"{rel}:{exc.lineno}: {exc.msg}")
        except Exception as exc:
            errs.append(f"{rel}: {exc}")
    return errs


def _beep(freq: int = 1200, ms: int = 400) -> None:
    try:
        ctypes.windll.kernel32.Beep(int(freq), int(ms))
    except Exception:
        pass


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    watch_raw = _arg(argv, 0, str(_GA_ROOT)).strip()
    if watch_raw in ("watch_dir", "监控目录", ""):
        watch_raw = str(_GA_ROOT)
    interval = _arg(argv, 1, "60").strip()
    try:
        interval = max(1.0, float(interval))
    except Exception:
        interval = 60.0
    prompt = _arg(argv, 2, DEFAULT_PROMPT).strip()
    if prompt in ("prompt", "提示词", ""):
        prompt = DEFAULT_PROMPT
    try:
        max_cycles = max(1, int(_arg(argv, 3, "6").strip()))
    except Exception:
        max_cycles = 6
    context_spec = (_arg(argv, 4, "changed").strip() or "changed")
    if context_spec in ("context", "项目上下文"):
        context_spec = "changed"
    output_mode = (_arg(argv, 5, "first_line").strip() or "first_line")
    if output_mode in ("output_mode", "输出模式"):
        output_mode = "first_line"

    watch_root = Path(watch_raw)
    if not watch_root.is_absolute():
        watch_root = (_GA_ROOT / watch_root).resolve()
    if not watch_root.exists():
        print(f"错误：监控目录不存在: {watch_root}")
        print("RETURN:")
        return 1

    cfg = load_ai_config()
    print(f"AI 看门狗启动 | 目录: {watch_root} | 间隔: {interval}s | 轮数: {max_cycles} | "
          f"上下文: {context_spec} | profile: {cfg.get('profile')}")

    last_answer = "NO_CHANGE"
    success_answers: List[str] = []
    for cycle in range(1, max_cycles + 1):
        snap = _snapshot(watch_root, cfg)
        old = _load_old_state(watch_root, cfg)
        old_files = old.get("files") if isinstance(old.get("files"), dict) else {}
        first_run = not old_files
        changed = [rel for rel, sig in snap.items()
                   if rel not in old_files or list(old_files.get(rel) or []) != sig]
        removed = [rel for rel in old_files if rel not in snap]
        changed = sorted(changed + removed)

        print(f"[{cycle}/{max_cycles}] 文件 {len(snap)} 个，变化 {len(changed)} 个")
        if not first_run and not changed:
            print("无变化，跳过 AI 调用")
            if cycle < max_cycles:
                time.sleep(interval)
            continue

        errs = _syntax_errors(watch_root, changed)
        if errs:
            print("本地语法检查发现问题:")
            for e in errs[:20]:
                print("  - " + e)

        # 首次检查默认用 project（能看代码）；之后用 changed（只看变化文件）
        use_spec = context_spec
        if first_run and context_spec == "changed":
            use_spec = "project"
        ctx = build_project_context(str(watch_root), use_spec, cfg,
                                    changed_paths=changed if use_spec == "changed" else None)

        header = ["【看门狗任务】", prompt, "",
                  "【首次检查】" if first_run else "【本次变化】",
                  "\n".join(changed[:200]) if changed else "(无)"]
        if errs:
            header += ["", "【本地语法检查】", "\n".join(errs[:20])]
        if ctx:
            header += ["", ctx]
        full_prompt = "\n".join(header)

        print(f"调用 AI：上下文 {len(ctx)} chars，提示词 {len(full_prompt)} chars ...")
        try:
            raw, model, meta = call_ai(full_prompt, cfg, logger=None)
        except Exception as exc:
            print(f"AI 调用失败（本轮不更新快照，下轮重试）：{exc}")
            if cycle < max_cycles:
                time.sleep(interval)
            continue

        answer = process_output(raw, output_mode, "只输出一行业务结论", prompt)
        if errs and answer.strip().upper() == "OK":
            answer = "ALERT: 本地语法检查失败 -> " + "; ".join(errs[:3])
        last_answer = answer
        success_answers.append(answer)
        print(f"AI model: {model} | profile: {meta.get('profile')}")
        print("AI 回答（截断）:")
        print(raw.replace("RETURN:", "RETURN_")[:4000])
        print(f"结论: {answer}")
        if "ALERT" in answer.upper():
            print("!!! ALERT !!!")
            _beep(1200, 500)
        else:
            _beep(800, 120)

        _save_state(watch_root, cfg, snap, answer)
        if cycle < max_cycles:
            time.sleep(interval)

    print(f"看门狗结束，共有效结果 {len(success_answers)} 次")
    print(f"RETURN:{last_answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
