# 豆包 CLI / Agent 进度记录

> 目标：让豆包只当“大脑”，由本机脚本当“手和眼睛”，形成可循环的 Agent：
> 豆包输出 JSON 决策 → Python/脚本执行 → 结果回喂豆包 → 直到 final。
> 豆包由此获得操作本地电脑、感知硬件/软件/文件、上网、看屏幕、发图片、鼠标键盘等能力。

更新于 2026-11-21（实测通过）。路径统一用正斜杠书写，Windows 下同样可用。

---

## 1. 总体架构

```text
用户任务
  ↓
豆包桌面版（CDP 9222，纯文字对话，输出 JSON 决策）
  ↓  {"type":"tool_call","name":"...","arguments":{...}}  或  {"type":"final","content":"..."}
doubao_bot/agent_core.py：提示词渲染 / JSON 解析 / 路由 / 工具执行 / 反馈循环
  ↓
工具层：bash、powershell、文件、系统信息、进程、上网、截图OCR、视觉发图、脚本按钮(run_skill)
  ↓  工具结果回喂
豆包 → ... → final
```

三条入口共用同一套核心：
- `python -m doubao_bot.agent "任务"` —— 独立 CLI Agent
- F8 `豆包工作台`（PyQt5）—— GUI 对话
- `doubao_bot/proxy.py` —— OpenAI 兼容桥（19000），让 DSH / Claude Code 把豆包当模型后端（手脚由对方提供）

---

## 2. 运行前置（豆包调试端口）

豆包必须带 `--remote-debugging-port=9222` 启动并已登录。

```bat
:: 自动判断：端口已开就跳过；未开就结束豆包再用调试端口启动
python skill_function/doubao_status.py restart http://127.0.0.1:9222 D:/programs/Doubao/app/Doubao.exe 25

:: 只查端口（快，不连聊天页）：ok / no_port
python skill_function/doubao_status.py port http://127.0.0.1:9222

:: 完整状态
python -m doubao_bot.cli status
:: 或手动双击
restart_doubao_debug.bat
```

`doubao_status.py` 现有动作：`status`（完整检查）、`port`（只查端口）、`launch/ensure`（端口没开才启动）、`restart`（先结束再带调试端口启动）。

重要经验：
- 在“运行命令”里直接调 `restart_doubao_debug.bat` 会卡住：bat 用 `start` 拉起的 GUI 豆包会继承捕获管道，导致 `subprocess.communicate()` 等不到 EOF。脚本里请用原生 `豆包状态 restart`（先 taskkill，再 `Popen(close_fds=True, DEVNULL)` 启动并等端口）。
- 已修 `restart_doubao_debug.bat` / `start_doubao_debug.bat`：`>/dev/null` 改为 `>nul`（原来 taskkill 那行根本不执行）、LF 改为 CRLF、`start` 行加 `>/dev/null 2>&1`。bat 仍保留给手动双击使用。

---

## 3. 核心模块

已有：
- `doubao_bot/agent.py`：独立 Agent CLI
- `doubao_bot/agent_core.py`：提示词、JSON 协议、路由、工具执行、agent_loop
- `doubao_bot/proxy.py`：OpenAI 兼容桥
- `doubao_bot/workbench.py`：豆包工作台 GUI
- `doubao_bot/chat.py`、`cdp.py`：豆包 CDP 会话
- `doubao_bot/vision.py`：`see_screen` 截图 + OCR
- `doubao_bot/agent_config.json`：qa/code 专用话题 id
- `DOUBAO_AGENT_DSH.md`：原架构说明

