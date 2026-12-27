# 答题助手（Chrome / WPS 后台截图版）

把原来针对 WPS 的流水线改成了**当前 Chrome 浏览器界面**也能用：

```
找 Chrome 窗口 → PrintWindow 后台截图（不激活、不切换）
→ RapidOCR → 锁定当前屏幕最上面的完整题目 + 选项行
→ 列投影切出 A/B/C/D/E 字母坐标
→ API / 文件桥取答案
→ 鼠标 moveTo 悬停（不点击、不 SetForegroundWindow、不 Alt+Tab）
→ 保存 last_annotated.png / last_result.json / run.log
→ 按 30s start-to-start 等待；如果本轮超过 30s，跳到下一个 30s 槽位
```

> 请只在允许使用辅助/自测的场景使用。默认 `dry_run=true`，先看标注图，确认圆圈落点后再开 `live`。

---

## 1. 快速开始

在 `D:\code\game_assistant` 下执行：

```bat
pip install -r answer_bot\requirements.txt

:: 1) 看窗口列表，确认会选中哪个 Chrome 窗口
python -m answer_bot.main --list-windows

:: 2) 只截图，确认不是黑屏、坐标偏移正确
python -m answer_bot.main --once --capture-only

:: 3) 单轮 dry-run：OCR + 当前最上面的题目 + 字母圆圈，不动鼠标
python -m answer_bot.main --once --dry-run --source fixed

:: 4) 单轮 dry-run 调 API，打印答案和坐标，不动鼠标
python -m answer_bot.main --once --dry-run --source api

:: 5) 单轮 live：真正 moveTo（先确认 last_annotated.png 圆圈准确）
python -m answer_bot.main --once --live --source api

:: 6) 后台 30s 循环（pythonw，不弹控制台）
start "" pythonw -m answer_bot.main --live
```

每次运行都会写：

- `answer_bot/logs/last_capture.png`：原始截图
- `answer_bot/logs/last_annotated.png`：Q1 框 + 选项框 + A~E 圆圈
- `answer_bot/logs/last_ocr.json`：OCR 行与解析结果
- `answer_bot/logs/last_result.json` / `history.jsonl` / `run.log`
- `answer_bot/logs/last_api_response.txt`：模型正文（默认保存，便于排查）

停止/暂停：

- 新建 `answer_bot/stop.flag`：下一轮退出
- 新建 `answer_bot/pause.flag`：跳过本轮，但继续排程
- 删除两个 flag 即可恢复；也可用 `stop_answer_bot.bat` / `pause_answer_bot.bat` / `resume_answer_bot.bat`

---

## 2. 热键模式（F9/F10，只截当前屏幕）

双击：

```text
answer_bot\start_hotkey.bat
```

或手动：

```bat
cd /d D:\code\game_assistant
python -m answer_bot.hotkey --live
```

按键：

- **F9** = 开始新一轮；如果上一轮还在跑，会在结束后立刻再来一轮
- **F10** = 暂停；当前轮会在 API 前/鼠标移动前停止，多选移动中也会停
- 再按 **F9** = 清除暂停并开始新的一轮
- **只截当前屏幕**（`target.mode=screen`），不管最前面是 WPS 还是 Chrome
- 退出：运行 `stop_answer_bot.bat`（创建 `stop.flag`）；下次启动会自动清掉旧 flag

`start_hotkey.bat` 默认带 `--live`；想先 dry-run，把里面的 `--live` 改成 `--dry-run`。

> `game_assistant_v2.py` 现在也有全局 F9/F10（F9=运行脚本，F10=停止脚本）。
> 二者不要同时运行，否则后注册的一方会失败。game_assistant 内的
> “与AI对话 / AI项目看门狗”说明见 `D:\code\game_assistant\AI_SKILLS.md`。

注意：现在锁定的是**当前屏幕最上面的完整题目**，不再要求题号必须是 1。滚动到第 5 题、第 5 题在屏幕最上面，就答第 5 题。想强制只做第 1 题，把 `layout.require_q1` 改成 `true`。

### 用 Claude Code 同一个 DeepSeek 实例

双击：

```text
answer_bot\start_hotkey_deepseek.bat
```

它会从 `D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat`
读取这几行并设置到当前进程环境：

