# -*- coding: utf-8 -*-
"""PyInstaller 打包脚本

用法:
    pip install pyinstaller
    python build.py              # 目录模式（默认）：dist/StreamPusher/StreamPusher.exe
    python build.py --onefile    # 单文件模式：dist/StreamPusher.exe
    python build.py --console    # 保留控制台窗口（便于查看报错，调试用）
    python build.py --no-ffmpeg  # 不打包内置 FFmpeg（需目标机器 PATH 已提供 ffmpeg/ffprobe）

设计要点:
- 程序运行时所需的「外部目录」 data/、log/、ffmpeg/ 均位于【可执行文件所在目录】。
  打包后这些目录与可执行文件并列，程序启动即据此自动读取/创建，与启动时的 CMD 工作目录无关，
  因此无论是双击运行还是从任意路径调用都能正确访问。
- ffmpeg/ 默认会随包一起复制到产物目录，程序自动优先使用该目录下的 ffmpeg（无需另行安装）。
  使用 --no-ffmpeg 时跳过复制：此时程序会在运行时改为从系统 PATH 查找 ffmpeg/ffprobe。
  注意：内置的 ffmpeg 为 GPL+nonfree 构建，依法禁止再分发，发布前请改用 --no-ffmpeg
  并确保用户侧提供 LGPL-only 构建的 ffmpeg（详见 THIRD-PARTY.md）。
"""
import os
import shutil
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def _parse_args():
    onefile = "--onefile" in sys.argv
    console = "--console" in sys.argv
    no_ffmpeg = "--no-ffmpeg" in sys.argv
    return onefile, console, no_ffmpeg


def _copy_tree(src, dst):
    if not os.path.isdir(src):
        return
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print("已复制", src, "->", dst)


def main():
    onefile, console, no_ffmpeg = _parse_args()
    sep = ";" if sys.platform == "win32" else ":"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--name", "StreamPusher",
    ]
    if not console:
        cmd.append("--windowed")          # 无控制台窗口（GUI 发布版）
    if onefile:
        cmd.append("--onefile")           # 单文件模式
    # 资源文件（样式表等）随包携带
    cmd += ["--add-data", f"resources{sep}resources"]
    # PyInstaller 可能无法静态分析到的隐式依赖
    cmd += ["--hidden-import", "PySide6.QtXml"]
    cmd.append("main.py")

    print("执行:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=BASE)

    # 产物根目录（即可执行文件所在目录）
    exe_dir = (os.path.join(BASE, "dist") if onefile
               else os.path.join(BASE, "dist", "StreamPusher"))

    # 1) 复制内置 ffmpeg（程序优先使用此目录）；--no-ffmpeg 时跳过
    if no_ffmpeg:
        ffmpeg_dst = os.path.join(exe_dir, "ffmpeg")
        if os.path.isdir(ffmpeg_dst):
            shutil.rmtree(ffmpeg_dst)  # 清掉历史构建残留，避免误带
        print("已跳过内置 FFmpeg 复制（--no-ffmpeg）。"
              "发布后请确保目标机器 PATH 中提供可用的 ffmpeg/ffprobe。")
    else:
        _copy_tree(os.path.join(BASE, "ffmpeg"), os.path.join(exe_dir, "ffmpeg"))

    # 2) 预创建运行时外部目录（程序也会按需自动创建）
    os.makedirs(os.path.join(exe_dir, "data"), exist_ok=True)
    os.makedirs(os.path.join(exe_dir, "log"), exist_ok=True)

    # 3) 附带说明文档
    if os.path.exists(os.path.join(BASE, "README.md")):
        shutil.copy(os.path.join(BASE, "README.md"),
                    os.path.join(exe_dir, "README.md"))

    exe_name = "StreamPusher.exe" if sys.platform == "win32" else "StreamPusher"
    print("\n打包完成:")
    print(f"  可执行文件 : {os.path.join(exe_dir, exe_name)}")
    print(f"  数据目录   : {os.path.join(exe_dir, 'data')}   (SQLite 配置库 config.db)")
    print(f"  日志目录   : {os.path.join(exe_dir, 'log')}")
    if no_ffmpeg:
        print("  FFmpeg     : (未打包，需系统 PATH 提供 ffmpeg/ffprobe)")
    else:
        print(f"  FFmpeg     : {os.path.join(exe_dir, 'ffmpeg')}")
    print("\n提示: 程序以「可执行文件所在目录」为基准访问以上外部目录，"
          "请保证该目录可写（切勿放入需要管理员权限的受保护目录）。")


if __name__ == "__main__":
    main()
