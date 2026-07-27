# 第三方开源组件与许可证说明（Third-Party Notices）

本软件在分发时包含以下第三方组件，请遵守各自许可证条款。

> 说明：本文件为一般性合规说明，不构成法律意见。正式分发（尤其商业用途）建议咨询法务。

---

## 1. Qt / PySide6

- **组件**：Qt 框架及 PySide6 Python 绑定
- **版权**：Copyright (C) 2008–2025 The Qt Company Ltd. 及其贡献者
- **许可证**：GNU Lesser General Public License v3.0（**LGPL-3.0**）
- **使用方式**：本软件以动态链接方式使用 PySide6，满足 LGPL 对"可替换库"的要求（用户可用兼容版本的 Qt/PySide6 替换）。
- **许可证全文**：https://www.gnu.org/licenses/lgpl-3.0.html
- **对应源码**：https://code.qt.io/ 或 https://www.qt.io/

---

## 2. FFmpeg

- **组件**：FFmpeg / FFprobe 及配套动态库（`ffmpeg/` 目录）
- **版权**：Copyright (c) 2000–2025 the FFmpeg developers
- **默认许可证**：GNU Lesser General Public License v2.1+（**LGPL-2.1**）
- **许可证全文**：https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html
- **源码与法律说明**：https://ffmpeg.org/legal.html

### ⚠️ 随附构建的合规提示（重要）

当前 `ffmpeg/` 目录下的二进制构建配置包含：

```
--enable-gpl --enable-nonfree --enable-version3
--enable-libfdk-aac --enable-libx264 --enable-libx265 --enable-libxvid ...
```

- 含 `--enable-nonfree`（libfdk-aac）的构建**按 FFmpeg 许可证约定禁止再分发**；
- 含 `--enable-gpl`（libx264 等）的构建整体受 **GPL v3** 约束。

**合规发布的最简做法（推荐）**：直接用 `python build.py --no-ffmpeg` 打包，
**不随包分发任何 FFmpeg 二进制**；程序运行时会自动从系统 `PATH` 查找 ffmpeg/ffprobe，
只需在发布文档中告知用户自行安装 LGPL-only 构建即可（见下方链接），无需自行重新编译。

若仍需将 ffmpeg 一并打包，则须先替换为 **LGPL-only** 构建，即移除
`--enable-gpl`、`--enable-nonfree` 以及 libx264 / libx265 / libxvid / libfdk-aac 等组件；
H.264 编码可改用 **OpenH264**（`--enable-libopenh264`，本项目构建已含，非 GPL/nonfree）
或硬件编码器（**NVENC / AMF**，本项目构建已含）。

替换后可选用公开的 LGPL 构建，例如：
- BtbN FFmpeg-Builds 的 `lgpl` 版：https://github.com/BtbN/FFmpeg-Builds
- gyan.dev 的 `shared-lgpl` 版：https://www.gyan.dev/ffmpeg/builds/

---

## 3. 本软件（业务代码）

- **许可证**：见仓库根目录 `LICENSE` 文件。
- 版权归本软件作者所有。
