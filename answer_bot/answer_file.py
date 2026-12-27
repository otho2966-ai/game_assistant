# -*- coding: utf-8 -*-
"""文件桥：每轮写 task_<id>.json，轮询 queue/answers/<id>.json。"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from .answer_api import AnswerResult, extract_letters_from_response, normalize_letters


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def ask_file(task: Dict[str, Any], cfg: Dict[str, Any], logger: Any = None) -> AnswerResult:
    root = Path(str(cfg.get("_root") or "."))
    queue_dir = root / "queue"
    answers_dir = queue_dir / "answers"
    queue_dir.mkdir(parents=True, exist_ok=True)
    answers_dir.mkdir(parents=True, exist_ok=True)

    task_id = time.strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
    task_path = queue_dir / f"task_{task_id}.json"
    answer_path = answers_dir / f"{task_id}.json"
    payload = {
        "id": task_id,
        "created": time.time(),
        "question": task.get("question", ""),
        "options": task.get("options", {}),
        "letters": task.get("letters", []),
        "prompt": task.get("prompt", ""),
        "capture": str(queue_dir / "last_capture.png"),
        "answer_file": str(answer_path),
        "how_to_answer": "写入 {\"answer\":[\"C\"]} 到 answer_file 指向的路径",
    }
    _atomic_write_json(task_path, payload)
    _atomic_write_json(queue_dir / "last_task.json", payload)

    timeout = float(cfg.get("file_bridge", {}).get("timeout", 25.0))
    poll = max(0.1, float(cfg.get("file_bridge", {}).get("poll_interval", 0.5)))
    if logger:
        logger.info("文件桥任务已写入: %s（等待 %ss）", task_path, timeout)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if answer_path.exists():
            try:
                text = answer_path.read_text(encoding="utf-8-sig")
                try:
                    obj = json.loads(text)
                except Exception:
                    obj = None
                if isinstance(obj, dict):
                    value = obj.get("answer", obj.get("letters", obj.get("answers")))
                    letters = normalize_letters(value, allowed=task.get("letters"))
                else:
                    letters = normalize_letters(text, allowed=task.get("letters"))
                if logger:
                    logger.info("文件桥收到答案: %s", letters)
                return AnswerResult(answer=letters, source="file", raw_text=text,
                                    meta={"task_id": task_id, "answer_file": str(answer_path)})
            except Exception as exc:
                if logger:
                    logger.warning("读取答案文件失败: %s", exc)
                return AnswerResult(error=f"读取答案文件失败: {exc}", source="file",
                                    meta={"task_id": task_id, "answer_file": str(answer_path)})
        time.sleep(poll)

    msg = f"文件桥等待超时（{timeout:.0f}s），未收到 {answer_path}"
    if logger:
        logger.warning(msg)
    return AnswerResult(error=msg, source="file",
                        meta={"task_id": task_id, "answer_file": str(answer_path)})
