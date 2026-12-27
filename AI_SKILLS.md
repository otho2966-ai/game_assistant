# game_assistant AI 技能说明

新增四个功能按钮：

- **与AI对话**：参数1~6 组合成提示词，返回 AI 回答；可直接把回答存进游戏脚本变量。
- **移动到选项**：根据已有答案字母，OCR 当前屏幕/窗口的选项坐标，并移动鼠标到对应字母。
- **老师指答案**：F9 一次完成截图→OCR→题目/选项坐标→AI→移动鼠标（老师上课用）。
- **AI项目看门狗**：定期检查 `D:\code\game_assistant` 文件变化，只有变化时才调用 AI 审核。

同时给主程序加了**全局热键**：

- **F9** = 运行脚本
- **F10** = 停止脚本

> 改完 `game_assistant_v2.py` 后需要**关闭并重新启动**游戏辅助软件，才会加载新按钮和 F9/F10。
> answer_bot 的独立热键模式也用 F9/F10，二者不要同时运行；否则后注册的一方会失败并在日志提示。

---

## 1. “与AI对话”参数

| 参数 | 名称 | 说明 | 示例 |
| --- | --- | --- | --- |
| 参数1 | content | 对话内容/题目 | 第1题题干 + A~E 选项 |
| 参数2 | instruction | 指令 | 这道题的答案是什么？ |
| 参数3 | constraint | 输出限制 | 只给出答案，不要任何分析 |
| 参数4 | role | 角色/系统提示（可选） | 你是一名职业病考试答题专家 |
| 参数5 | output_mode | `auto`/`letters`/`text`/`first_line`/`json` | `letters` |
| 参数6 | context | `none`/`tree`/`project`/`changed`/相对路径/glob | `none` |
| 返回参数 | 变量名 | AI 回答会存进这个变量 | `answer` |

### 你给的例子

```text
功能：与AI对话
参数1：1.某工人在噪声环境下工作，出现听力下降的症状，可能患有什么职业病？（）
       A.职业性噪声聋
       B.职业性听力下降
       C.职业性中耳炎
       D.职业性耳聋
参数2：这道题的答案是什么？
参数3：只给出答案，不要任何分析
参数4：你是一名职业病考试答题专家
参数5：letters
参数6：none
返回参数：answer
```

实际运行日志：

```text
第 1 行: 与AI对话【...】 → answer
    ✔️ 与AI对话: AI profile: deepseek | 模式: letters ...
    ↩️ 返回 answer = A
第 2 行: 输出【answer=A】
    ✔️ 输出: A
```

### 怎么控制回答内容

- 参数2 决定“问什么”
- 参数3 决定“只输出什么”，例如：
  - `只给出答案，不要任何分析`
  - `只输出 JSON：{"answer":["A"]}`
  - `只输出一行`
- 参数5 做最终后处理：
  - `letters`：从回答里只提取 A~E（全角会转半角），返回如 `A`、`AC`
  - `text`：返回完整回答
  - `first_line`：只返回第一行
  - `json`：尽量提取并压缩 JSON
  - `auto`：参数2/3 含“只给出答案/只输出答案/字母/不要分析”等关键词时自动用 `letters`，否则 `text`
- 参数4 可以加角色，例如“你是严谨的阅卷老师”
- 参数6 决定要不要把项目代码一起发给 AI

### 1.1 移动到选项（OCR 坐标 + answer）

“与AI对话”只返回字母，不会移动鼠标。要移动，再加一行 **🖱️ 移动到选项**。

参数：

| 参数 | 说明 |
| --- | --- |
| 1 answer | 答案字母，如 `A` / `AC`；可直接写上一行的 `answer` 变量 |
| 2 mode | `screen` / `window` / `cdp` / `config`（默认 screen） |
| 3 move | `yes` / `no`（no=只算坐标，不移动鼠标） |
| 4 return_mode | `coord` / `json` / `answer` |
| 5 config_path | answer_bot 配置文件，默认 `answer_bot/config.json` |
| 6 rounds | 多选轮数覆盖（可选） |

> 示例用 `window`：截 `answer_bot/config.json` 里配置的 Chrome 窗口。
> WPS/全屏用 `screen`，或传自定义 `config_path`（例如把 `class_contains` 改成 `XLMAIN`）。

流程：

