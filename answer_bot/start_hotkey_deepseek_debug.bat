@echo off
chcp 65001 >/dev/null
setlocal
cd /d "%~dp0.."
set "CC_BAT=D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat"
if not exist "%CC_BAT%" (
  echo [ERROR] Not found: %CC_BAT%
  pause
  exit /b 1
)
set "ANTHROPIC_BASE_URL="
set "ANTHROPIC_API_KEY="
set "DEFAULT_MODEL="
for /f "tokens=1,* delims==" %%A in ('findstr /b /c:"set ANTHROPIC_BASE_URL=" "%CC_BAT%"') do set "ANTHROPIC_BASE_URL=%%B"
for /f "tokens=1,* delims==" %%A in ('findstr /b /c:"set DEFAULT_MODEL=" "%CC_BAT%"') do set "DEFAULT_MODEL=%%B"
for /f "tokens=1,* delims==" %%A in ('findstr /b /c:"set ANTHROPIC_API_KEY=" "%CC_BAT%"') do set "ANTHROPIC_API_KEY=%%B"
set "ANTHROPIC_MODEL=%DEFAULT_MODEL%"
if not defined ANTHROPIC_API_KEY (
  echo [ERROR] Could not read ANTHROPIC_API_KEY from %CC_BAT%
  pause
  exit /b 1
)
echo Model: %ANTHROPIC_MODEL%
echo Base : %ANTHROPIC_BASE_URL%
echo Debug: F9=start, F10=pause, dry-run (no mouse move). Close this window to exit.
python -m answer_bot.hotkey --dry-run --no-popup --config answer_bot\config.deepseek.json
pause
