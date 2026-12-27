# teacher_answer.csv 逐行说明（豆包专用话题版）

适用目录：

```text
D:\code\game_assistant
```

当前默认组合：

- 截图：Chrome 题库窗口（`window`）
- OCR：RapidOCR，默认 **3 倍放大**
- AI：豆包桌面版，CDP 后台文字问答
- 话题：固定“答题专用”，不再每题新建
- 鼠标：多选按 `pointer.rounds=2` 走两遍

---

## 0. 先看结论

`teacher_answer.csv` 已经拆成 7 行：

```text
1 豆包状态    检查 9222 调试端口
2 题目OCR     截图 + OCR + 解析题目/选项        -> question
3 写入文件    把 question 写到 cli_question.txt
4 运行命令    CLI 发给豆包并取回答案             -> answer
5 移动到选项  answer window yes coord            -> pos
6 输出        answer
7 输出        pos
```

对应文件：

| 文件 | 用途 |
| --- | --- |
| `teacher_answer.csv` | 默认 7 行 CLI 分解版（会移动鼠标） |
| `teacher_answer_dry.csv` | 同上，但第 5 行 `move=no`，只算坐标 |
| `teacher_answer_steps.csv` | 6 行纯功能按钮版：题目OCR → 豆包问答 → 移动到选项 |
| `teacher_answer_cli_steps.csv` | 默认 7 行 CLI 版的别名 |
| `teacher_answer_oneline.csv` | 原来的单行版（豆包 `doubao_cdp`） |
| `teacher_answer_deepseek.csv` | 旧 DeepSeek 单行版备份 |

---

## 1. 变量规则

游戏辅助执行 CSV 时：

- `返回参数` 列写变量名，例如 `question`、`answer`、`pos`
- 后面的参数里直接写变量名，表示取变量值
- 用引号包起来才是纯文本，例如 `"C"`
- `$变量名` 也可以表示变量

当前变量流向：

```text
第 1 行 -> state      （只做检查，后面不用）
第 2 行 -> question   （题目+选项多行文本）
第 3 行 -> wrote      （写入文件的提示，后面不用）
第 4 行 -> answer     （豆包答案，如 C / AC / ABCDE / 对）
第 5 行 -> pos        （坐标，如 (C,326,370)）
第 6 行 -> 输出 answer
第 7 行 -> 输出 pos
```

只改一步时：

- 改 OCR：只动第 2 行
- 改问豆包的方式：只动第 4 行
- 改鼠标/多选轮数：只动第 5 行

---

## 2. 第 1 行：豆包状态

```text
功能：豆包状态
参数1：status
参数2：http://127.0.0.1:9222
参数3：D:/programs/Doubao/app/Doubao.exe
参数4：15
参数5：
参数6：
返回参数：state
```

对应 `skill_function/doubao_status.py`：

| 参数 | 含义 | 当前值 |
| --- | --- | --- |
| 参数1 action | `status` 只检查；`launch` 启动；`ensure` 没开就启动 | `status` |
| 参数2 endpoint | 豆包 CDP 地址 | `http://127.0.0.1:9222` |
| 参数3 exe | 豆包可执行文件 | `D:/programs/Doubao/app/Doubao.exe` |
| 参数4 wait | launch/ensure 等待秒数 | `15` |
| 参数5/6 | 未使用 | 空 |

返回 `state`：

- `ok`：调试端口正常
- `no_port`：豆包没带调试端口启动
- `error`：连接失败
- `started` / `fail`：launch/ensure 的结果

这一行是守门步骤。端口没开时脚本会失败，避免后面白跑。

想让脚本自动启动豆包，把参数1改成：

```text
ensure
```

---

## 3. 第 2 行：题目OCR

```text
功能：题目OCR
参数1：window
参数2：D:/code/game_assistant/answer_bot/config.json
参数3：text
参数4：no
参数5：0.3
参数6：yes
返回参数：question
```

对应 `skill_function/question_ocr.py`：

| 参数 | 含义 | 当前值 |
| --- | --- | --- |
| 参数1 mode | `window` 截 Chrome 窗口；`screen` 全屏；`cdp`；`config` 按配置 | `window` |
| 参数2 config_path | answer_bot 配置 | `answer_bot/config.json` |
| 参数3 return_mode | `text` 多行题目+选项；`json` 一行 JSON | `text` |
| 参数4 include_coords | `yes` 时 JSON 带坐标 | `no` |
| 参数5 min_score | OCR 置信度过滤 | `0.3` |
| 参数6 save_capture | 是否保存截图 | `yes` |

它做三件事：

1. 截图
2. RapidOCR 识别（默认 3 倍放大）
3. 锁定当前屏幕最上面的完整题目 + A~E 选项

返回 `question` 示例：

```text
题目：延胡索可用于:()(2 分) 标记存疑
选项：
A. 瘀阻胸痹心痛
B. 跌扑肿痛
C. 气滞胃痛
D. 瘀阻胃痛
E. 瘀滞腹痛
```