1. 截图当前屏幕/窗口
2. RapidOCR 识别当前最上面的完整题目 + A~E
3. 列投影得到每个字母的屏幕坐标
4. 根据 answer 选对应坐标
5. `move=yes` 时移动鼠标（单选一次，多选 rounds 轮）
6. 返回坐标，例如 `(A,1277,433)`

完整示例 `ai_chat_question.csv`：

```text
1  与AI对话    ...                     -> answer
2  移动到选项  answer window yes coord  -> pos
3  输出        answer
4  输出        pos
```

安全测试 `ai_chat_ocr_move_dry.csv`：

- 同上，但 `move=no`
- 只打印坐标，不移动鼠标
- 确认坐标落在正确字母上后，再把 `no` 改成 `yes`

注意：

- `移动到选项` 不调用 AI；answer 来自上一行或固定值
- 屏幕/窗口里必须能看到同一道题；否则 A 可能对应到别的题
- 想一步完成 OCR+AI+移动：用 **答题助手(一轮)**（它用 `answer_bot/config.json`，
  默认本地 Qwen :12345；要 DeepSeek 需切 answer_bot 配置/环境）
- 如果 `move=no` 想自己移动：

```text
设定变量  x=pos[1]; y=pos[2]
鼠标移动  x y
```

---

### 1.2 老师指答案（AI判定，完整流水线）

按钮：**🎯 老师指答案**

**老师只按 F9；AI 判定答案；这个技能没有 `answer` 参数，不会使用老师指定的答案。**
（有 `answer` 参数的是“移动到选项”，那是分步桥，不是老师上课这条流程。）

按一次 **F9**，依次完成：

1. 截图当前屏幕/窗口
2. RapidOCR 识别
3. 锁定当前最上面的完整题目，切出 A~E 选项和屏幕坐标
4. 把 OCR 出来的题目+选项交给 AI
5. 根据 AI 答案移动鼠标到对应字母

参数：

| 参数 | 说明 |
| --- | --- |
| 1 mode | `screen` / `window` / `cdp` / `config` |
| 2 move | `yes` / `no` |
| 3 profile | `deepseek` / `local_qwen` / `ark` |
| 4 config_path | answer_bot 配置文件 |
| 5 return_mode | `coord` / `json` / `answer` |
| 6 rounds | 多选轮数覆盖（可选） |

老师使用：

1. 打开 `teacher_answer.csv`（默认 `mode=window`，截 Chrome 窗口；WPS 把参数1改成 `screen`）
2. 讲题，学生在纸上写答案
3. 按 **F9**：自动截图 → OCR → 题目/选项坐标 → 问 AI → 鼠标移动到答案
4. 下一题继续按 F9；F10 停止

安全测试：

```text
teacher_answer_dry.csv   （move=no，只输出答案/坐标，不移动鼠标）
```

实测日志：

```text
[1/5] 截图完成 ...
[2/5] OCR 完成: 132 行
[3/5] 识别题目 Q2: ... A/B/C/D ...
      A -> (1277,372) ...
[4/5] AI model=deepseek-flash[1m] -> {"answer":["A"]}
[5/5] 鼠标: moved=False dry_run=True planned A (1277,372)
RETURN:(A,1277,372)
```

注意：

- `mode=screen` 截当前屏幕；`window` 截 answer_bot 配置里的 Chrome 窗口；WPS 用 `screen` 或自定义 `config_path`
- 题目必须保持在屏幕内
- 支持横向排列/无标点选项，例如 `A2011年...B2002年... C2012年...`
- `老师指答案` 的 AI 直接看 OCR 题目，不会出现“AI 答案对应错题”
- 和“与AI对话 + 移动到选项”的区别：后者是先对粘贴文本问 AI，再用屏幕 OCR 找坐标；
  老师上课推荐直接用 `老师指答案`

---

## 2. AI 配置文件

文件：`D:\code\game_assistant\ai_chat_config.json`

```json
{
  "profile": "deepseek",
  "max_tokens": 2000,
  "temperature": 0,
  "timeout": 120,
  "profiles": {
    "deepseek": {
      "kind": "anthropic",
      "source_bat": "D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat"
    },
    "local_qwen": {
      "kind": "openai",
      "base_url": "http://localhost:12345/v1",
      "model": "qwen/qwen3.5-35b-a3b",
      "api_key_env": "OPENAI_API_KEY"
    },
    "ark": {
      "kind": "openai",
      "base_url": "https://ark.cn-beijing.volces.com/api/v3",
      "model": "<推理接入点 ID>",
      "api_key_env": "ARK_API_KEY"
    }
  }
}
```

