# -*- coding: utf-8 -*-
"""game_assistant 技能：执行一轮答题，并返回“距离下一个 30s 槽位”的等待秒数。

推荐 CSV：
  for开始 100000
  答题助手(一轮)  -> wait
  延迟 wait
  for结束

参数（都可省略）：
  1) config.json 路径
  2) dry / live（live 才会真正移动鼠标）
  3) api / file / fixed
"""
from __future__ import annotations

import os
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
from answer_bot.runner import (Runner, begin_schedule_cycle, end_schedule_cycle,  # noqa: E402
                               setup_logging)


def _parse_args(argv):
    config_path = str(_GA_ROOT / "answer_bot" / "config.json")
    dry_run = None
    source = None
    for raw in argv:
        arg = str(raw or "").strip()
        if not arg or arg.startswith("$"):
            continue
        low = arg.lower()
        if low in ("live", "run", "real"):
            dry_run = False
        elif low in ("dry", "dry-run", "dryrun"):
            dry_run = True
        elif low in ("api", "file", "fixed"):
            source = low
        elif low in ("config_path", "dry_run", "source"):
            continue
        else:
            config_path = arg
    return config_path, dry_run, source


def main() -> int:
    config_path, dry_run, source = _parse_args(sys.argv[1:])
    answer_root = _GA_ROOT / "answer_bot"
    cfg = load_config(config_path)
    cfg["_root"] = str(answer_root)
    if dry_run is not None:
        cfg.setdefault("answer", {})["dry_run"] = dry_run
    if source:
        cfg.setdefault("answer", {})["source"] = source

    logger = setup_logging(answer_root, level=str(cfg.get("logging", {}).get("level") or "INFO"))
    interval = float(cfg.get("schedule", {}).get("interval", 30.0))
    reset_after = float(cfg.get("schedule", {}).get("reset_schedule_after", 3600))
    reset = os.environ.get("ANSWER_BOT_RESET_SCHEDULE") == "1"

    runner = None
    t0 = None
    cycle_no = 1
    ok = False
    try:
        runner = Runner(cfg, answer_root, logger=logger)
        t0, cycle_no = begin_schedule_cycle(answer_root, interval, reset=reset,
                                            reset_after=reset_after)
        res = runner.cycle(cycle_no)
        ok = bool(res.ok and not res.error)
        print(f"本轮结果: ok={res.ok} error={res.error or '-'} answer={res.answer} moved={res.moved}")
    except Exception as exc:
        if exc.__class__.__name__ == "FailSafeException":
            try:
                (answer_root / "stop.flag").touch()
            except Exception:
                pass
            print("pyautogui FailSafe 触发，已创建 stop.flag")
        print(f"答题助手单轮异常: {exc}")
        logger.exception("答题助手单轮异常")
    finally:
        if t0 is None:
            wait = max(0.0, interval)
        else:
            wait = end_schedule_cycle(answer_root, t0, interval,
                                      load_seconds=(runner.load_seconds if runner else 0.0))
        print(f"RETURN:{wait:.2f}")
    # 始终返回 0：即使本轮失败，也让 game_assistant 的“延迟 wait”继续排程重试
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
