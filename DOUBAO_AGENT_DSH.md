# 给豆包装上“手和眼睛”：豆包 Agent + DSH 桥

一句话：

> **豆包负责“想”，Python / DSH 负责“做”。**
> 豆包不能直接读写文件、跑命令、看屏幕；外层程序执行工具，再把结果回喂给豆包，
> 形成一个带反馈的 Agent 闭环。

本方案有三层：

```text
豆包桌面版（CDP，纯文字）
        ↑ 文字提示 / JSON 决策
        ↓
doubao_bot/agent_core.py   提示词、工具协议、JSON 解析、路由、分类
        ↑
        ├── doubao_bot/agent.py   独立豆包 CLI（自己带工具）
        └── doubao_bot/proxy.py   OpenAI 兼容桥（给 DSH / Claude Code 当模型）
```

---

## 0. 新增文件

```text
doubao_bot/
  agent_core.py     Agent 核心：提示词、工具协议、JSON 决策解析、路由、分类
  agent.py          独立豆包 Agent CLI（豆包 + 本地工具 + 反馈循环）
  proxy.py          OpenAI 兼容桥（DSH / Claude Code 把豆包当模型后端）
  vision.py         豆包的眼睛：截图 + OCR
  agent_config.json qa/code 两个专用话题和 workspace 配置

start_doubao_bridge.bat           启动 OpenAI 桥（19000）
dsh_doubao_settings.yaml.example  DSH settings.yaml 示例
dsh_doubao_profile_patch.yml      DSH cordis.patch.yml 覆盖行
dsh_doubao.env.example            DSH 的 DOUBAO_BRIDGE_KEY 示例
dsh_skills/doubao-eyes/SKILL.md   给 DSH 的“眼睛”技能（截图 + OCR）
DOUBAO_AGENT_DSH.md               本文件
```

---

## 1. 豆包怎么获得“手和眼睛”

### 1.1 工具

独立 Agent 当前提供：

| 工具 | 作用 |
| --- | --- |
| `bash` | 在 workspace 内运行 `cmd.exe` 命令，返回 returncode/stdout/stderr |
| `read_file` | 读 workspace 内的文本文件 |
| `count_lines` | 精确统计文本文件行数（避免 shell 引号问题） |
| `write_file` | 写/追加 workspace 内的文本文件 |
| `list_dir` | 列目录 |
| `see_screen` | 截当前屏幕 + RapidOCR，把屏幕文字返回给豆包（眼睛） |

`workspace` 默认：

```text
D:\code\game_assistant\workspace
```

文件路径做了 workspace 越界检查；`bash` 会拦截明显危险的命令
（`rm -rf`、`del /s`、`format`、`shutdown`、`reg delete` 等）。
这不是安全沙箱，只是防手滑。

### 1.2 反馈循环

```text
用户任务
  ↓
豆包：{"type":"tool_call","name":"bash","arguments":{"command":"dir"}}
  ↓
Python 执行 dir，得到 stdout/stderr
  ↓
把工具结果作为新消息再发给豆包
  ↓
豆包：{"type":"tool_call",...} 或 {"type":"final","content":"..."}
  ↓
直到 final，输出给用户
```

这就是“及时反馈”：豆包每一步都能看到真实执行结果，而不是凭空猜。

### 1.3 混合回答分类

豆包的混合回答（解释 + 代码 + 工具调用）用两种方式拆：

1. **JSON 决策协议**（给 Agent 用）

```json
{"type":"tool_call","name":"bash","arguments":{"command":"dir"}}
{"type":"final","content":"最终回答"}
```

2. **文本/代码元组**（给分类用）

`classify_output()` 会把 final 内容拆成：

```json
[
  {"kind":"text","text":"解释部分"},
  {"kind":"code","language":"python","code":"..."},
  {"kind":"text","text":"补充说明"}
]
```

并追加写入：

```text
doubao_bot/logs/agent_tuples.jsonl
```

你可以按 `kind` 自己再分类、入库、转发。

### 1.4 两个专用话题

`doubao_bot/agent_config.json`：

```json
{
  "qa":   {"title": "答题专用", "id": "..."},
  "code": {"title": "编程专用", "id": "..."}
}
```

`resolve_route()`：

- 请求里带 `tools` → `code`
- 用户消息含“代码/文件/命令/脚本/运行/调试/路径…” → `code`
- 其它 → `qa`