- **deepseek**：启动技能时从 `claude-code-deepseek4-with-skills.bat` 读取
  `ANTHROPIC_BASE_URL`、`DEFAULT_MODEL`、`ANTHROPIC_API_KEY`，直接调用同一个
  `https://api.deepseek.com/anthropic` 端点。key 只进入技能进程环境，不写配置、不打印。
- **local_qwen**：OpenAI 兼容 `http://localhost:12345/v1`，需要先启动 LM Studio
  （1234 在本机 Windows 排除范围 `1192~1291` 内，不能用）。
- **ark**：豆包/火山方舟，需要 `ARK_API_KEY` 和推理接入点 ID。
- 临时切换：设置环境变量 `AI_CHAT_PROFILE=local_qwen` 再运行技能。
- 修改 `ai_chat_config.json` 的 `profile` 可改默认。

---

## 3. 让 AI 看整个项目

参数6 的取值：

| 值 | 作用 |
| --- | --- |
| `none` | 不带项目上下文（答题最快、最省 token） |
| `tree` | 只带项目文件树 |
| `project` | 带文件树 + 所有文本文件内容（默认上限 150000 字符，可调） |
| `changed` | 带文件树 + 指定变化文件内容（看门狗使用） |
| `skill_function/*.py` 等 | 只带匹配路径/glob 的文件 |

示例：让 AI 解释 `game_assistant_v2.py` 的脚本执行流程

```text
功能：与AI对话
参数1：请解释 game_assistant_v2.py 里脚本执行线程的步骤
参数2：根据项目代码回答
参数3：用中文，分点说明
参数4：你是一名 Python/PyQt 代码审查员
参数5：text
参数6：project
返回参数：answer
```

注意：`project` 会发送较多内容；DeepSeek 的 `[1m]` 上下文足够，但会产生 token 费用。

---

## 4. AI项目看门狗

按钮参数：

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| 1 watch_dir | 监控目录 | `D:\code\game_assistant` |
| 2 interval | 检查间隔秒数 | `60` |
| 3 prompt | 审核提示词 | 检查错误/参数不匹配/路径问题 |
| 4 max_cycles | 最多检查轮数 | `6`（约 360s，低于 600s 技能超时） |
| 5 context | `changed`/`project`/`tree`/`none` | `changed` |
| 6 output_mode | `first_line`/`text`/`json` | `first_line` |

行为：

1. 第一次运行：建立文件快照（首次用 `project` 让 AI 看代码）。
2. 之后每 `interval` 秒检查一次文件 mtime/size。
3. **没有变化时不调用 AI**，只打印“无变化”，省 token。
4. 有变化时：
   - 先对变化的 `.py` 做本地语法检查
   - 再把变化文件（或整个项目）交给 AI
   - 正常要求 AI 只输出 `OK`；有问题输出 `ALERT: <原因>`
   - 有 ALERT 会蜂鸣提醒并写日志
   - 只有 AI 调用成功后才更新快照；失败下轮重试
5. 返回 `OK` / `ALERT: ...` / `NO_CHANGE`。
6. F10 停止脚本会中断看门狗。

### 定期 + 条件运行示例

`ai_periodic_check.csv`：

```text
for开始 1000
与AI对话  请检查项目...  → ai_result
输出      ai_result
if开始    ai_result != OK
蜂鸣      800 500
if结束
延迟      60
for结束
```

这条路径每 60s 都把完整项目上下文发给 AI，费用更高；
`AI项目看门狗` 只在文件变化时调用 AI，更推荐日常使用。

---

## 5. F9 / F10

`game_assistant_v2.py` 新增 `GlobalHotkeyThread`：

- F9：全局运行脚本（窗口不在前台也有效）
- F10：全局停止脚本（会杀掉当前技能子进程）
- 启动后在运行日志显示：`全局热键已启用：F9=运行脚本，F10=停止脚本`
- 注册失败时日志会提示：可能被其他程序占用，或 answer_bot 独立热键模式在运行

冲突说明：

- answer_bot 的 `start_hotkey*.bat` 也注册 F9/F10。
- **不要同时运行 game_assistant 的 F9/F10 和 answer_bot 独立热键模式。**
- 现在 AI 已经做成 game_assistant 技能，建议直接用 game_assistant 的 F9 运行、F10 停止。

---

## 6. 本地模型建议（本机 RTX 4070 SUPER 12GB / 32GB RAM）

