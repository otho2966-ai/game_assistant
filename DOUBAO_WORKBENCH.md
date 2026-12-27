# 豆包工作台（TAB 界面）+ 关于 JS 前端的结论

## 0. 先回答你的三个问题

### 问题1：界面改成 JS 前端是否更方便？

**不一定。** 对这个项目来说，PyQt5 已经有：

- 本地文件访问；
- 长期运行的进程；
- 全局热键（F9/F10，现在加 F8）；
- 现成的按钮/技能/日志体系。

再加一个 PyQt TAB 是最短路径。  
JS 前端只有在你想做更现代的界面、富文本、图表、远程访问时才值得引入；它不会自动让 Agent 更聪明。

### 问题2：JS 前端是否不能控制本地文件、不能长期激活、全局快捷键不能响应？

要分清楚是哪种 JS：

| 形态 | 本地文件 | 长期运行 | 全局快捷键 |
| --- | --- | --- | --- |
| 纯浏览器 JS（普通网页） | 不能直接读写任意本地文件（浏览器沙箱） | 标签页可能被节流/休眠 | 不能注册系统级全局热键 |
| Electron / Node 前端 | 可以（Node 文件 API） | 可以 | 可以（globalShortcut） |
| 浏览器 JS + Python 后端 | 可以（由 Python 执行） | 可以（Python 服务常驻） | 需要 Python/Electron 帮忙注册 |

所以你的担心对“纯浏览器 JS”成立，对“Electron/Node + Python 后端”不成立。  
但既然 project 已经是 PyQt5，直接加 TAB 最省事。

### 问题3：怎么加 TAB、输入、输出、自动分拣？

已经实现：

- 新增 `doubao_bot/workbench.py`，提供 `DoubaoWorkbench(QWidget)`；
- `game_assistant_v2.py` 新增第 4 个 TAB：`🤖 豆包工作台`；
- 新增全局热键 **F8**：切到豆包工作台并聚焦输入框；
- 工作台内部再分 4 个分类页：
  - **解释**：文字说明、结论
  - **代码**：``` 代码块
  - **工具/文件**：bash、read_file、write_file、count_lines、list_dir、see_screen 的调用和结果
  - **日志**：步骤、决策、错误

---

## 1. 离 DSH 远一点，回到 game_assistant

DSH 这条链路已经证明能通：

```text
DSH → 桥(19000) → 豆包 → 桥 → DSH
```

但 DSH 的 Web 客户端没有把结果显示出来，且它的依赖/插件/会话体系维护成本高。
你的目标不是“维护一个 DSH”，而是：

> 在 game_assistant 里输入任务，豆包规划，Python 执行本地操作，结果自动分拣显示。

这件事用 `agent_core + workbench` 就能完成，不需要 DSH。

---

## 2. 工作台长什么样

```text
┌──────────────────────────────────────────────────────────────┐
│ 话题: [自动/答题专用/编程专用]  工作区: [D:/.../workspace]   │
│ [只读] [发送] [停止] [清空]                                  │
├───────────────────────────┬──────────────────────────────────┤
│ 对话                      │ 解释 | 代码 | 工具/文件 | 日志   │
│ 你: 统计 teacher_answer.md│ 这份文档主要讲...                │
│ 豆包: 559                 │                                  │
│                           │ 工具: count_lines(...)           │
│                           │ 结果: {"lines":559}              │
├───────────────────────────┴──────────────────────────────────┤
│ 输入任务...                                      [发送 Ctrl+Enter] │
└──────────────────────────────────────────────────────────────┘
```

### 自动分拣规则

1. **豆包决策层**
   - `{"type":"tool_call","name":"bash",...}` → 工具/文件页
   - `{"type":"final","content":"..."}` → 进入分类
2. **final 内容分类**
   - `classify_output()` 按 ``` 代码围栏拆成 `text` / `code`
   - text → 解释页
   - code → 代码页
3. **工具调用**
   - `bash`、`read_file`、`write_file`、`count_lines`、`list_dir`、`see_screen`
   - 调用参数和真实结果都进工具页
4. **日志**
   - 第几步、提示词长度、决策类型、错误

对应的分类结果还会写：

```text
doubao_bot/logs/agent_tuples.jsonl
```

---

## 3. 底层循环