```bat
set ANTHROPIC_BASE_URL=...
set DEFAULT_MODEL=...
set ANTHROPIC_API_KEY=...
```

然后启动 `answer_bot.hotkey --live --config answer_bot\config.deepseek.json`。
也就是**和 Claude Code 同一个 DeepSeek 端点、模型、key**：

- base: `https://api.deepseek.com/anthropic`
- model: `deepseek-flash[1m]`
- key: 从上面那个 bat 读取，不复制到 answer_bot 配置/日志

区别：answer_bot 是**直接调用 DeepSeek 的 Anthropic 兼容 API**，不是把问题塞进
正在运行的 Claude Code 对话框。对选择题来说这样更快、更稳。

调试版（控制台 + dry-run，不动鼠标）：

```text
answer_bot\start_hotkey_deepseek_debug.bat
```

如果以后改了 Claude Code 那个 bat 的路径，改两个启动 bat 里的 `CC_BAT` 变量即可。

### 当前发给哪个 AI？

**不是豆包 UI。**

你之前双击 bat 时，`run.log` 实际显示的是：

```text
当前 AI：kind=anthropic base=http://localhost:1234/v1 model=qwen/qwen3.5-35b-a3b
```

也就是 **localhost:1234 的本地 Qwen**，不是豆包。该本地服务当时没有启动，所以日志里是
`WinError 10061 由于目标计算机积极拒绝`，F9 虽然触发了，但拿不到答案、不会移动鼠标。

另外，这台机器当前的 Windows TCP 排除范围是 `1192~1291`，**1234 正好在里面**，
本地服务在 1234 上监听会被拒绝（WinError 10013）。所以默认端口已改成 **12345**。

注意：bat 从资源管理器启动时继承的是 **User/系统环境变量**；Claude Code 会话里的
`ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic` 不会自动带过去。这是为什么
bat 用的是 localhost:1234 的本地 Qwen 配置，而命令行里测试用的是 DeepSeek。

当前 `config.json` 已改成 **OpenAI 兼容的本地 Qwen**：

```json
"api": { "kind": "openai" },
"openai": {
  "base_url": "http://localhost:12345/v1",
  "api_key_env": "OPENAI_API_KEY",
  "model": "qwen/qwen3.5-35b-a3b"
}
```

启动时会在 `run.log` 打印实际目标；如果服务没开，会弹窗/日志提示：

```text
模型服务连接失败：http://localhost:12345/v1 model=qwen/qwen3.5-35b-a3b ...
请先启动本地模型服务（例如 LM Studio 的 localhost:12345）...
```

处理方式：

1. **继续用本地 Qwen**：先启动 LM Studio（或其它 OpenAI 兼容服务），监听 **12345**
   （不要用 1234，已被 Windows 排除），加载 `qwen/qwen3.5-35b-a3b`，然后重新双击
   `start_hotkey.bat`。如果你的 LM Studio 只能用别的端口，把 `config.json` 的
   `openai.base_url` 改成同一个端口即可。
2. **改用 DeepSeek（Anthropic 兼容）**：已准备好 `answer_bot/config.deepseek.json`。
   在 `start_hotkey.bat` 的启动行加上 `--config answer_bot\config.deepseek.json`，或手动：
   ```bat
   python -m answer_bot.hotkey --live --config answer_bot\config.deepseek.json
   ```
   并把 User 环境变量 `ANTHROPIC_API_KEY` 设为 DeepSeek key。
   如果你希望把 DeepSeek 作为默认，也可以直接把 `config.json` 的 `api.kind` 改成
   `"anthropic"`，并填 `base_url` / `model`。
3. **改用豆包（火山方舟 Ark）**：
   - `api.kind = "openai"`
   - `openai.base_url = "https://ark.cn-beijing.volces.com/api/v3"`
   - `openai.api_key_env = "ARK_API_KEY"`
   - `openai.model = "<推理接入点 ID>"`

豆包 UI 的“截图答题”仍然不走：它需要切前台/贴图，和“不离开题目环境”冲突。

---

## 3. 目标窗口：Chrome / WPS / 全屏 / CDP

`config.json` 的 `target.mode`：

