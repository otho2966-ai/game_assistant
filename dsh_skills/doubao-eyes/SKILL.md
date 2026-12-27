---
name: doubao-eyes
description: >-
  给当前 Agent 提供“眼睛”：截取当前 Windows 屏幕并用 RapidOCR 识别文字。
  当用户提到「看一下屏幕 / 屏幕上写了什么 / 截图识别 / OCR / 界面上的文字 / 报错弹窗」时使用。
whenToUse: >-
  需要读取当前屏幕内容、但不方便让用户复制文字时；只读，不点击、不输入。
---

# doubao-eyes（截图 + OCR）

这是 `D:\code\game_assistant` 项目提供的屏幕 OCR 能力。
它只截屏并识别文字，**不点击、不输入、不修改任何东西**。

## 调用

```bat
cd /d D:\code\game_assistant
python -m doubao_bot.vision see-screen --json --workspace D:\code\game_assistant\workspace
```

返回 JSON：

```json
{
  "path": "D:\\code\\game_assistant\\workspace\\screen_20261115_215500.png",
  "size": [3440, 1440],
  "lines": 132,
  "text": "屏幕上的文字…",
  "save_error": ""
}
```

## 输出怎么用

- `path`：截图文件路径，需要时可以再读图/裁剪
- `text`：OCR 文本，直接拿来做总结、找报错、找按钮文字
- `lines`：识别到的行数

需要更细的区域时，可以先用 Python/PIL 裁剪 `path` 再 OCR；
或者调用项目里的题目 OCR：

```bat
python skill_function\question_ocr.py config "" text no 0.3 yes
```

它会锁定屏幕上最上面的完整题目 + 选项，返回 `question`。

## 独立豆包 Agent 里的 see_screen

如果你用的是独立 Agent：

```bat
python -m doubao_bot.agent --workspace D:/code/game_assistant --readonly "看一下当前屏幕，告诉我屏幕上的主要文字"
```

Agent 会调用内置 `see_screen` 工具，把 OCR 文本回喂给豆包。

## 注意

- 截图可能包含敏感信息（聊天、密码、身份证等）；只在用户明确要求时使用。
- 这是只读能力；不会点击屏幕上的按钮。
- 如果 OCR 结果为空：确认屏幕不是全黑/锁屏，或调大 `--scale`（默认 2.0）。