```text
用户任务
  ↓
豆包: tool_call / final
  ↓
Python 执行工具（bash/文件/OCR）
  ↓
工具结果回喂给豆包
  ↓
继续直到 final
  ↓
classify_output 分拣 text/code
  ↓
UI: 解释 / 代码 / 工具 / 日志
```

代码入口：

```text
doubao_bot/agent_core.py   agent_loop(..., on_event=..., should_stop=...)
doubao_bot/workbench.py    DoubaoWorkbench + DoubaoAgentThread
game_assistant_v2.py       create_ui() 里新增 TAB
```

`agent_loop` 事件：

- `step`：开始第 N 步
- `decision`：豆包的 JSON 决策
- `tool_call`：准备执行工具
- `tool_result`：工具真实结果
- `final`：最终回答 + 分类元组
- `error` / `stopped`

---

## 4. 怎么启动

### 独立窗口（推荐先这样试）

先确保豆包带调试端口并登录：

```bat
D:\code\game_assistant\restart_doubao_debug.bat
python -m doubao_bot.cli status
```

然后：

```bat
D:\code\game_assistant\start_doubao_workbench.bat
```

或：

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.workbench
```

### 在游戏辅助里

直接启动 `game_assistant_v2.py`，切到：

```text
🤖 豆包工作台
```

全局热键：

```text
F8  = 切到豆包工作台并聚焦输入
F9  = 运行脚本
F10 = 停止脚本
```

如果在别的程序里按 F8 也能切回来，因为热键是 Win32 `RegisterHotKey` 注册的。

---

## 5. 输入示例

```text
用 count_lines 统计 teacher_answer.md 有多少行，只回答数字。
```

```text
读取 README.md，告诉我这个项目怎么启动答题助手。
```

```text
在 workspace 创建 hello.py，打印 hello，然后运行它。
```

```text
看一下当前屏幕，告诉我屏幕上的主要文字。
```

```text
帮我检查 doubao_bot/agent_core.py 有没有明显 bug，列出 3 条。
```

---

## 6. 安全

- 工作区默认 `D:\code\game_assistant\workspace`；
- 文件路径做了 workspace 越界检查；
- `bash` 拦截明显危险命令（`rm -rf`、`del /s`、`format`、`shutdown` 等）；
- “只读”勾选框会禁止 `write_file`，但 **bash 仍可能写文件**；
- 这不是安全沙箱；真正的沙箱需要 Windows ACL/容器/受限用户。
- 重要操作前建议先勾“只读”，确认工具调用和结果后再放开。

---

## 7. 只有豆包 + game_assistant，能不能做 DSH 的活？

能做一个**很大的子集**：

| 能力 | 豆包 + game_assistant |
| --- | --- |
| 对话/问答 | 有 |
| 代码生成 | 有 |
| 读写本地文件 | 有（工具） |
| 跑命令 / 看结果 | 有（bash + 回喂） |
| 错误反馈循环 | 有（tool result → 豆包） |
| 自动分拣解释/代码/工具 | 有 |
| 全局热键 | 有（F8/F9/F10） |
| 截图/OCR（眼睛） | 有（see_screen / vision） |
| 专用话题分类 | 有（qa/code） |
| 插件/skills | 可以用 Python 工具、技能按钮、MCP 逐步加 |
| 成熟沙箱/权限 | 弱，需要自己加 |
| 子 Agent / 复杂会话管理 | 弱，需要自己加 |
| DSH 全部第三方插件 | 不能直接用；要移植或走 MCP |

瓶颈不在“能不能做”，而在：

1. 豆包桌面版没有原生 function calling，我们用 JSON 协议模拟；
2. 单会话串行，速度 5~20 秒/回合；
3. 长上下文/长工具结果需要截断；
4. 没有 DSH 那种成熟沙箱/插件生态。

对“个人本地 coding/文件/命令助手”来说，这套已经够用，而且比维护 DSH 简单得多。

---

## 8. 文件清单

```text
doubao_bot/workbench.py     PyQt5 TAB 工作台
doubao_bot/agent_core.py    Agent 循环、工具、JSON 解析、分类
start_doubao_workbench.bat  独立启动工作台
game_assistant_v2.py        新增“🤖 豆包工作台”TAB + F8 热键
DOUBAO_WORKBENCH.md         本文件
```