| mode | 说明 |
| --- | --- |
| `window`（默认） | `PrintWindow(hwnd, hdc, 2)` 后台截图；Chrome 实测可用，不用切前台 |
| `screen` | `ImageGrab.grab()` 全屏截图；适合浏览器 F11 全屏、且没有窗口遮挡 |
| `cdp` | Chrome DevTools `Page.captureScreenshot`；最干净，但 Chrome 需要 `--remote-debugging-port` |

Chrome 默认配置：

```json
"target": {
  "mode": "window",
  "window_keywords": ["百度文库", "职业病100道题", "Google Chrome"],
  "exclude_keywords": ["豆包", "WorkBuddy", "Visual Studio Code", "Everything"],
  "class_contains": "Chrome_WidgetWin_1"
}
```

- 先按 `window_keywords` 顺序匹配；第一个有命中的关键字里取**面积最大**的窗口。
- 如果关键字都没命中，会退回“类名匹配 + 排除词过滤”的最大窗口。
- 页面标题变化时，用 `--window-keyword 关键字` 覆盖，或 `--hwnd` 直接指定。
- Chrome 的类名是 `Chrome_WidgetWin_1`；WPS 是 `XLMAIN`。要切回 WPS：

```bat
python -m answer_bot.main --mode window --class-contains XLMAIN --window-keyword 2025年职业病 --once --dry-run
```

也可以把 `config.json` 里的 `class_contains` 改成 `"XLMAIN"`，或用 `--hwnd` 直接指定。

### CDP 模式（可选）

```bat
chrome.exe --remote-debugging-port=9222 --user-data-dir=D:\temp\chrome-answer
```

浏览器 F11 全屏后：

```bat
python -m answer_bot.main --mode cdp --cdp-endpoint http://127.0.0.1:9222 --once --dry-run
```

CDP 截图是页面视口（不含浏览器工具栏）。全屏时按屏幕尺寸自动换算；非全屏请在 `cdp.origin` / `cdp.scale` 标定，或干脆用 `window` 模式。

> 本机 Chrome 的 GPU 合成没有让 PrintWindow 黑屏（实测 std≈30），所以默认用 `window` 模式。若你的机器黑屏，会自动回退屏幕截图；仍不行就上 CDP。

---

## 4. 版面检测（重点）

### 当前屏幕最上面的完整题目

**不再限定题号必须是 1**：滚动到第 5 题，就答第 5 题。

1. 找含 `单选题/多选题/选择题/判断题...` 的大题头（如果有）。
2. 从屏幕上到下找任意题号开头、长度 > 10、含中文的行：
   - `^\d{1,3}[、.．:：)]`
   - `^\d{1,3}\s+汉字`
   - `^\d{1,3}汉字`（OCR 常把 `5.` 的句点漏掉）
3. 该行下方 600px 内至少找到 **2 个** `A.` 选项行，且第一行选项距题干不超过 200px，否则换下一个候选。
4. 取满足条件的**最上面**那道题；标题/页眉（含“道题、题库、姓名、考号、单选题、试卷”等）会被排除。
5. 在它下方找同列的下一道题号作为块边界；找不到就用当前题 + 500px。
6. 想强制只做第 1 题：把 `layout.require_q1` 改成 `true`。

### 选项

- 选项行正则：`(?<![A-Za-z0-9])([A-E])(?:\s*[.．、:：]|\s*(?=[0-9\u4e00-\u9fff]))`
- 同一行可以有多个选项（WPS 实测 `A.其他疾病或异常B.复查`），按正则切段。
- Chrome 百度文库是“一行一个选项”，WPS 是“多个选项一行”，代码都支持。
- **横向排列/无标点**也支持：例如 `A2011年12月31日B2002年5月1日 C2012年5月1日`。
  单个选项框如 `C2012年...` 会取最左侧第一个窄墨迹段作为字母 C。
- **正文列过滤**：Chrome 页面有左侧目录、右侧 AI 面板。用 Q1 与选项行的横向范围锁定正文列，避免把侧栏文字拼进题干/选项（`layout.column_filter`）。

### 字母坐标（核心）

对每个选项 OCR 框单独裁图，做列投影：

1. 灰度 + 二值化（`gray < 150`；深色主题自动反转）。
2. 列求和得到“有墨迹”的列。
3. 细间隙合并（`fine_gap=2`），识别两类候选：
   - **字母 + 点**：宽 5~18 的窄段，紧跟宽 1~4、间隙 ≤3 的点。
   - **字母与点已连在一起**：宽 5~18，且到下一段文字间隙 ≥5（Chrome 实测）。
