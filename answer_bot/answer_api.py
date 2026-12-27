# -*- coding: utf-8 -*-
"""答题源：Anthropic 兼容 / OpenAI 兼容 API，以及 fixed/file 模式。"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

from .layout import QuestionLayout

DEFAULT_PROMPT_HEADER = (
    "你是答题器。只回答下面第一道题，可能有少量 OCR 错字。\n"
    "若是单选输出一个字母，多选输出所有正确字母。\n"
    "只输出 JSON，answer 数组里填正确选项字母，例如 {\"answer\":[\"正确字母\"]}，不要解释。\n\n"
)


class AnswerError(RuntimeError):
    pass


@dataclass
class AnswerResult:
    answer: List[str] = field(default_factory=list)
    source: str = ""
    raw_text: str = ""
    model: str = ""
    error: Optional[str] = None
    votes: List[List[str]] = field(default_factory=list)
    usage: Dict[str, Any] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "answer": list(self.answer),
            "source": self.source,
            "raw_text": self.raw_text,
            "model": self.model,
            "error": self.error,
            "votes": [list(v) for v in self.votes],
            "usage": dict(self.usage),
            "meta": dict(self.meta),
        }


def build_prompt(layout: QuestionLayout) -> str:
    lines = [DEFAULT_PROMPT_HEADER + "题目：" + layout.stem]
    opts = []
    for letter, text in layout.options.items():
        text = str(text or "").strip()
        opts.append(f"{letter}. {text}" if text else f"{letter}.")
    if opts:
        lines.append("选项：\n" + "\n".join(opts))
    return "\n".join(lines)


def _letters_from_value(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return _letters_from_text(value)
    if isinstance(value, (list, tuple, set)):
        out: List[str] = []
        for item in value:
            out.extend(_letters_from_value(item))
        return out
    return _letters_from_text(str(value))


def _letters_from_text(text: str) -> List[str]:
    text = unicodedata.normalize("NFKC", str(text or ""))
    found: List[str] = []
    # 先抓独立字母/连续字母，避免把 answer / explanation 里的 a/e 当成选项
    for m in re.finditer(r"(?<![A-Za-z])([A-E]{1,5})(?![A-Za-z])", text):
        found.extend(list(m.group(1)))
    for m in re.finditer(r"(?<![A-Za-z])([A-E])(?![A-Za-z])", text):
        found.append(m.group(1))
    return found


def normalize_letters(text_or_value: Any, allowed: Optional[Sequence[str]] = None) -> List[str]:
    """全角转半角、去重、按 A~E 排序，并过滤本轮真实检测到的字母。"""
    if isinstance(text_or_value, (list, tuple, set)):
        raw = []
        for x in text_or_value:
            raw.extend(_letters_from_value(x))
    else:
        raw = _letters_from_text(str(text_or_value or ""))
    allowed_set = set(allowed) if allowed else set("ABCDE")
    out = []
    for ch in raw:
        ch = ch.upper()
        if ch in allowed_set and ch not in out:
            out.append(ch)
    return sorted(out, key=lambda c: "ABCDE".index(c))


def extract_letters_from_response(text: str, allowed: Optional[Sequence[str]] = None) -> List[str]:
    """优先解析 JSON 的 answer 字段，失败再正则抓 A~E。"""
    text = str(text or "")
    candidates: List[Any] = []
    # 取所有简单 JSON 对象，优先最后一个含 answer 的对象（模型有时会在前面重复示例）
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        chunk = m.group(0)
        try:
            obj = json.loads(chunk)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        for key in ("answer", "answers", "letters"):
            if key in obj:
                candidates.append(obj[key])
                break
    # 嵌套/转义 JSON 的兜底
    if not candidates:
        m = re.search(r'"answer"\s*:\s*(\[[^\]]*\]|"[^"]*"|[A-EＡ-Ｅ\s,，、]+)', text, re.S)
        if m:
            candidates.append(m.group(1))
    for value in reversed(candidates):
        letters = normalize_letters(value, allowed=allowed)
        if letters:
            return letters
    # 最后才用全文正则
    return normalize_letters(text, allowed=allowed)


def _env(*names: str) -> str:
    for name in names:
        if not name:
            continue
        value = os.environ.get(name)
        if value:
            return str(value)
    return ""


def _api_base(api_cfg: Dict[str, Any]) -> str:
    return str(api_cfg.get("base_url") or _env(str(api_cfg.get("base_url_env") or "")) or "https://api.anthropic.com").strip()


def _model_name(api_cfg: Dict[str, Any]) -> str:
    return str(api_cfg.get("model") or _env(str(api_cfg.get("model_env") or "")) or "").strip()


def _timeout(api_cfg: Dict[str, Any]) -> float:
    try:
        return float(api_cfg.get("timeout", 60))
    except Exception:
        return 60.0


def _post_json(url: str, headers: Dict[str, str], body: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=timeout)
    except requests.Timeout as exc:
        raise AnswerError(f"API 超时（{timeout:.0f}s）: {exc}") from exc
    except Exception as exc:
        raise AnswerError(f"API 请求失败: {exc}") from exc
    if resp.status_code >= 400:
        snippet = (resp.text or "")[:800].replace("\n", " ")
        raise AnswerError(f"API HTTP {resp.status_code}: {snippet}")
    try:
        return resp.json()
    except Exception as exc:
        raise AnswerError(f"API 返回非 JSON: {(resp.text or '')[:500]}") from exc


def call_anthropic(prompt: str, cfg: Dict[str, Any], logger: Any = None) -> Tuple[str, str, Dict[str, Any]]:
    api = cfg.get("api", {})
    base = _api_base(api).rstrip("/")
    if base.endswith("/messages"):
        url = base
    elif base.endswith("/v1"):
        url = base + "/messages"
    else:
        url = base + "/v1/messages"

    key = _env(str(api.get("api_key_env") or "ANTHROPIC_API_KEY"))
    token = _env(str(api.get("auth_token_env") or "ANTHROPIC_AUTH_TOKEN"))
    if not key and not token:
        raise AnswerError("未找到 API key（检查 ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN）")
    model = _model_name(api)
    if not model:
        raise AnswerError("未找到模型名（检查 ANTHROPIC_MODEL 或 api.model）")

    headers = {"content-type": "application/json", "anthropic-version": "2023-06-01"}
    if key:
        headers["x-api-key"] = key
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {
        "model": model,
        "max_tokens": int(api.get("max_tokens", 1000)),
        "temperature": float(api.get("temperature", 0)),
        "messages": [{"role": "user", "content": prompt}],
    }
    if logger:
        logger.info("调用 Anthropic 兼容 API: %s model=%s max_tokens=%s timeout=%ss",
                    url, model, body["max_tokens"], _timeout(api))
    data = _post_json(url, headers, body, _timeout(api))

    texts: List[str] = []
    for block in (data.get("content") or []):
        if isinstance(block, dict) and block.get("type") == "text":
            texts.append(str(block.get("text") or ""))
        elif isinstance(block, str):
            texts.append(block)
    raw = "\n".join(t for t in texts if t).strip()
    usage = data.get("usage") or {}
    stop_reason = data.get("stop_reason")
    if not raw:
        raise AnswerError(f"API 正文为空（stop_reason={stop_reason}）；thinking 可能吃光 max_tokens，请调大 ai_chat_config.json 的 max_tokens（如 4000）")
    return raw, model, {"usage": usage, "stop_reason": stop_reason, "url": url}


def call_openai(prompt: str, cfg: Dict[str, Any], logger: Any = None) -> Tuple[str, str, Dict[str, Any]]:
    api = cfg.get("openai", {})
    base = str(api.get("base_url") or _env(str(api.get("base_url_env") or "")) or "").strip().rstrip("/")
    if not base:
        raise AnswerError("OpenAI 兼容模式未配置 base_url")
    if base.endswith("/chat/completions"):
        url = base
    elif base.endswith("/v1") or base.endswith("/v3"):
        url = base + "/chat/completions"
    else:
        url = base + "/chat/completions"

    key = _env(str(api.get("api_key_env") or "OPENAI_API_KEY"))
    if not key:
        raise AnswerError(f"未找到 API key（检查 {api.get('api_key_env')}）")
    model = str(api.get("model") or _env(str(api.get("model_env") or "")) or "").strip()
    if not model:
        raise AnswerError("未找到模型名（OpenAI 兼容模式）")
    headers = {"content-type": "application/json", "Authorization": f"Bearer {key}"}
    body = {
        "model": model,
        "max_tokens": int(api.get("max_tokens", 1000)),
        "temperature": float(api.get("temperature", 0)),
        "messages": [{"role": "user", "content": prompt}],
    }
    if logger:
        logger.info("调用 OpenAI 兼容 API: %s model=%s max_tokens=%s timeout=%ss",
                    url, model, body["max_tokens"], _timeout(api))
    data = _post_json(url, headers, body, _timeout(api))
    choices = data.get("choices") or []
    if not choices:
        raise AnswerError("API 返回中没有 choices")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        raw = "\n".join(str(p.get("text") or "") if isinstance(p, dict) else str(p) for p in content)
    else:
        raw = str(content or "")
    raw = raw.strip()
    if not raw:
        raise AnswerError("API 正文为空（检查 max_tokens）")
    return raw, model, {"usage": data.get("usage") or {}, "url": url}


def _save_raw_response(cfg: Dict[str, Any], raw: str) -> None:
    if not cfg.get("api", {}).get("save_raw_response", True):
        return
    root = cfg.get("_root")
    if not root:
        return
    try:
        path = os.path.join(root, "logs", "last_api_response.txt")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(raw[:12000])
    except Exception:
        pass


def ask_ai(layout: QuestionLayout, cfg: Dict[str, Any], logger: Any = None) -> AnswerResult:
    """按 answer.source 取答案，并过滤到本轮真实检测到的选项字母。"""
    ans_cfg = cfg.get("answer", {})
    source = str(ans_cfg.get("source") or "api").lower()
    allowed = layout.letters
    prompt = build_prompt(layout)

    if source == "fixed":
        fixed = ans_cfg.get("fixed_answer") or []
        if isinstance(fixed, str):
            fixed = [fixed]
        answer = normalize_letters(fixed, allowed=allowed)
        return AnswerResult(answer=answer, source="fixed", raw_text=str(fixed),
                            meta={"prompt": prompt})

    if source == "file":
        from .answer_file import ask_file
        task = {
            "question": layout.stem,
            "options": dict(layout.options),
            "letters": allowed,
            "prompt": prompt,
        }
        return ask_file(task, cfg, logger=logger)

    if source != "api":
        return AnswerResult(error=f"未知答题源: {source}", source=source, meta={"prompt": prompt})

    votes = max(1, int(ans_cfg.get("votes", 1)))
    results: List[List[str]] = []
    raws: List[str] = []
    errors: List[str] = []
    usage: Dict[str, Any] = {}
    model = ""
    kind = str(cfg.get("api", {}).get("kind") or "anthropic").lower()
    for i in range(votes):
        try:
            if kind == "openai":
                raw, model_i, meta = call_openai(prompt, cfg, logger=logger)
            else:
                raw, model_i, meta = call_anthropic(prompt, cfg, logger=logger)
            model = model_i or model
            usage = meta.get("usage") or usage
            raws.append(raw)
            letters = extract_letters_from_response(raw, allowed=allowed)
            if logger:
                logger.info("第 %d/%d 次作答: %s | 原始文本前 200 字: %s",
                            i + 1, votes, letters, raw[:200].replace("\n", " "))
            results.append(letters)
        except Exception as exc:
            errors.append(str(exc))
            if logger:
                logger.warning("第 %d/%d 次作答失败: %s", i + 1, votes, exc)

    if not results:
        raw = "\n\n".join(raws)
        _save_raw_response(cfg, raw)
        return AnswerResult(error="; ".join(errors) or "API 无有效答案", source="api",
                            raw_text=raw, model=model, usage=usage, meta={"prompt": prompt})

    if votes == 1:
        answer = results[0]
    else:
        counts = Counter()
        for letters in results:
            counts.update(letters)
        threshold = votes // 2 + 1
        answer = [c for c in "ABCDE" if counts.get(c, 0) >= threshold]
        if not answer:
            # 没有过半：退回第一次有效作答，避免空轮
            answer = results[0]
            if logger:
                logger.warning("投票没有过半（%s），使用第一次有效作答 %s", dict(counts), answer)

    raw = "\n\n".join(raws)
    _save_raw_response(cfg, raw)
    return AnswerResult(answer=answer, source="api", raw_text=raw, model=model,
                        votes=results, usage=usage, meta={"prompt": prompt})
