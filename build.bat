@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MCLAN 单文件打包（需在 Windows 上运行）
python -m pip install --quiet --disable-pip-version-check pyinstaller
if errorlevel 1 (
  echo 安装 pyinstaller 失败，请先确认已装 Python 3.10+ 并加入 PATH
  pause
  exit /b 1
)
python tools\build_exe.py
echo.
pause
