# -*- coding: utf-8 -*-
"""配置加载与默认值。"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional


DEFAULT_CONFIG: Dict[str, Any] = {
    "target": {
        # window = PrintWindow 后台截图；screen = 全屏截图；cdp = Chrome DevTools 截图
        "mode": "window",
        # 按顺序优先匹配标题关键字；第一个关键字有命中就不再看后面的
        "window_keywords": ["百度文库", "职业病100道题", "Google Chrome"],
        "exclude_keywords": ["豆包", "WorkBuddy", "Visual Studio Code", "Everything"],
        # Chrome 的窗口类名；需要截 WPS 时改成 "XLMAIN"
        "class_contains": "Chrome_WidgetWin_1",
        "hwnd": None,
        "allow_screen_fallback": True,
        "blank_mean_threshold": 15.0,
        "blank_std_threshold": 0.8,
    },
    "cdp": {
        "endpoint": "http://127.0.0.1:9222",
        "title_keyword": "",
        "assume_fullscreen": True,
        # 非全屏 CDP 建议在标定后手填 origin/scale；全屏保持 null 即可
        "origin": None,
        "scale": None,
    },
    "ocr": {
        "min_score": 0.3,
        "scale": 3.0,
    },
    "layout": {
        "header_keywords": ["单选题", "多选题", "选择题", "判断题", "单项选择题", "多项选择题"],
        "require_q1": False,
        "q1_search_after_header": 500,
        "q1_min_chars": 10,
        "q1_option_scan_px": 600,
        "q1_first_option_gap_px": 200,
        "q1_min_option_count": 2,
        "q2_fallback_px": 500,
        "stem_include_continuation": True,
        "column_filter": True,
        "column_margin_px": 40,
        "column_scan_px": 600,
        # 兼容 OCR 把“C.”识别成“C,”的情况：逗号/分号后必须跟汉字或数字
        "option_marker_regex": r"(?<![A-Za-z0-9])([A-Ea-e])(?:\s*[.．、:：。）)]|\s*[,，;；]\s*(?=[0-9\u4e00-\u9fff])|\s*(?=[0-9\u4e00-\u9fff]))",
    },
    "locate": {
        "ink_mode": "auto",          # auto | dark_on_light | light_on_dark
        "ink_threshold": 150,
        "crop_pad": 3,
        "fine_gap": 2,
        "letter_min_width": 5,
        "letter_max_width": 18,
        "dot_max_width": 4,
        "dot_max_gap": 3,
        "merged_next_gap_min": 5,
        "narrow_min_width": 6,
        "narrow_max_width": 24,
        "adaptive_gaps": [4, 5, 6, 8, 10, 3],
        "fallback_estimate_factor": 0.55,
        "confirm_with_rec": True,
        "rec_scale": 4,
    },
    "answer": {
        "source": "api",             # api | file | fixed
        "dry_run": True,             # 默认只看标注图，不动鼠标
        "votes": 1,
        "skip_unchanged": False,
        "fixed_answer": ["C"],
        "bank_first": False,
        "bank_path": "",
        "bank_min_score": 0.92,
        "bank_option_min_score": 0.90,
        "bank_writeback": False,
        "bank_include_unverified": False,
    },
    "api": {
        "kind": "openai",            # anthropic | openai
        "base_url": "",
        "base_url_env": "ANTHROPIC_BASE_URL",
        "api_key_env": "ANTHROPIC_API_KEY",
        "auth_token_env": "ANTHROPIC_AUTH_TOKEN",
        "model": "",
        "model_env": "ANTHROPIC_MODEL",
        "max_tokens": 1000,
        "temperature": 0,
        "timeout": 60,
        "retries": 0,
        "save_raw_response": True,
    },
    "openai": {
        "base_url": "http://localhost:12345/v1",
        "base_url_env": "OPENAI_BASE_URL",
        "api_key_env": "OPENAI_API_KEY",
        "model": "qwen/qwen3.5-35b-a3b",
        "model_env": "OPENAI_MODEL",
        "max_tokens": 1000,
        "temperature": 0,
        "timeout": 60,
    },
    "pointer": {
        "duration": 0.25,
        "dwell": 1.0,
        "rounds": 2,
        "failsafe": True,
        "edge_margin": 2,
        "start_hint": True,
        # 失败时不再把鼠标移到题尾（容易让人误以为指了答案）
        "failure_hint": False,
        "hint_pad": 2,
    },
    "schedule": {
        "interval": 30.0,
        "max_cycles": 0,             # 0 = 无限
        "reset_schedule_after": 3600,
    },
    "file_bridge": {
        "timeout": 25.0,
        "poll_interval": 0.5,
    },
    "logging": {
        "save_capture": True,
        "save_annotated": True,
        "save_ocr_json": True,
        "history": True,
        "level": "INFO",
    },
}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """递归合并字典；override 优先。"""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(path: Optional[str] = None, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """读取 JSON 配置，并合并默认值与运行时覆盖项。"""
    cfg: Dict[str, Any] = {}
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
    merged = deep_merge(DEFAULT_CONFIG, cfg)
    if overrides:
        merged = deep_merge(merged, overrides)
    return merged


def cfg_get(cfg: Dict[str, Any], dotted: str, default: Any = None) -> Any:
    """按 'a.b.c' 取值。"""
    cur: Any = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def cfg_set(cfg: Dict[str, Any], dotted: str, value: Any) -> None:
    """按 'a.b.c' 写值。"""
    parts = dotted.split(".")
    cur = cfg
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value