这样“回答”和“编程”天然分开，方便分类获取。
也可以在请求头强制：

```text
x-doubao-route: qa
x-doubao-route: code
```

---

## 2. 独立豆包 Agent（不依赖 DSH）

### 2.1 启动前

豆包要带调试端口运行，并保持登录：

```bat
D:\code\game_assistant\restart_doubao_debug.bat
python -m doubao_bot.cli status
```

创建两个专用话题（如果还没有）：

```bat
python -m doubao_bot.cli topic --key qa   --title 答题专用 --new
python -m doubao_bot.cli topic --key code --title 编程专用 --new
```

检查：

```bat
cat doubao_bot\agent_config.json
```

### 2.2 用法

```bat
cd /d D:\code\game_assistant

:: 只读任务
python -m doubao_bot.agent --workspace D:/code/game_assistant --readonly "列出当前目录，并告诉我 teacher_answer.md 有多少行"

:: 写文件 / 跑命令
python -m doubao_bot.agent --workspace D:/code/game_assistant "在 workspace 创建 hello.py，内容是打印 hello，然后运行它"

:: JSON 输出（含分类元组）
python -m doubao_bot.agent --json "读取 README.md 前 30 行并总结"
```

中间步骤会打印到 stderr，最终回答在 stdout。

### 2.3 眼睛

```bat
python -m doubao_bot.vision see-screen --json
```

或在 Agent 里让它调用 `see_screen`：

```text
帮我看一下当前屏幕，告诉我屏幕上的主要文字。
```

它会把截图保存到 workspace，并返回 OCR 文本。

---

## 3. 把豆包接到 DSH（使用 DSH 插件）

DSH（`D:\code\deepseek-harness`）本身是一个完整 Agent Harness：

- 有 bash / 文件系统 / 编辑器 / 沙箱 / 权限；
- 有 Cordis 插件体系；
- 有 MCP、skills、subagent；
- 有 Web / headless / ACP 等入口。

它的模型适配器 `@deepseek-ai/dsh-llm-deepseek` 本质上是：

```text
POST ${baseURL}/chat/completions   （OpenAI 兼容，SSE 流式，支持 tool_calls）
```

所以我们只要做一个 **本地 OpenAI 兼容桥**，把请求转给豆包，
DSH 就会继续用它的工具、插件、skills、权限，而“脑子”换成豆包。

### 3.1 启动桥

```bat
cd /d D:\code\game_assistant
start_doubao_bridge.bat
```

或：

```bat
python -m doubao_bot.proxy --host 127.0.0.1 --port 19000
```

检查：

```bat
curl http://127.0.0.1:19000/health
curl http://127.0.0.1:19000/v1/models
```

### 3.2 DSH 配置

DSH 的 base bundle 会挂载 `llm-deepseek` 行，它的 `config` 可以用
`$DSH_HOME/settings.yaml` 的 `llm-deepseek:` 段覆盖。

`$DSH_HOME` 当前是：

```text
C:\Users\Administrator\.dsh  ->  D:\dsh\dot-dsh
```

在 `settings.yaml` 里 **合并**（不要覆盖已有内容）：

```yaml
llm-deepseek:
  apiKeyEnv: DOUBAO_BRIDGE_KEY
  baseURL: http://127.0.0.1:19000/v1
```

或者把项目里的 `dsh_doubao_profile_patch.yml` 合并到 DSH profile 的
`cordis.patch.yml`：

```yaml
- id: llm-deepseek
  config:
    apiKeyEnv: DOUBAO_BRIDGE_KEY
    baseURL: http://127.0.0.1:19000/v1
```

凭证随便给一个非空值（桥不校验）：

```text
# $DSH_HOME/.env
DOUBAO_BRIDGE_KEY=dummy
```

或者：

```yaml
# $DSH_HOME/.credentials.yaml
version: 1
refs:
  DOUBAO_BRIDGE_KEY: dummy
```

然后重启 DSH web：

```bat
D:\dsh\dot-dsh\start-dsh-web.bat
```

或在已经在跑的 DSH Web 里打开 Models 页面，把 Provider 的 Base URL 改成
`http://127.0.0.1:19000/v1`。

模型名可以填：

```text
doubao-desktop
```

桥会忽略模型名，统一转给豆包。

### 3.3 这样能用到哪些 DSH 插件

因为 **DSH 仍然是 Agent 运行时**，所以：