本次新增：
- `doubao_bot/pcsense.py`：`run_powershell`、`web_search`（Bing 优先，搜狗/百度兜底，解析标题/链接/摘要）、`web_fetch`（网页转纯文本）、`system_info`（硬件/系统/显卡/磁盘/已装软件）、`list_processes`、`html_to_text`、`danger_hit`、`trunc`
- `doubao_bot/tools_registry.py`：把 `button_config.csv` 的脚本按钮桥接成 Agent 工具；`load_catalog`（按 CSV 修改时间热加载）、`resolve`、`catalog_text`、`run_button`（只读策略 + 危险命令拦截）
- `doubao_bot/vision_upload.py`：真正的视觉输入（见第 6 节）
- `skill_function/move_to_question.py`：移动到题头
- `skill_function/powershell.py`、`web_search.py`、`web_fetch.py`、`system_info.py`、`list_processes.py`
- `skill_function/doubao_agent.py`：把 Agent 包成脚本按钮
- `skill_function/doubao_vision.py`：把“发图问豆包”包成脚本按钮

---

## 4. Agent 工具（共 15 个）

| 工具 | 作用 |
|---|---|
| `bash` | 在 workspace 内运行 cmd.exe 命令 |
| `read_file` / `count_lines` / `write_file` / `list_dir` | 读写文件、统计行数、列目录 |
| `see_screen` | 截屏 + OCR，返回屏幕文字 |
| `powershell` | 执行 PowerShell 命令 |
| `system_info` | 硬件/系统/显卡/磁盘/已装软件 |
| `list_processes` | 按内存降序列出进程 |
| `web_search` | 上网搜索（Bing 优先，搜狗/百度兜底） |
| `web_fetch` | 抓取网页并转纯文本 |
| `list_skills` | 列出全部脚本按钮（名称/文件/参数顺序/说明） |
| `run_skill` | 调用任意脚本按钮（鼠标、键盘、截图、找图、OCR、窗口、打开网址、答题流程等） |
| `ask_image` | 把本地图片发给豆包（视觉输入）并提问 |
| `see_and_ask` | 截当前屏幕直接发给豆包并提问（比 OCR 更像人眼） |

工具协议（豆包输出）：

```json
{"type":"tool_call","name":"system_info","arguments":{}}
{"type":"tool_call","name":"run_skill","arguments":{"name":"click","args":["100","200"]}}
{"type":"final","content":"最终回答"}
```

`run_skill` 让豆包用上已有的脚本按钮。常用按钮：`click`、`move_mouse`、`drag_mouse`、`scroll`、`keypress`、`input_text`、`paste_text`、`hotkey`、`screenshot`、`find_image`、`ocr`、`find_window`、`activate_window`、`open_url`、`question_ocr`、`移动到选项` 等。程序先用 `list_skills` 查参数顺序，再 `run_skill` 调用。

---

## 5. 脚本按钮（button_config.csv）

`button_config.csv` 现有 69 个按钮行，其中 57 个有 Python 实现，Agent 可见/可调用。本次新增：

| ID | 按钮 | 文件 | 参数 |
|---|---|---|---|
| 62 | 移动到题头 | move_to_question.py | json_path, move, return_mode, config_path, mode |
| 63 | 网页搜索 | web_search.py | query, max_chars |
| 64 | 网页抓取 | web_fetch.py | url, max_chars |
| 65 | 系统信息 | system_info.py | （无） |
| 66 | 进程列表 | list_processes.py | top |
| 67 | PowerShell | powershell.py | command, timeout |
| 68 | 豆包Agent | doubao_agent.py | task, workspace, max_steps, route, readonly, json |
| 69 | 豆包看图 | doubao_vision.py | image_path, question, new_chat, timeout, clear_first |

新增按钮的方法（Agent 自动可用，按 CSV 修改时间热加载）：
1. 写 `skill_function/xxx.py`：`python xxx.py 参数1 参数2 ...`，输出结果并 `print("RETURN:...")`；
2. 在 `button_config.csv` 加一行（按钮名称、Emoji、功能ID、Python文件、参数1~6、返回参数、功能描述）。

---

## 6. 视觉输入：把图片真正发给豆包

原理：豆包聊天页有隐藏的 `<input type="file" multiple accept="...png/jpeg/jpg/webp...">`。
用 CDP `DOM.setFileInputFiles` 直接设置文件，触发前端上传，再输入问题、点发送。核心调用：