- **最稳/最省事**：DeepSeek `deepseek-flash[1m]`（你 Claude Code 用的那个），
  直接 API，多选题准确率和速度都很好。
- **本地 7B/8B Instruct，Q4/Q5 量化**：12GB 显存很轻松，速度快；专业题准确率需实测。
- **本地 14B Instruct，Q4_K_M/Q5**：大约 8~10GB 显存，能跑；建议上下文 4k~8k。
- **本地 32B 稠密模型 Q4**：约 18~20GB，12GB 显存放不下，需要 CPU 卸载，速度明显变慢。
- **Qwen 35B-A3B 这类 MoE（3B 激活）**：可以 GPU+CPU 混合卸载到 32GB 内存，
  但 12GB 显存下速度/上下文有限，适合测试，不建议作为稳定答题主力。
- 你写的 “jev” 具体是哪个模型我不确定；如果是 7B/14B 级别的 instruct 模型，本机大概率能跑；
  如果是更大模型，需要看量化后大小。专业考试题建议用 DeepSeek 或 14B 以上模型，并用已知答案集验证。

本地部署方式：

1. LM Studio / Ollama / llama.cpp 启动 OpenAI 兼容服务，端口用 **12345**
2. 把 `ai_chat_config.json` 的 `profile` 改成 `"local_qwen"`
3. 修改 `profiles.local_qwen.base_url` / `model` 为实际值
4. 运行游戏辅助脚本即可；AI 技能会调用本地模型

---

## 7. 新增文件

```text
game_assistant/
  ai_chat_config.json           AI profile / 项目上下文配置
  AI_SKILLS.md                  本说明
  teacher_answer.csv            老师指答案完整流水线（F9）
  teacher_answer_dry.csv        同上但 move=no（安全测试）
  ai_chat_question.csv          与AI对话 + 移动到选项示例
  ai_chat_ocr_move_dry.csv      同上但 move=no（安全测试）
  ai_watchdog.csv               看门狗示例
  ai_periodic_check.csv         定期+条件检查示例
  skill_function/
    ai_chat.py                  与AI对话
    move_to_option.py           移动到选项（OCR坐标 + answer）
    teacher_reveal.py           老师指答案（完整流水线）
    ai_watchdog.py              AI项目看门狗
  answer_bot/
    ai_client.py                通用 AI 客户端（profile/上下文/输出处理）
```

`button_config.csv` 新增：

- 55 与AI对话
- 56 AI项目看门狗
- 57 移动到选项
- 58 老师指答案
- 59 题目OCR
- 60 豆包问答
- 61 豆包状态

---

## 8. 豆包后台文字问答（推荐，不用其它 AI）

目标：只让豆包当答题 AI；Python 负责截图/OCR/发送/取答案/移动鼠标，
不切前台、不点豆包窗口、不需要 API key。

### 8.1 一次性准备

豆包桌面版必须带调试端口启动：

```bat
D:\code\game_assistant\restart_doubao_debug.bat
```

它会关闭豆包并用下面参数重启：

```bat
Doubao.exe --remote-debugging-port=9222
```

