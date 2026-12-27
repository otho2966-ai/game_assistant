# 豆包后台文字问答（CDP，纯 Python）

这套东西只做一件事：**把文字题目交给豆包，等它回答，取回字母答案**。
不切前台、不点豆包窗口、不模拟全局键盘、不依赖任何其它大模型。

豆包桌面版本身是 Chromium（版本 147）。用调试端口启动后，它会在本机暴露
CDP（Chrome DevTools Protocol），我们就可以：

```text
Runtime.evaluate      -> 找输入框 / 发送按钮 / 读页面文字
Input.insertText      -> 把题目写进输入框（ProseMirror）
Input.dispatchKeyEvent-> 必要时按 Enter
点击发送按钮          -> React 正常收到 click
轮询页面文字          -> 等回答结束，解析 ANSWER: 后面的字母
```

---

## 1. 一次性准备

1. 关闭豆包（未发送草稿会丢）。
2. 双击项目根目录的：

```text
restart_doubao_debug.bat
```

它等价于：

```bat
Doubao.exe --remote-debugging-port=9222 --remote-allow-origins=http://127.0.0.1:9222
```

3. 让豆包保持登录（扫码或手机号都行）。
4. 检查：

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.cli status
```

正常输出：

```text
CDP 端点: http://127.0.0.1:9222
状态: 可用，page target N 个
聊天页: chrome://doubao-chat/chat ...
输入框: 有 | 发送按钮: 无 | 停止按钮: 无
登录状态: 已登录/未发现登录提示
```

> 输入框为空时看不到发送按钮是正常的；豆包只在有文字时才渲染发送按钮。

以后每次重启电脑，如果想让自动化继续可用，用 `start_doubao_debug.bat`
或 `restart_doubao_debug.bat` 启动豆包，而不是点普通快捷方式。

---

## 2. 命令行

```bat
:: 只输出答案字母
python -m doubao_bot.cli ask --question "1+1等于几？A.1 B.2 C.3 D.4"

:: 看豆包原文（调试）
python -m doubao_bot.cli raw --question "1+1等于几？A.1 B.2 C.3 D.4"

:: 从文件读题
python -m doubao_bot.cli ask --question-file q.txt --json

:: 选项用 JSON 传
python -m doubao_bot.cli ask --question "经口中毒洗胃时间" --options "{\"A\":\"2小时\",\"B\":\"4小时\",\"C\":\"6小时\",\"D\":\"8小时\"}"
```

`ask` 默认每题开一个新对话，避免上一题的答案影响下一题。要沿用当前
对话加 `--no-new-chat`。

---

## 3. 在 game_assistant 里使用（三步链）

新增了 3 个按钮（见 `button_config.csv` 59~61）：

| 按钮 | 参数 | 作用 |
| --- | --- | --- |
| 题目OCR | mode, config_path, return_mode, include_coords, min_score, save_capture | 截图 + OCR + 解析当前题目/选项，不调用 AI |
| 豆包问答 | question, timeout, output_mode, new_chat, endpoint, style | 后台问豆包，返回字母 |
| 豆包状态 | action, endpoint, exe, wait | 检查/启动豆包调试端口 |

推荐脚本 `doubao_teacher_steps.csv`：

```text
1 题目OCR     -> question
2 豆包问答    -> answer
3 移动到选项  -> pos
4 输出        answer
5 输出        pos
```

第 1 步只做 OCR；第 2 步只问豆包；第 3 步只找坐标/移动鼠标。
每一步都能单独运行、单独看日志，不用再维护一个“大包大揽”的脚本。

---

## 4. 准确率相关的实现细节

1. **OCR 放大 3 倍**：`answer_bot/config.json` 的 `ocr.scale=3.0`。
   实测同一张题库截图，2 倍漏掉 `C. 气滞胃痛`，3 倍能找回来；
   另一张截图 1 倍漏掉 `D. 8小时`，2 倍以上能找回来。
2. **放大坐标自动还原**：`run_ocr(..., scale=3.0)` 会把 OCR 框坐标除以
   缩放倍数，移动鼠标仍然用原图/屏幕坐标。
3. **不在答题页就失败**：`题目OCR` 会检查题干/选项里是否混入
   “网址导航/课程卡片/我的班级/人学习”等页面文案；不像题就直接返回空，
   不会把导航文字发给豆包。
4. **提示词防呆**：只要求输出

   ```text
   ANSWER: C
   ```

   多选输出 `ANSWER: AC`，不要推理过程。豆包通常 2~5 秒内返回。
5. **不拿示例字母干扰模型**：原 `answer_api.py` 的示例是
   `{"answer":["C"]}`，模型可能直接抄 C；已改成
   `{"answer":["正确字母"]}`。
6. **匹配题目时不跟标点较劲**：豆包会把半角逗号显示成全角逗号，
   发送确认和答案截取都允许字符之间存在任意标点/空白。
7. **兼容 OCR 的大小写和分隔符**：选项正则现在接受
   `A` / `a`，以及 `. ． 、 : ： 。 ) ） , ， ; ；` 这些分隔符。
   因此下面几种都能正确拆出 C：
   ```text
   B. 茯苓 C. 薏苡仁
   B. 茯苓 c. 薏苡仁
   B. 茯苓 C, 薏苡仁
   B. 茯苓 C) 薏苡仁
   ```
8. **答案不在识别选项里时不移动鼠标**：如果豆包答 C、但 OCR 漏了 C，
   旧逻辑会把鼠标移到题尾作为“失败提示”，看起来像指错答案。
   现在只打印“OCR 可能漏识别了该选项”，本轮不移动鼠标。
   `pointer.failure_hint` 默认已改为 `false`。
9. **固定专用话题**：`new_chat=false`，每题都在“答题专用”里问，
   提示词开头会加“这是新的一道题，请忽略本对话之前的题目”。
10. **答案只认本轮选项**：`allowed=layout.letters`，豆包给出不存在的
    选项会直接丢弃，不会移动到错误位置。

---

## 5. 已知限制

- 豆包必须保持运行、保持登录；关闭豆包后技能会报“端口不可用”。
- 每次重启豆包都要带 `--remote-debugging-port=9222`，否则 CDP 连不上。
- 调试端口只监听 `127.0.0.1`，不会暴露到局域网；但本机任何程序都能连，
  不用时可以用普通方式重启豆包关闭端口。
- 豆包桌面版更新后，`data-testid="chat_input_send_button"` 或输入框
  `div.ProseMirror[contenteditable="true"]` 可能变化；到时可改
  `doubao_bot/chat.py` 顶部的选择器。
- 这是文字问答；不会把截图发给豆包。图片题、图表题需要另外走视觉接口。
- 如果豆包 UI 弹出登录/活动弹窗，`status` 和 `ask` 会给出提示，不会瞎猜。

---

## 6. 和 GitHub 上的“豆包 API”对比

能用且稳定的路线：

1. **火山方舟 Ark 官方 API**（推荐长期使用）
   - `https://ark.cn-beijing.volces.com/api/v3`
   - 需要 `ARK_API_KEY` + 推理接入点 ID
   - 项目里已有 `ark` profile，填好即可；纯 `requests`，最稳。