```python
s.call("DOM.enable")
doc = s.call("DOM.getDocument", {"depth": 0})
nodes = s.call("DOM.querySelectorAll", {
    "nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"})["nodeIds"]
s.call("DOM.setFileInputFiles", {"files": [绝对路径], "nodeId": nodes[0]})
```

设计取舍：剪贴板贴图 / 拖拽事件都不如直接设置 file input 稳定，故选此方案。

`doubao_bot/vision_upload.py` 提供：
- `ask_image(paths, question, ...)`：上传 1 张或多张图片 + 提问，返回清洗后的回答
- `see_and_ask(question, workspace, ...)`：截当前屏幕 → 发给豆包 → 按问题回答
- `clean_visual_answer()`：去掉回答里夹带的时间戳、侧栏 UI 文案
- CLI：`python -m doubao_bot.vision_upload --image ... --question ... [--new] [--clear-first] [--json]`

用法：

```bat
:: 单张
python -m doubao_bot.vision_upload --image D:/pics/a.png --question "这张图里是什么" --new

:: 多张
python -m doubao_bot.vision_upload --image a.png --image b.png -q "对比两张图" --json

:: 截屏直接问
python -c "from doubao_bot.vision_upload import see_and_ask; r,s=see_and_ask('屏幕上是什么', workspace='D:/code/game_assistant/workspace', new_chat=True); print(r.answer_text)"

:: 让 Agent 自主看屏
python -m doubao_bot.agent "看一眼当前屏幕，告诉我打开了哪些窗口"
```

注意：图片会上传到豆包服务器；未发送的附件会留在输入框，没有稳定的删除按钮，可用 `--clear-first` 重载页面清空。

---

## 7. teacher_answer.csv 的改动

现在开头是“检测豆包是否已启动，未启动则自动启动，已启动则跳过”：

```text
1  if开始  豆包状态 port http://127.0.0.1:9222
2    输出   豆包已在运行（调试端口 9222 就绪），跳过启动
3    设定变量 state=ok
4  否则
5    输出   未检测到豆包调试端口：先结束豆包，再用 --remote-debugging-port=9222 启动
6    豆包状态 restart http://127.0.0.1:9222 D:/programs/Doubao/app/Doubao.exe 25   -> state
7  if结束
8  题目OCR      -> question   （同时把题头屏幕坐标写入 doubao_bot/last_question.json）
9  移动到题头   -> head       （把鼠标移到题头，提示“已开始”；豆包思考期间停在题头）
10 写入文件     -> wrote
11 运行命令     -> answer     （python -m doubao_bot.cli ask ... --quiet）
12 移动到选项   -> pos
13 输出 answer
14 输出 pos
```

相关改动：
- `skill_function/question_ocr.py`：payload 增加 `header`（题头 text/box/screen 坐标），写入 `last_question.json`
- `skill_function/move_to_question.py`（新）：读取题头坐标并 moveTo；缺 JSON 时兜底重新截图+OCR
- `doubao_status.py`：新增 `port` 和 `restart` 动作

---

## 8. 实测记录

- 豆包调试端口
  - 端口已开：`restart` 直接跳过，0.16s，exit=0
  - 端口关闭：`restart` 结束并重启，约 5s，端口恢复，exit=0
- teacher_answer 流水线
  - `题目OCR` 记录题头坐标 (392, 478)，`移动到题头` 实际把鼠标移到 (392, 478)
  - `cli ask` 返回答案 B，整条链路通
- Agent 端到端（豆包自己决策）
  - “调用 system_info 告诉我 CPU/内存/显卡” → 豆包调用 `system_info` → 回答 i5-14600KF / 31.8GB / RTX 4070 SUPER
  - “用 run_skill 调用 get_mouse_pos” → 豆包调用按钮 → 返回 (1066, 908) 并作答
- 能力验证
  - `system_info`：Windows 11 专业版、i5-14600KF、31.8GB、RTX 4070 SUPER、C/D 盘、200 个已装软件
  - `web_search`：Bing 返回结构化结果（标题/链接/摘要）
  - 只读模式：`run_skill click` 被拦截