- `@deepseek-ai/dsh-base` 的 bash / 文件 / 沙箱 / 权限；
- `@deepseek-ai/dsh-web-app` 的 Web 会话；
- `@yeqingtang/dsh-task-watcher-plugin`；
- `dsh-github` 等第三方 bundle；
- `~/.dsh/skills` 里的 skills（例如 `wechat-cli`）；
- MCP server；
- subagent / Codex / Claude Code provider；

都会照常加载。豆包只是替代了“模型”这一层，工具和插件由 DSH 执行。

例如 `wechat-cli` skill：

1. DSH 把 skill 说明和 bash 工具给豆包；
2. 豆包决定调用 bash：`D:\code\dsh-companion\scripts\wechat-cli.cmd history "张三" --limit 20`；
3. DSH 执行，把 JSON 结果回喂；
4. 豆包总结结果。

这就是“豆包用上 DSH 插件”的具体形态。

---

## 4. 架构图

```text
┌──────────────┐
│   用户/DSH    │
└──────┬───────┘
       │ OpenAI /chat/completions
       ▼
┌────────────────────┐
│ doubao_bot/proxy.py │  1. 压提示词  2. 解析 JSON 决策
└──────┬─────────────┘  3. 翻译 tool_calls / content
       │ CDP
       ▼
┌────────────────────┐
│ 豆包桌面版（脑子）   │
└────────────────────┘
       │ tool_call
       ▼
┌────────────────────┐
│ DSH 工具/插件/沙箱   │  bash、文件、GitHub、微信、MCP...
└──────┬─────────────┘
       │ tool result
       └──────────────→ 回到 proxy → 豆包 → ... → final
```

独立 Agent 版把 DSH 换成 `doubao_bot/agent_core.py` 里的工具执行器，
循环逻辑一样。

---

## 5. 混合回答 / 分类

### 5.1 对话级分类

- `qa` 专用话题：答题、知识问答
- `code` 专用话题：编程、文件、命令、调试

路由规则在 `resolve_route()`，可以改 `_CODE_WORDS`。
强制路由：

```text
x-doubao-route: code
```

### 5.2 消息级分类

`classify_output()` 把 final 内容拆成 `text` / `code` 片段，
写入 `doubao_bot/logs/agent_tuples.jsonl`。

示例日志：

```json
{"ts":"2026-11-15 21:50:00","route":"code",
 "tuples":[{"kind":"text","text":"解释..."},
           {"kind":"code","language":"python","code":"print('hi')"}]}
```

你可以让另一个程序读这个 JSONL，把代码片段交给 linter/build，
把文字片段交给 TTS/UI。

### 5.3 工具级分类

Agent 的每一步都是一个 JSON：

```json
{"type":"tool_call","name":"bash","arguments":{...}}
{"type":"final","content":"..."}
```

外层可以按 `type` 分类：工具调用、最终回答、错误。

---

## 6. 已验证

### 6.1 独立 Agent

任务：

```text
列出当前目录下的文件和文件夹，并告诉我 teacher_answer.md 有多少行。
```

实际流程：

```text
step 1: 豆包 -> {"type":"tool_call","name":"count_lines",
                "arguments":{"path":"D:/code/game_assistant/teacher_answer.md"}}
        Python 执行 count_lines -> {"lines":559}
step 2: 豆包 -> {"type":"final","content":"559"}
```

说明“豆包决策 → Python 执行 → 结果回喂 → final”闭环可用。
早先的 `list_dir + read_file` 版本也能跑通；`count_lines` 是为了避免
豆包在 shell 引号上出错、以及凭记忆数行数。

### 6.2 OpenAI 桥（非流式）

请求带 `tools`，桥返回：

```json
{
  "choices": [{
    "message": {
      "role": "assistant",
      "content": null,
      "tool_calls": [
        {"id":"call_...","type":"function",
         "function":{"name":"list_dir","arguments":"{\"path\":\"D:/code/game_assistant\"}"}},
        {"id":"call_...","type":"function",
         "function":{"name":"read_file","arguments":"{\"path\":\"D:/code/game_assistant/teacher_answer.md\"}"}}
      ]
    },
    "finish_reason": "tool_calls"
  }]
}
```

第二轮带 tool 结果，桥返回最终 content。

### 6.3 SSE 流式

```text
data: {"choices":[{"delta":{"role":"assistant","content":"你好"}}]}
data: {"choices":[],"usage":{...}}
data: {"choices":[{"delta":{},"finish_reason":"stop"}]}
data: [DONE]
```