4. 候选数量 == 该行 OCR 文本里的 A/B/... 数量 → 按 x 顺序配对。
5. 候选偏多 → 用 RapidOCR `text_recognizer` 只识别小图（rec-only）辅助确认 A~E，过滤误检。
6. 候选偏少 → 走原方案的自适应 G（4/5/6/8/10/3），窄段宽度 6~24，数量匹配就用。
7. 仍不匹配 → 只估算第一个字母位置，标记 `reliable=false`，**本轮不移动鼠标**。

WPS 实测校准（3440×1392，origin 0,0）：

| 选项 | 字母中心 x | y |
| --- | --- | --- |
| A | 1421.5 | 455.5 |
| B | 1582.5 | 455.5 |
| C | 1674.5 | 454.0 |
| D | 1774.0 | 454.0 |
| E | 1904.0 | 454.5 |

Chrome 百度文库实测（窗口 origin=(853,0)）：

| 选项 | 屏幕 x | 屏幕 y |
| --- | --- | --- |
| A | 1277 | 633 |
| B | 1276 | 682 |
| C | 1276 | 727 |
| D | 1277 | 776 |

这些值每轮都重新计算，不缓存；WPS/浏览器缩放、滚动后会自动变化。

---

## 5. 答案来源

`config.json` 的 `answer.source`：

| source | 说明 |
| --- | --- |
| `api`（默认） | Anthropic 兼容 / OpenAI 兼容；完全后台 |
| `file` | 文件桥：写 `queue/task_<id>.json`，等人/模型写 `queue/answers/<id>.json` |
| `fixed` | 固定答案，用于校准；默认 `["C"]` |

### OpenAI 兼容（当前默认：本地 Qwen）

`config.json` 默认：

```json
"api": { "kind": "openai" },
"openai": {
  "base_url": "http://localhost:12345/v1",
  "api_key_env": "OPENAI_API_KEY",
  "model": "qwen/qwen3.5-35b-a3b"
}
```

请求 `POST {base}/chat/completions`，`max_tokens=1000`，`temperature=0`。
需要先启动 LM Studio（或其它 OpenAI 兼容服务）监听 **12345**（1234 被 Windows 排除）。
热键模式启动时会用
`GET {base}/models` 做连通性检查；连不上会弹窗/写日志。

### Anthropic 兼容（可选：DeepSeek）

```json
"api": {
  "kind": "anthropic",
  "base_url": "https://api.deepseek.com/anthropic",
  "model": "deepseek-flash[1m]",
  "api_key_env": "ANTHROPIC_API_KEY"
}
```

请求 `POST {base}/v1/messages`，只拼接 `content` 里 `type == "text"` 的块，忽略 `thinking`。
DeepSeek 端点实测：Chrome 第 1 题返回 `A`，WPS 第 1 题返回 `C`，耗时约 1.5~2.6s。

### 火山方舟 Ark（豆包）

```json
"api": { "kind": "openai" },
"openai": {
  "base_url": "https://ark.cn-beijing.volces.com/api/v3",
  "api_key_env": "ARK_API_KEY",
  "model": "你的推理接入点 ID"
}
```

### 答案解析

- 先找最后一个含 `answer/answers/letters` 的 JSON 对象。
- 失败则抓独立字母 `A~E`（全角自动转半角）。
- 只保留本轮真实检测到的选项字母；非法字母丢弃。
- 一个都没有 → 本轮不动鼠标。
- `votes > 1` 时多数投票；没有过半则用第一次有效作答。

### 文件桥

每轮写：

```
answer_bot/queue/task_<id>.json      题目、选项、坐标、answer_file 路径
answer_bot/queue/last_capture.png    当前截图
answer_bot/queue/answers/<id>.json   你/模型写 {"answer":["C"]}
```

`file_bridge.timeout` 默认 25s。适合“截图发给我、我写答案文件”的人工介入模式。

---

## 6. 鼠标动作

- 单选：`moveTo` 一次，停在该字母上。
- 多选：`rounds` 轮（默认 2），每点 `dwell` 秒（默认 1.0），两遍后停在最后一个字母。
- **绝不 click / 绝不激活窗口 / 绝不 Alt+Tab / 绝不按键**。
- 任一答案字母未定位或坐标不可靠 → 整轮放弃移动，不猜。
- `pyautogui.FAILSAFE=True`；鼠标甩到左上角会触发，主程序正常退出。