2. **豆包桌面版 CDP**（本目录，当前采用）
   - 不需要 key，复用已登录桌面版
   - 纯 Python（`requests` + `websocket-client`）
   - 只要豆包 UI 结构不大改就能长期用

不建议长期依赖的路线：

- 逆向豆包网页的签名接口（所谓“free-api”类项目）：需要 cookie、
  签名算法随前端更新而失效，且有账号风控风险。
- 用图片识别豆包窗口再模拟键鼠：会抢前台、慢、且容易被遮挡。

---

## 7. 文件清单

```text
doubao_bot/
  cdp.py          极简 CDP 客户端（HTTP target 列表 + websocket）
  chat.py         输入题目 / 点发送 / 轮询回答 / 解析 ANSWER
  cli.py          status / launch / ask / raw 命令
  README.md       本文件
```

```text
skill_function/
  question_ocr.py   第 1 步：截图 + OCR + 题目/选项
  doubao_ask.py     第 2 步：后台问豆包，只输出答案
  doubao_status.py  豆包调试端口检查/启动
```

```text
start_doubao_debug.bat    带调试端口启动豆包
restart_doubao_debug.bat  先关闭豆包，再带调试端口启动
doubao_text_demo.csv      纯文字题测试（不截图）
doubao_teacher_steps.csv  三步链示例（OCR -> 豆包 -> 移动）
teacher_answer.csv        F9 分解版 CLI 链（默认）
teacher_answer_dry.csv    同上但 move=no
teacher_answer_steps.csv  纯功能按钮链（OCR -> 豆包问答 -> 移动）
teacher_answer_cli_steps.csv  默认分解版的别名
teacher_answer_oneline.csv    原单行版（豆包）
teacher_answer_deepseek.csv   旧 DeepSeek 单行版备份
```

---

## 8. F9 脚本：分解版和一行版

### 8.1 teacher_answer.csv（默认，分解版 CLI 链）

```text
1 豆包状态    status ...                          -> state
2 题目OCR     window config.json text no 0.3 yes  -> question
3 写入文件    .../cli_question.txt question w       -> wrote
4 运行命令    ... doubao_bot.cli ask --quiet       -> answer
5 移动到选项  answer window yes coord              -> pos
6 输出        answer
7 输出        pos
```

启动游戏辅助 -> 打开 `teacher_answer.csv` -> 确保豆包已用
`restart_doubao_debug.bat` 启动并登录 -> 按 F9。

