# -*- coding: utf-8 -*-
"""game_assistant 技能：内部循环版（OCR 模型只加载一次）。

参数（按顺序，均可省略）：
  1) cycles      循环轮数，默认 18（18*30s=9min，低于 game_assistant 600s 超时）
  2) interval    间隔秒数，默认 30
  3) config.json 路径
  4) dry / live
"""
from __future__ import annotations

import sys
from pathlib import Path

_GA_ROOT = Path(__file__).resolve().parent.parent
if str(_GA_ROOT) not in sys.path:
    sys.path.insert(0, str(_GA_ROOT))

from answer_bot.capture import set_dpi_awareness  # noqa: E402
set_dpi_awareness()

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from answer_bot.config import load_config  # noqa: E402
from answer_bot.runner import run_loop, setup_logging  # noqa: E402


def _parse_args(argv):
    cycles = 18
    interval = 30.0
    config_path = str(_GA_ROOT / "answer_bot" / "config.json")
    dry_run = None
    numbers = []
    for raw in argv:
        arg = str(raw or "").strip()
        if not arg or arg.startswith("$"):
            continue
        low = arg.lower()
        if low in ("live", "run", "real"):
            dry_run = False
        elif low in ("dry", "dry-run", "dryrun"):
            dry_run = True
        elif arg.endswith(".json"):
            config_path = arg
        else:
            try:
                numbers.append(float(arg))
            except ValueError:
                continue
    if numbers:
        cycles = int(numbers[0])
    if len(numbers) > 1:
        interval = float(numbers[1])
    return cycles, interval, config_path, dry_run


def main() -> int:
    cycles, interval, config_path, dry_run = _parse_args(sys.argv[1:])
    answer_root = _GA_ROOT / "answer_bot"
    cfg = load_config(config_path)
    cfg["_root"] = str(answer_root)
    cfg.setdefault("schedule", {})["interval"] = float(interval)
    if dry_run is not None:
        cfg.setdefault("answer", {})["dry_run"] = dry_run
    logger = setup_logging(answer_root, level=str(cfg.get("logging", {}).get("level") or "INFO"))
    try:
        done = run_loop(cfg, answer_root, logger, cycles=int(cycles), once=False)
        print(f"内部循环结束，完成 {done} 轮")
    except Exception as exc:
        logger.exception("内部循环异常")
        print(f"内部循环异常: {exc}")
    print("RETURN:0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