---

## 7. 30 秒排程（含“超过 30s 用下一个 30s”）

独立循环 `main.py`：

```
t0 = 本轮循环开始
每个槽位 target = t0 + k*30
本轮结束后：
  elapsed = now - t0
  k = ceil(elapsed/30)
  如果 k*30 <= elapsed：k += 1
  等待到 t0 + k*30
```

效果：

| 本轮耗时 | 下一轮开始 |
| --- | --- |
| 5s | t0+30 |
| 29.9s | t0+30 |
| 30s | t0+60 |
| 45s | t0+60（跳过已错过的 t0+30） |
| 75s | t0+90（跳过 t0+30、t0+60） |

所以模型 thinking 超过 30s 时，不会“完成后立刻下一轮”越拖越偏，而是直接使用下一个 30s 窗口。

### 在 game_assistant 里

已新增两个技能按钮：

- `答题助手(一轮)`：执行一轮，输出 `RETURN:<等待秒数>`。
- `答题助手(循环)`：内部循环版，OCR 模型只加载一次。

推荐用 game_assistant 自己的 for 循环（`answer_bot_cycle_loop.csv`）：

```
for开始 100000
答题助手(一轮)  -> wait
延迟 wait
for结束
```

`答题助手(一轮)` 会把“距离下一个 30s 槽位”的秒数写进 `wait`，`延迟 wait` 再睡这么久。它用 `answer_bot/state/schedule.json` 记录 `t0`，所以每轮是新进程也能保持同一条 start-to-start 时间轴；同时会从等待里扣掉下一次 OCR 模型加载耗时（实测约 0.5s）。

另外：

- `answer_bot_internal_loop.csv`：一行 `答题助手(循环) 18 30`。18×30s≈9min，低于 game_assistant 单个技能的 600s 超时；想跑更久就把它放进 for 循环。
- `answer_bot_dry_once.csv`：单轮 dry-run，用于校准。
- 想真正移动鼠标：在 `答题助手(一轮)` 的参数2填 `live`（或把 `config.json` 的 `answer.dry_run` 改成 `false`）。

---

## 8. 主要配置项

```json
{
  "target": {
    "mode": "window",
    "window_keywords": ["百度文库", "职业病100道题", "Google Chrome"],
    "class_contains": "Chrome_WidgetWin_1",
    "allow_screen_fallback": true
  },
  "answer": {
    "source": "api",
    "dry_run": true,
    "votes": 1,
    "skip_unchanged": false
  },
  "api": {
    "kind": "anthropic",
    "max_tokens": 1000,
    "temperature": 0,
    "timeout": 60
  },
  "pointer": {
    "duration": 0.25,
    "dwell": 1.0,
    "rounds": 2
  },
  "schedule": {
    "interval": 30.0,
    "max_cycles": 0
  }
}
```

- `skip_unchanged=true`：题干 hash 不变时复用上一轮答案，省 API 费用；默认关闭（按你的要求）。
  注意：`答题助手(一轮)` 每轮是新进程，缓存不跨轮；要跨轮复用请用 `main.py` / `答题助手(循环)`。
- `votes=2/3`：多次投票；每次都有完整 `max_tokens`，耗时会叠加，超过 30s 会自动跳槽。
- `api.timeout` 默认 60s，允许模型 thinking 超过 30s；排程会处理跳槽。

---

## 9. 调试顺序（建议照做）

1. `--capture-only`：确认截图完整、不是黑屏、origin 正确。
2. `--once --dry-run --source fixed`：看 `last_annotated.png` 的题目框和 A~E 圆圈是否准确。
3. `--once --dry-run --source api`：确认答案合理、坐标正确。
4. `--once --live --source api`：先只单遍短 dwell，肉眼确认鼠标停在正确字母。
5. 最后改 `dwell=1.0`、`rounds=2`、`dry_run=false`，用 `pythonw` 后台跑。

重点检查：