- 第 5 行参数3 `yes/no` 控制是否真的移动鼠标。
- 第 2、5 行参数1 `window/screen` 控制截 Chrome 窗口还是全屏。
- 多选按 `answer_bot/config.json` 的 `pointer.rounds=2` 走两遍；
  第 5 行参数6 填 `3` 可覆盖。

### 8.2 其它版本

| 文件 | 说明 |
| --- | --- |
| `teacher_answer_dry.csv` | 和默认版一样，但第 5 行 `move=no`，只算坐标 |
| `teacher_answer_steps.csv` | 纯功能按钮版：题目OCR → 豆包问答 → 移动到选项 |
| `teacher_answer_cli_steps.csv` | 默认版的另一个文件名，方便区分 |
| `teacher_answer_oneline.csv` | 原来的单行版（豆包 `doubao_cdp`） |
| `teacher_answer_deepseek.csv` | 旧 DeepSeek 单行版备份 |

安全测试用 `teacher_answer_dry.csv`，确认答案和坐标后再用
`teacher_answer.csv`。

> 注意：game_assistant 自己的 F9 和 `answer_bot\hotkey.py` 的 F9 不要同时
> 运行，否则后注册的一方会失败。用游戏辅助的 F9 时，不要另开 answer_bot 热键模式。

---

## 9. 只用“一个专用话题”

默认配置已经改成一个固定话题：

```json
"doubao_cdp": {
  "new_chat": false,
  "conversation_title": "答题专用",
  "conversation_id": "<当前专用话题ID>",
  "require_conversation": true
}
```

行为：

- 每次 F9 不再新建话题，而是先切到标题为 `答题专用` 的对话。
- 如果当前在别的对话，会自动点左侧“最近”里的 `答题专用` 切回去。
- 标题找不到时会尝试用 `conversation_id` 跳转；都失败且
  `require_conversation=true` 时，本轮直接报错，不会把题目发到别的对话。
- 每条提示词开头都会加一句“这是新的一道题，请忽略本对话之前的题目”，
  避免话题里累积的旧题影响当前题。

检查当前状态：

```bat
python -m doubao_bot.cli status
```

会显示：

```text
专用话题: title='答题专用' id='<当前专用话题ID>' new_chat=False require=True
当前话题 ID: <当前专用话题ID>  <= 已经是专用话题
```

重新创建一个专用话题（例如话题太长、想清空上下文）：

```bat
python -m doubao_bot.cli dedicated --title 答题专用 --new
```

它会新建话题、发一条“答题专用”作为标题，并把新的
`conversation_title` / `conversation_id` 写回 `ai_chat_config.json`。

> 专用话题会累积所有题目；如果连续答了几十题后觉得豆包变慢或开始混淆，
> 用上面的 `dedicated --new` 换一个新话题即可。

---

## 10. 把 teacher_answer.csv 拆成一行行

新增两个可直接载入的分解版脚本：

| 文件 | 特点 |
| --- | --- |
| `teacher_answer_steps.csv` | 全部用功能按钮：豆包状态 → 题目OCR → 豆包问答 → 移动到选项 → 输出 |
| `teacher_answer_cli_steps.csv` | 显式 CLI：题目OCR → 写入文件 → 运行命令（豆包 CLI）→ 移动到选项 → 输出 |

### 10.1 teacher_answer_steps.csv

```text
1 豆包状态    status ...                         -> state
2 题目OCR     window config.json text no 0.3 no  -> question
3 豆包问答    question 120 letters no ... exam   -> answer
4 移动到选项  answer window yes coord            -> pos
5 输出        answer
6 输出        pos
```

常用修改：

- 先试坐标：把第 4 行参数3 `yes` 改成 `no`
- WPS/全屏：把第 2、4 行参数1 `window` 改成 `screen`
- 多选轮数：第 4 行参数6 填 `3`（留空则用 `config.json` 的 2 遍）

### 10.2 teacher_answer_cli_steps.csv

```text
1 豆包状态    status ...                         -> state
2 题目OCR     window config.json text no 0.3 no  -> question
3 写入文件    .../cli_question.txt question w     -> wrote
4 运行命令    cd /d D:\code\game_assistant && python -m doubao_bot.cli ask --question-file ... --quiet -> answer
5 移动到选项  answer window yes coord            -> pos
6 输出        answer
7 输出        pos
```

为什么要先“写入文件”：

- 题目是多行文本，直接拼进 CLI 容易遇到引号/换行转义问题。
- `运行命令` 只取 stdout 第一行，所以 CLI 用 `--quiet`，只输出 `A` / `AC` 一行。
- 命令里的路径是 `D:\code\game_assistant`；项目搬位置时改第 3、4 行即可。

也可以把第 4 行换成其它 CLI 命令，例如：

```bat
python -m doubao_bot.cli status
python -m doubao_bot.cli raw --question-file .../cli_question.txt
```

但注意：`运行命令` 只返回第一行，`raw` 的第一行是分隔线，不适合直接取答案；
取答案请保持 `ask ... --quiet`。