参数6 `yes` 会保存：

```text
doubao_bot/last_question.png
doubao_bot/last_question.json
```

常用修改：

- WPS/浏览器全屏：参数1 改 `screen`
- 想要 JSON：参数3 改 `json`
- 想更严格：参数5 从 `0.3` 调到 `0.5`
- 不想保存截图：参数6 改 `no`

---

## 4. 第 3 行：写入文件

```text
功能：写入文件
参数1：D:/code/game_assistant/doubao_bot/cli_question.txt
参数2：question
参数3：w
参数4：
参数5：
参数6：
返回参数：wrote
```

对应 `skill_function/write_file.py`：

| 参数 | 含义 | 当前值 |
| --- | --- | --- |
| 参数1 path | 写入路径 | `doubao_bot/cli_question.txt` |
| 参数2 text | 写入内容，这里是第 2 行的 `question` | `question` |
| 参数3 mode | `w` 覆盖，`a` 追加 | `w` |

为什么要先写文件：

- 题目是多行文本
- 直接拼进命令行容易遇到引号、换行、逗号转义问题
- 先写文件，第 4 行只传路径

`write_file.py` 没有打印 `RETURN:`，所以 `wrote` 拿到的是它最后一行提示：

```text
已写入文件(w): D:/code/game_assistant/doubao_bot/cli_question.txt
```

后面的行不使用 `wrote`。

---

## 5. 第 4 行：运行命令

```text
功能：运行命令
参数1：cd /d D:\code\game_assistant && python -m doubao_bot.cli ask --question-file D:\code\game_assistant\doubao_bot\cli_question.txt --quiet
参数2～6：空
返回参数：answer
```

对应 `skill_function/run_command.py`：

1. `subprocess.run(command, shell=True, ...)` 执行命令
2. 打印 stdout（没有 stdout 才打印 stderr）
3. **只取 stdout 第一行**作为 `RETURN:`
4. 返回码 0 视为成功

命令拆开：

```bat
cd /d D:\code\game_assistant
&&
python -m doubao_bot.cli ask
  --question-file D:\code\game_assistant\doubao_bot\cli_question.txt
  --quiet
```

| 部分 | 作用 |
| --- | --- |
| `cd /d D:\code\game_assistant` | 切到项目目录，保证模块能找到 |
| `python -m doubao_bot.cli ask` | 调用豆包 CLI |
| `--question-file ...` | 读取第 3 行写好的题目 |
| `--quiet` | stdout 只输出一行答案，错误走 stderr |

`--quiet` 的输出可能是：

```text
C
```

或：

```text
AC
```

或判断题：

```text
对
```

所以 `answer` 变量就是 `C` / `AC` / `ABCDE` / `对`。

CLI 会自动读取 `ai_chat_config.json` 的 `doubao_cdp`：

```json
"new_chat": false,
"conversation_title": "答题专用",
"conversation_id": "<当前专用话题ID>",
"require_conversation": true
```

因此第 4 行会：

- 不新建话题
- 自动切回“答题专用”话题
- 在专用话题里发题、取答案

如果项目路径变了，改第 3、4 行里的两个路径即可。

不要去掉 `--quiet`：`运行命令` 只取第一行，去掉后第一行是调试信息，不是答案。

---

## 6. 第 5 行：移动到选项

```text
功能：移动到选项
参数1：answer
参数2：window
参数3：yes
参数4：coord
参数5：
参数6：
返回参数：pos
```

对应 `skill_function/move_to_option.py`：

| 参数 | 含义 | 当前值 |
| --- | --- | --- |
| 参数1 answer | 答案字母，来自第 4 行 | `answer` |
| 参数2 mode | `window` / `screen` / `cdp` / `config` | `window` |
| 参数3 move | `yes` 真移动；`no` 只算坐标 | `yes` |
| 参数4 return_mode | `coord` / `json` / `answer` | `coord` |
| 参数5 config_path | 留空用 `answer_bot/config.json` | 空 |
| 参数6 rounds | 留空用 `pointer.rounds`，当前 2 | 空 |

它做的是：

1. 再截一次图
2. OCR + 解析选项
3. 找到答案字母坐标
4. 按 `rounds` 移动鼠标

多选规则：

```text
answer = AC, rounds = 2
鼠标顺序：A -> C -> A -> C
```

单选只移动一次。

安全规则：

- 答案字母没识别到 → 不移动
- 坐标不可靠 → 不移动
- 不会移到题尾

常用修改：

- 先看坐标不移动：参数3 改 `no`
- 多选走三遍：参数6 填 `3`
- WPS/全屏：参数2 改 `screen`

---

## 7. 第 6 行：输出 answer

```text
功能：输出
参数1：answer
返回参数：空
```

把答案打印到运行日志，例如：

```text
C
```

不产生新变量。

---

## 8. 第 7 行：输出 pos

```text
功能：输出
参数1：pos
返回参数：空
```

把坐标打印到运行日志，例如：

```text
(C,326,370)
```

用来确认鼠标实际落点。