- OCR 合并的 A+B 行：圆圈应分别落在 A 和 B 上。
- Chrome 左侧目录/右侧 AI 面板：题干和选项不应混入侧栏文字。
- DPI 缩放：不声明 DPI 感知会整体偏移；本程序在导入 pyautogui 前已 `SetProcessDpiAwarenessContext(-4)`。

---

## 10. 常见问题

| 现象 | 处理 |
| --- | --- |
| 截图黑屏/空白 | 程序会自动回退屏幕截图；仍不行用 `--mode cdp` 或 F11 全屏 + `--mode screen` |
| 选错窗口 | `--list-windows` 看 hwnd/类名；用 `--window-keyword` 或 `--hwnd` |
| 找不到题目/选项 | 看 `logs/last_ocr.json`；调 `layout.q1_min_chars` / `q1_first_option_gap_px` / `q1_min_option_count` |
| 题干混入侧栏 | 确保 `layout.column_filter=true`；或调 `column_margin_px` / `column_scan_px` |
| 圆圈偏左/偏右 | 看 `last_annotated.png`；OCR 框是否把两个选项合并；确认 DPI/窗口 origin |
| 模型正文为空 | `max_tokens` 至少 900~1200；当前默认 1000，thinking 会吃 token |
| 全角字母 | 解析已 NFKC 归一化 |
| F9 好像没反应 | 先看 `logs/run.log`；屏幕模式会锁定最上面的完整题目，且需要 API 成功。模型服务没开时会弹窗/日志提示 |
| bat 窗口一闪而过 | 正常：`start_hotkey.bat` 用 `pythonw` 隐藏运行。想看日志用 `start_hotkey_debug.bat` |
| API 401 / 连接被拒绝 | 当前默认是 `http://localhost:12345/v1` 的本地 Qwen；先在 LM Studio 启动服务，或改 `config.json` 切到 DeepSeek/Ark |
| 想用 Claude Code 那个 DeepSeek | 双击 `start_hotkey_deepseek.bat`；它从 `claude-code-deepseek4-with-skills.bat` 读取 base/model/key，直接调用同一个 DeepSeek 端点 |
| 本地 1234 端口连不上 | 本机 Windows TCP 排除范围 `1192~1291` 包含 1234；把 LM Studio 端口改成 **12345**，并保持 `openai.base_url` 一致 |
| 鼠标坐标整体偏移 | 不要混用缩放后的坐标；PrintWindow 截图 origin 是窗口左上角，代码已加 |
| game_assistant 技能 600s 超时 | 用 `答题助手(一轮)` + 延迟 wait；或 `答题助手(循环)` 只跑 18 轮 |

---

## 11. 文件清单

```
answer_bot/
  main.py            CLI / 30s 调度入口
  hotkey.py          F9/F10 热键模式（只截当前屏幕）
  runner.py          单轮流水线 + 30s 排程 + 状态文件
  capture.py         DPI / 找窗口 / PrintWindow / 屏幕回退 / CDP
  layout.py          OCR 归一化 / 当前最上面题目 / 选项 / 正文列过滤
  locate.py          列投影 / rec 确认 / 自适应 G / 兜底
  answer_api.py      Anthropic / OpenAI / fixed / 投票 / 解析
  answer_file.py     文件桥
  pointer.py         moveTo / 多选两轮 / failsafe
  annotate.py        last_annotated.png
  config.py          默认配置 + 合并
  config.json        当前配置（默认本地 Qwen :12345）
  config.deepseek.json  DeepSeek 配置备选
  requirements.txt
  README.md
  start_hotkey.bat        热键模式启动（本地 Qwen，pythonw 隐藏）
  start_hotkey_debug.bat  热键调试版（本地 Qwen，控制台 + dry-run）
  start_hotkey_deepseek.bat        复用 Claude Code 的 DeepSeek 端点/key（pythonw）
  start_hotkey_deepseek_debug.bat  同上，控制台 + dry-run
  start_answer_bot.bat    30s 后台循环
  logs/              运行日志与标注图
  queue/             文件桥
  state/             30s 排程状态

skill_function/
  answer_bot_cycle.py    game_assistant 单轮技能（返回 wait）
  answer_bot_loop.py     game_assistant 内部循环技能

answer_bot_cycle_loop.csv    推荐：for + 单轮 + 延迟 wait
answer_bot_internal_loop.csv 内部循环 18 轮
answer_bot_dry_once.csv      单轮 dry-run
```
