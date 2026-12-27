# -*- coding: utf-8 -*-
"""题库优先：本地题库查询 + AI 答案回写。"""
from __future__ import annotations

import hashlib
import json
import os
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

_DEFAULT_BANK = Path(__file__).resolve().parent.parent / "teacher_bank.json"
_PUNCT = set("，。；：、（）()“”‘’,.!?;:[]{}<>《》-—_/|`~!@#$%^&*+= ")
_cache = {"path": None, "mtime": 0.0, "items": []}


def normalize_text(value: Any) -> str:
    s = unicodedata.normalize("NFKC", str(value or ""))
    s = s.lower()
    return "".join(ch for ch in s if not ch.isspace() and ch not in _PUNCT)


def normalize_answer(value: Any) -> List[str]:
    if isinstance(value, (list, tuple)):
        raw = "".join(str(x) for x in value)
    else:
        raw = str(value or "")
    raw = unicodedata.normalize("NFKC", raw).upper()
    letters = sorted(set(c for c in raw if c in "ABCDE"))
    if letters:
        return letters
    s = str(value or "").strip()
    if s in ("对", "正确", "√", "T", "TRUE"):
        return ["对"]
    if s in ("错", "错误", "×", "F", "FALSE"):
        return ["错"]
    return []


def options_dict(value: Any) -> Dict[str, str]:
    if isinstance(value, dict):
        return {str(k).upper(): str(v) for k, v in value.items()}
    if isinstance(value, list):
        out = {}
        for item in value:
            if isinstance(item, dict):
                key = item.get("label") or item.get("letter")
                text = item.get("text") or item.get("value") or ""
                if key:
                    out[str(key).upper()] = str(text)
        return out
    return {}


def question_key(stem: str, options: Dict[str, str]) -> str:
    opts = "|".join(f"{k}:{normalize_text(options[k])}" for k in sorted(options))
    return normalize_text(stem) + "||" + opts


def bank_path(cfg: Dict[str, Any]) -> Path:
    answer_cfg = cfg.get("answer") or {}
    raw = answer_cfg.get("bank_path") or ""
    if raw:
        path = Path(str(raw)).expanduser()
        if not path.is_absolute():
            path = Path(__file__).resolve().parent.parent / path
        return path
    return _DEFAULT_BANK


def load_bank(cfg: Dict[str, Any], force: bool = False) -> List[Dict[str, Any]]:
    path = bank_path(cfg)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    if not force and _cache["path"] == str(path) and _cache["mtime"] == mtime:
        return _cache["items"]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    raw_items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        return []
    prepared: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        stem = str(item.get("stem") or "")
        options = options_dict(item.get("options"))
        answer = normalize_answer(item.get("answer"))
        if not stem or not options or not answer:
            continue
        prepared.append({
            **item,
            "stem": stem,
            "options": options,
            "answer": answer,
            "verified": bool(item.get("verified", False)),
            "_norm_stem": normalize_text(stem),
            "_norm_options": "|".join(
                f"{k}:{normalize_text(options[k])}" for k in sorted(options)
            ),
            "_key": question_key(stem, options),
        })
    _cache.update(path=str(path), mtime=mtime, items=prepared)
    return prepared


def _option_similarity(a: Dict[str, str], b: Dict[str, str]) -> float:
    # 允许题库比屏幕多识别出选项（OCR 可能漏掉某一行），例如屏幕只有 A~C，
    # 题库是 A~D；只要屏幕上的每个选项都能在题库里找到且相似度高即可。
    if not a or not set(a.keys()).issubset(b.keys()):
        return 0.0
    ratios = [
        SequenceMatcher(None, normalize_text(a[k]), normalize_text(b[k])).ratio()
        for k in sorted(a)
    ]
    return min(ratios) if ratios else 0.0


def _hit(item: Dict[str, Any], stem_score: float, option_score: float) -> Dict[str, Any]:
    return {
        "id": item.get("id"),
        "answer": list(item["answer"]),
        "score": round(float(stem_score), 4),
        "optionScore": round(float(option_score), 4),
        "source": item.get("source"),
        "verified": bool(item.get("verified")),
    }


def lookup_bank(layout: Any, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    items = load_bank(cfg)
    if not items:
        return None
    answer_cfg = cfg.get("answer") or {}
    include_unverified = bool(answer_cfg.get("bank_include_unverified", False))
    min_score = float(answer_cfg.get("bank_min_score", 0.92))
    min_option = float(answer_cfg.get("bank_option_min_score", 0.90))
    layout_options = options_dict(getattr(layout, "options", {}) or {})
    layout_letters = set(getattr(layout, "letters", []) or layout_options.keys())
    if not layout_options or not layout_letters:
        return None
    target_key = question_key(getattr(layout, "stem", ""), layout_options)
    exact = None
    for item in items:
        if not include_unverified and not item["verified"]:
            continue
        if not set(item["answer"]).issubset(layout_letters):
            continue
        if item["_key"] == target_key:
            if exact is None:
                exact = item
            elif set(exact["answer"]) != set(item["answer"]):
                return None
    if exact is not None:
        return _hit(exact, 1.0, 1.0)
    norm_stem = normalize_text(getattr(layout, "stem", ""))
    if not norm_stem:
        return None
    candidates = []
    for item in items:
        if not include_unverified and not item["verified"]:
            continue
        if not set(item["answer"]).issubset(layout_letters):
            continue
        stem_score = SequenceMatcher(None, norm_stem, item["_norm_stem"]).ratio()
        if stem_score < min_score:
            continue
        option_score = _option_similarity(layout_options, item["options"])
        if option_score < min_option:
            continue
        total = 0.75 * stem_score + 0.25 * option_score
        candidates.append((total, stem_score, option_score, item))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    best = candidates[0]
    if (
        len(candidates) > 1
        and candidates[1][0] >= best[0] - 0.01
        and set(candidates[1][3]["answer"]) != set(best[3]["answer"])
    ):
        return None
    return _hit(best[3], best[1], best[2])


def writeback_bank(layout: Any, answer: Iterable[str], cfg: Dict[str, Any],
                   logger: Any = None) -> bool:
    answer_cfg = cfg.get("answer") or {}
    if not bool(answer_cfg.get("bank_writeback", False)):
        return False
    letters = normalize_answer(list(answer or []))
    if not letters:
        return False
    path = bank_path(cfg)
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        else:
            data = {"version": 1, "items": []}
    except Exception:
        data = {"version": 1, "items": []}
    if not isinstance(data, dict):
        data = {"version": 1, "items": []}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    options = options_dict(getattr(layout, "options", {}) or {})
    stem = str(getattr(layout, "stem", "") or "")
    if not stem or not options:
        return False
    key = question_key(stem, options)
    existing = None
    for item in items:
        if not isinstance(item, dict):
            continue
        old_key = question_key(str(item.get("stem") or ""), options_dict(item.get("options")))
        if old_key == key:
            existing = item
            break
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    if existing is not None:
        if bool(existing.get("verified", False)):
            return False
        existing.update({"answer": letters, "source": "ai", "updatedAt": now})
    else:
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
        items.append({
            "id": "ai-" + digest,
            "stem": stem,
            "options": options,
            "answer": letters,
            "source": "ai",
            "verified": False,
            "createdAt": now,
            "category": "AI回写",
        })
    data["version"] = data.get("version", 1)
    data["updatedAt"] = now
    data["items"] = items
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    _cache.update(path=None, mtime=0.0, items=[])
    if logger:
        logger.info("AI 答案已回写题库: %s", path)
    return True