豆包保持登录即可。之后检查：

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.cli status
```

看到 `登录状态: 已登录` 和 `输入框: 有` 就绪。

### 8.2 三步技能链（可复现、可单独测试）

| 步骤 | 按钮 | 作用 | 返回 |
| --- | --- | --- | --- |
| 1 | 题目OCR | 截图 + RapidOCR（默认放大 3 倍）+ 当前题目/选项 | 多行题目文本 |
| 2 | 豆包问答 | 后台把题目文字发给豆包，只取 `ANSWER:` | `A` / `AC` |
| 3 | 移动到选项 | OCR 选项坐标并移动鼠标 | `(A,x,y)` |

示例脚本 `doubao_teacher_steps.csv`：

```text
1 题目OCR     config .../answer_bot/config.json text no 0.3 yes -> question
2 豆包问答    question 120 letters yes http://127.0.0.1:9222 exam -> answer
3 移动到选项  answer window no coord ... -> pos
4 输出        answer
5 输出        pos
```

先保持第 3 行 `move=no` 看答案和坐标；确认后再改 `yes`。
只测豆包、不截图：用 `doubao_text_demo.csv`。

### 8.3 为什么要拆开

- 题目 OCR 不进 AI，OCR 结果和 `doubao_bot/last_question.png/json` 可回看。
- 豆包问答只收文字，不会把截图/剪贴板塞进豆包，也不抢前台。
- 移动鼠标与取答案分离，答案错了不会乱点。
- OCR 放大 3 倍能补回小字号选项（实测找回漏掉的 C、D 选项）。
- 选项正则兼容 OCR 的大小写和分隔符：
  `B. 丹参 C, 百合`、`B. 茯苓 c. 薏苡仁`、`B. 茯苓 C) 薏苡仁`
  都会正确拆成 B 和 C 两个选项。
- 答案字母不在识别到的选项里时，不再把鼠标移到题尾；
  只打印“OCR 可能漏了该选项”，本轮不移动。
  `pointer.failure_hint` 默认已改为 `false`。
- 页面上不是答题页时，题目OCR 会直接失败，不会把导航文字当题目发给豆包。

### 8.4 豆包官方 API（可选）

如果以后有火山方舟 key，可完全不用 UI：

```json
"ark": {
  "kind": "openai",
  "base_url": "https://ark.cn-beijing.volces.com/api/v3",
  "api_key_env": "ARK_API_KEY",
  "model": "你的推理接入点 ID"
}
```

官方 API 比界面自动化稳定，但需要 `ARK_API_KEY` 和接入点 ID；
当前机器没有这两个值，所以默认走桌面版 CDP。

### 8.5 F9 脚本：分解版和一行版

`teacher_answer.csv` 现在是一个 7 行的分解脚本（走 CLI）：

```text
1 豆包状态    检查 9222 调试端口
2 题目OCR     截图 + OCR + 解析题目/选项        -> question
3 写入文件    把 question 写到 cli_question.txt
4 运行命令    python -m doubao_bot.cli ask --question-file ... --quiet -> answer
5 移动到选项  answer window yes coord            -> pos
6 输出        answer
7 输出        pos
```

启动游戏辅助 -> 打开 `teacher_answer.csv` -> 确保豆包已用
`restart_doubao_debug.bat` 启动并登录 -> 按 F9。

- 想先只看答案/坐标：用 `teacher_answer_dry.csv`（第 5 行 `move=no`）。
- 想完全不经过 CLI、只用功能按钮：用 `teacher_answer_steps.csv`。
- 想用原来的单行脚本：用 `teacher_answer_oneline.csv`（豆包版）。
- 旧的 DeepSeek 单行版备份在 `teacher_answer_deepseek.csv`。
- 多选仍然按 `answer_bot/config.json` 的 `pointer.rounds=2` 走两遍。

### 8.6 固定在一个专用话题

`ai_chat_config.json` 的 `doubao_cdp` 默认：

```json
"new_chat": false,
"conversation_title": "答题专用",
"conversation_id": "<当前专用话题ID>",
"require_conversation": true
```

所以 F9 不会每次新建话题，而是自动切到左侧“最近”里的 `答题专用`。
如果当前在别的对话，会先点回专用话题；找不到就报错，不会把题发到别处。

检查：

```bat
python -m doubao_bot.cli status
```

重新建一个干净的专用话题：

```bat
python -m doubao_bot.cli dedicated --title 答题专用 --new
```

命令会新建话题、发一条“答题专用”作为标题，并把新的标题/ID 写回
`ai_chat_config.json`。话题太长或豆包开始混淆时，用它换一个新话题即可。

### 8.7 拆成一行行的示例脚本

| 文件 | 步骤 |
| --- | --- |
| `teacher_answer_steps.csv` | 豆包状态 → 题目OCR → 豆包问答 → 移动到选项 → 输出 |
| `teacher_answer_cli_steps.csv` | 题目OCR → 写入文件 → 运行命令（豆包 CLI）→ 移动到选项 → 输出 |

`teacher_answer_steps.csv` 全部用功能按钮，适合在表格里直接改参数：

- 第 4 行 `移动到选项` 参数3 `yes/no` 控制是否真的移动鼠标
- 第 2、4 行参数1 `window/screen` 控制截 Chrome 窗口还是全屏
- 第 4 行参数6 留空走 `pointer.rounds=2`，填 `3` 改三遍

`teacher_answer_cli_steps.csv` 显式走 CLI：

```text
写入文件 .../cli_question.txt question w
运行命令 cd /d D:\code\game_assistant && python -m doubao_bot.cli ask --question-file .../cli_question.txt --quiet
```

`运行命令` 只取 stdout 第一行，所以 CLI 用 `--quiet`，只输出 `A`/`AC` 一行。
题目先写文件再传给 CLI，避免多行文本的引号/换行转义问题。