符合 DSH `llm-deepseek` 适配器的流式格式。

### 6.4 尚未验证

- DSH Web 端到端（需要改 DSH settings 并重启 DSH）；
- 复杂多工具任务；
- DSH 的 MCP/第三方插件在豆包下的实际成功率；
- 图片输入（当前桥是纯文字）。

---

## 7. 已知限制

1. **豆包桌面版没有原生 function calling**  
   我们用的是“文字 JSON 模拟工具调用”。简单任务稳定，复杂多工具任务可能不按 JSON 输出。
2. **单会话串行**  
   桥用全局锁串行化豆包请求，避免同一个豆包窗口并发输入。DSH 多个会话同时跑会排队。
3. **每次模型回合较慢**  
   豆包 UI 一轮约 5~20 秒；多步任务会明显慢于 DeepSeek 原生 API。
4. **长上下文/长工具结果会截断**  
   `agent_core` 对消息和工具结果有预算；需要让豆包用 `bash`/`read_file` 精准取片段。
5. **图片输入不支持**  
   桥是文字的；需要图片时先用 `python -m doubao_bot.vision see-screen` OCR 成文字。
6. **不是安全沙箱**  
   独立 Agent 的命令以当前 Windows 用户权限执行；workspace 检查和危险命令拦截只是防手滑。
   DSH 侧有它自己的权限/沙箱体系。
7. **DSH 配置可能随版本变化**  
   当前依据 base bundle 的 `llm-deepseek` 行和 OpenAI 兼容 `/chat/completions`；
   如果 DSH 升级改了适配器，按 `dsh --dump-config` 和适配器 README 调整。

---

## 8. 故障排查

| 现象 | 处理 |
| --- | --- |
| 桥 500 / 超时 | 先 `python -m doubao_bot.cli status`，确认豆包 9222 和登录 |
| DSH 401 | 设置 `DOUBAO_BRIDGE_KEY=dummy`（桥不校验，但适配器要求非空） |
| DSH 404 | `baseURL` 必须是 `http://127.0.0.1:19000/v1`，适配器会拼 `/chat/completions` |
| DSH 模型不存在 | 模型填 `doubao-desktop`；桥忽略模型名 |
| 豆包不调用工具 | 看 `doubao_bot/logs/proxy.jsonl` 的 `raw_preview`；它可能没按 JSON 输出 |
| 话题混淆 | `python -m doubao_bot.cli topic --key code --title 编程专用 --new` 换新话题 |
| 长提示词发送失败 | `chat.py` 已用尾部匹配 + 40k bodyTail；仍失败时缩短工具结果 |
| Agent 行数不准 | 提示它用 `bash`：`findstr /n /r . file | find /c /v ""` |

---

## 9. 下一步可以做什么

1. **写一个真正的 DSH LLM 适配器插件**  
   不经过 OpenAI 代理，直接实现 `LlmAdapter` 的 `stream()`，
   把豆包 JSON 决策翻译成 `StreamChunk`。这样类型、错误码、重试都更干净。
2. **MCP 工具服务器**  
   把 `see_screen`、`classify_output`、`file_diff` 等做成 MCP server，
   DSH 通过 MCP 直接调用，不依赖 bash 包装。
3. **视觉输入**  
   研究豆包桌面上传图片的 CDP 操作，把截图直接发进对话；
   当前先用 OCR 文本替代。
4. **并发与多话题池**  
   多个豆包窗口/话题并发，代理做调度。
5. **结构化分类再增强**  
   让豆包固定输出 `{"type":"final","kind":"answer|code|mixed","content":...}`，
   外层直接按 `kind` 分流。

---

## 10. 快速命令

```bat
:: 豆包调试端口
D:\code\game_assistant\restart_doubao_debug.bat
python -m doubao_bot.cli status

:: 两个专用话题
python -m doubao_bot.cli topic --key qa   --title 答题专用 --new
python -m doubao_bot.cli topic --key code --title 编程专用 --new

:: 独立 Agent
python -m doubao_bot.agent --workspace D:/code/game_assistant --readonly "列出目录并统计 teacher_answer.md 行数"
python -m doubao_bot.agent "在 workspace 创建 hello.py 并运行"

:: 眼睛
python -m doubao_bot.vision see-screen --json

:: OpenAI 桥
start_doubao_bridge.bat
curl http://127.0.0.1:19000/health
```
