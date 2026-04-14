from __future__ import annotations

from pathlib import Path
import os
import platform
import shlex
import subprocess


def open_file_at_line(path: Path, line_number: int) -> tuple[bool, str]:
    if not path.exists():
        return False, f"文件不存在: {path}"

    override = os.environ.get("RGUI_OPEN_CMD", "").strip()
    if override:
        command = [
            part.format(path=str(path), line=line_number)
            for part in shlex.split(override, posix=platform.system() != "Windows")
        ]
        try:
            subprocess.Popen(command)
            return True, f"已通过自定义命令打开：{path.name}:{line_number}"
        except OSError as exc:
            return False, f"自定义打开命令执行失败: {exc}"

    system_name = platform.system()

    try:
        if system_name == "Windows":
            os.startfile(str(path))
        elif system_name == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        return False, f"无法打开文件: {exc}"

    return True, f"已用系统默认应用打开 {path.name}。行号 {line_number} 可在结果中查看；如需精确跳转，可设置环境变量 RGUI_OPEN_CMD。"
