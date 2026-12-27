# -*- coding: utf-8 -*-
"""把 button_config.csv 里的脚本按钮桥接成豆包 Agent 可调用的工具。

豆包不用记住每个按钮的参数：先 list_skills 查看，再 run_skill 调用。
执行方式与 GUI 完全一致：python skill_function/<文件> <参数1> <参数2> ...
"""
from __future__ import annotations

import csv
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .pcsense import danger_hit, trunc

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skill_function"
BUTTON_CSV = ROOT / "button_config.csv"

_CATALOG: Optional[List[Dict[str, Any]]] = None
_CATALOG_MTIME: Optional[float] = None

# 只读模式下允许调用的“观察类”按钮
READONLY_SAFE = {
    "screenshot", "screenshot_fullscreen", "find_image", "find_text_screen",
    "find_text_window", "find_window", "ocr", "get_mouse_pos", "get_pixel_color",
    "screen_size", "read_file", "get_clipboard", "output", "delay", "beep",
    "web_search", "web_fetch", "system_info", "list_processes", "question_ocr",
}


def load_catalog() -> List[Dict[str, Any]]:
    global _CATALOG, _CATALOG_MTIME
    try:
        mtime: Optional[float] = BUTTON_CSV.stat().st_mtime
    except Exception:
        mtime = None
    if _CATALOG is not None and mtime == _CATALOG_MTIME:
        return _CATALOG
    rows: List[Dict[str, Any]] = []
    try:
        with open(BUTTON_CSV, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                name = (r.get("按钮名称") or "").strip()
                file = (r.get("Python文件") or "").strip()
                if not name or not file:
                    continue
                if not (SKILL_DIR / file).exists():
                    continue
                params = [(r.get("参数" + str(i)) or "").strip() for i in range(1, 7)]
                rows.append({
                    "name": name,
                    "id": (r.get("功能ID") or "").strip(),
                    "file": file,
                    "stem": Path(file).stem,
                    "params": [p for p in params if p],
                    "return": (r.get("返回参数") or "").strip(),
                    "desc": (r.get("功能描述") or "").strip(),
                })
    except Exception:
        rows = []
    _CATALOG = rows
    _CATALOG_MTIME = mtime
    return rows


def resolve(name: str) -> Optional[Dict[str, Any]]:
    raw = str(name or "").strip()
    if not raw:
        return None
    low = raw.lower()
    cat = load_catalog()
    for b in cat:
        if raw == b["name"]:
            return b
    for b in cat:
        if low == b["stem"].lower():
            return b
    for b in cat:
        if low == ("btn" + b["id"] + "_" + b["stem"]).lower():
            return b
    for b in cat:
        if low and (low in b["name"].lower() or low in b["stem"].lower()):
            return b
    return None


def catalog_text(max_items: int = 200) -> str:
    lines: List[str] = []
    for b in load_catalog()[:max_items]:
        ps = ", ".join(b["params"]) if b["params"] else "(无)"
        lines.append("- " + b["name"] + " [" + b["stem"] + "] 参数: " + ps
                     + " | " + b["desc"][:120])
    return chr(10).join(lines)


def _as_args(args: Any) -> List[str]:
    if args is None:
        return []
    if isinstance(args, list):
        return ["" if a is None else str(a) for a in args]
    if isinstance(args, dict) and isinstance(args.get("args"), list):
        return ["" if a is None else str(a) for a in args["args"]]
    return [str(args)]


def run_button(name: str, args: Any, readonly: bool = False,
               timeout: int = 180) -> Dict[str, Any]:
    b = resolve(name)
    if b is None:
        return {"error": "未找到按钮：" + str(name),
                "hint": "先调用 list_skills 查看可用按钮与参数顺序"}
    argv = _as_args(args)
    if readonly and b["stem"] not in READONLY_SAFE:
        return {"error": "只读模式禁止调用按钮：" + b["name"]}
    if b["stem"] in ("run_command", "powershell", "run_powershell") and argv:
        hit = danger_hit(" ".join(argv))
        if hit:
            return {"error": "命令被安全策略拒绝：" + hit}
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, str(SKILL_DIR / b["file"])] + argv
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=int(timeout), env=env)
    except subprocess.TimeoutExpired:
        return {"error": "按钮执行超时：" + b["name"]}
    except Exception as exc:
        return {"error": str(exc)}
    ret = ""
    for line in (p.stdout or "").splitlines():
        if line.startswith("RETURN:"):
            ret = line[len("RETURN:"):].strip()
    return {"button": b["name"], "stem": b["stem"], "returncode": p.returncode,
            "return": ret, "stdout": trunc(p.stdout, 8000),
            "stderr": trunc(p.stderr, 4000)}