- 视觉输入
  - 上传 `last_question.png` → 豆包回答页面标题“职业病题目”和题干“职业病诊断鉴定应当遵循哪些原则？”
  - `see_and_ask` 全屏截图 → 豆包用一句话描述屏幕内容
  - 清洗器去掉“今天 22:07 / 对话 / 项目 / 图像生成 / AI 表格 / PPT 生成 / 视频生成 / 更多技能”等噪声

---

## 9. 使用速查

```bat
:: 前置
restart_doubao_debug.bat
python -m doubao_bot.cli status

:: 独立 Agent
python -m doubao_bot.agent "列出当前目录并统计 py 文件数量"
python -m doubao_bot.agent --readonly "统计 D:/code/game_assistant 下有多少个文件夹"
python -m doubao_bot.agent --json "看当前屏幕，告诉我打开了哪些窗口"

:: Agent 工具示例（由豆包自行决定调用，这里只示意）
::   system_info / list_processes / web_search / web_fetch
::   run_skill(click/move_mouse/keypress/screenshot/find_image/ocr/open_url/...)
::   ask_image / see_and_ask

:: 视觉输入
python -m doubao_bot.vision_upload --image D:/pics/a.png -q "这是什么" --new

:: 工作台：F8

:: OpenAI 桥（给 DSH / Claude Code 当模型）
start_doubao_bridge.bat
:: baseURL http://127.0.0.1:19000/v1 ，模型名 doubao-desktop

:: CSV 里插入按钮：功能=豆包Agent 或 豆包看图
```

---

## 10. 安全与已知限制

- 不是安全沙箱：命令以当前 Windows 用户权限执行。只有灾难命令拦截（format/diskpart/shutdown/reg delete/rm -rf 等）、workspace 文件越界检查、`readonly` 只读模式。
- 鼠标/键盘是全局输入，会真实操作当前屏幕。
- 豆包桌面版没有原生 function calling，用“文本 JSON 模拟调用”，复杂多步任务可能不严格按协议输出。
- 单会话串行；每步约 5~20 秒，比原生 API 慢。
- 长上下文/长工具结果会截断（agent_core 有预算）。
- 视觉输入会把图片上传到豆包服务器；未发送附件无稳定删除入口。
- 新增脚本按钮：Agent 一侧按 `button_config.csv` 修改时间热加载；GUI 的功能按钮列表和技能列表在启动时加载，需要重启助手才显示。
- 测试期间在豆包“编程专用”及若干新对话里留下了测试图片/消息，可自行删除。

---

## 11. 后续可做

1. 浏览器 CDP 自动化：按 DOM 点击/输入网页，而不是靠屏幕坐标。
2. MCP server 化：把 system_info / run_skill / ask_image 等包成 MCP，DSH / Claude Code 直接调用。
3. 每步人工确认 / 权限分级（危险动作先确认）。
4. 把“题目截图 → 豆包看图作答”整条流水线替换现有 OCR+CLI 方案（适合含图/复杂排版的题）。
5. 多豆包窗口/话题并发调度。

---

## 12. 本次变更文件清单

新增：
- doubao_bot/pcsense.py
- doubao_bot/tools_registry.py
- doubao_bot/vision_upload.py
- skill_function/move_to_question.py
- skill_function/powershell.py
- skill_function/web_search.py
- skill_function/web_fetch.py
- skill_function/system_info.py
- skill_function/list_processes.py
- skill_function/doubao_agent.py
- skill_function/doubao_vision.py
- 豆包cli.md（本文件）

修改：
- doubao_bot/agent_core.py（工具定义与执行、提示词、导入）
- skill_function/question_ocr.py（题头坐标）
- skill_function/doubao_status.py（port/restart 动作、DEVNULL 启动）
- restart_doubao_debug.bat（>/dev/null→>nul、CRLF、start 重定向）
- start_doubao_debug.bat（同上）
- button_config.csv（新增 62~69 号按钮）
- teacher_answer.csv（自动启动豆包条件块 + 移动到题头步骤）