---

## 9. 为什么 C 总是识别不出来

这次实时截图 `doubao_bot/last_question.png` 的对比结果：

**2 倍 OCR：**

```text
A. 瘀阻胸痹心痛
B. 跌扑肿痛
气滞胃痛          <- C 的字母标记整个丢了
D. 瘀阻胃痛
E. 瘀滞腹痛
```

**3 倍 OCR：**

```text
A. 瘀阻胸痹心痛
B. 跌扑肿痛
C. 气滞胃痛       <- C 回来了
D. 瘀阻胃痛
E. 瘀滞腹痛
```

所以这次不是大小写，也不是逗号，而是 **RapidOCR 在 2 倍时把 `C.` 整个漏掉了**。

现在已经改成：

```json
"ocr": {
  "min_score": 0.3,
  "scale": 3.0
}
```

同时把 `run_ocr` 的像素上限提高到 2400 万，避免 3 倍被压回 2.2 倍。

3 倍实测：

```text
[2/5] OCR 完成: 117 行，用时约 9.5 秒
[3/5] C -> (325.5, 369.7) reliable=True
[4/5] AI 原始回答：ANSWER: ABCDE
[4/5] 解析答案: ['A', 'B', 'C', 'D', 'E']
```

之前修过的另外两种 OCR 变体也仍然兼容：

```text
B. 茯苓 c. 薏苡仁      -> 小写 c
B. 丹参 C, 百合        -> 逗号
B. 茯苓 C) 薏苡仁      -> 右括号
```

选项正则现在接受：

```text
A~E / a~e
. ． 、 : ： 。 ) ） , ， ; ；
```

---

## 10. 固定专用话题

`ai_chat_config.json` 的 `doubao_cdp`：

```json
"new_chat": false,
"conversation_title": "答题专用",
"conversation_id": "<当前专用话题ID>",
"require_conversation": true
```

行为：

- 每次 F9 不再新建话题
- 如果当前在别的对话，会自动切回“答题专用”
- 找不到专用话题时直接报错，不会把题发到别的对话
- 提示词开头会加“这是新的一道题，请忽略本对话之前的题目”

检查当前状态：

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.cli status
```

会显示：

```text
专用话题: title='答题专用' id='<当前专用话题ID>' new_chat=False require=True
当前话题 ID: <当前专用话题ID>  <= 已经是专用话题
```

重新创建一个干净话题：

```bat
python -m doubao_bot.cli dedicated --title 答题专用 --new
```

命令会新建话题、发一条“答题专用”作为标题，并把新的标题/ID 写回
`ai_chat_config.json`。

> 专用话题会累积所有题目；如果答了几十题后豆包变慢或开始混淆，
> 用上面的命令换一个新话题即可。

---

## 11. 常用修改速查

| 想做什么 | 改哪里 |
| --- | --- |
| 先看答案和坐标，不移动鼠标 | 用 `teacher_answer_dry.csv`；或第 5 行参数3 改 `no` |
| 截全屏而不是 Chrome 窗口 | 第 2、5 行参数1 改 `screen` |
| 多选走三遍 | 第 5 行参数6 填 `3` |
| 不想保存 OCR 截图 | 第 2 行参数6 改 `no` |
| 想自动启动豆包 | 第 1 行参数1 改 `ensure` |
| 想改成纯功能按钮链 | 用 `teacher_answer_steps.csv` |
| 想回到单行版 | 用 `teacher_answer_oneline.csv` |
| 项目换目录 | 改第 3、4 行里的两个路径 |
| 豆包提示找不到专用话题 | 运行 `python -m doubao_bot.cli dedicated --title 答题专用 --new` |

---

## 12. 最小排查顺序

1. 豆包是否带调试端口启动：

```bat
python -m doubao_bot.cli status
```

2. 看当前专用话题是否存在：

```text
专用话题: title='答题专用' id='...'
当前话题 ID: ...
```

3. 看第 2 行 OCR 结果：

```text
doubao_bot/last_question.png
doubao_bot/last_question.json
```

4. 看第 3 行写出的题目：

```text
doubao_bot/cli_question.txt
```

5. 单独跑第 4 行命令：

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.cli ask --question-file D:\code\game_assistant\doubao_bot\cli_question.txt --quiet
```

正常应只输出一行：

```text
C
```

6. 单独跑第 5 行（先不移动）：

```bat
python skill_function\move_to_option.py C window no coord
```

确认返回：

```text
RETURN:(C,x,y)
```

---

## 13. 注意

- game_assistant 的 F9 和 `answer_bot\hotkey.py` 的 F9 不要同时运行，二选一。
- CSV 改完后在游戏辅助里重新打开一次即可；配置和代码改动下一次 F9 自动生效。
- 想看到新增按钮 59~61，需重启一次 `game_assistant_v2.py`；只用 F9 跑 CSV 不需要。
- 测试时创建的旧“答题专用/ANSWER: C”话题可以直接在豆包左侧删除，保留当前配置的专用话题即可。
