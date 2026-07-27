# StreamPusher — RTSP → RTMP 推流工具

基于 **Python + PySide6 + FFmpeg** 的跨平台（Windows / Linux）桌面推流工具：
拉取相机 RTSP 流，通过 RTMP 推送到 **SRS / ZLMediaKit / nginx-rtmp** 等流媒体服务器。

## 功能特性

- **相机管理**：支持直接填写 RTSP 地址；也支持按品牌（海康威视 / 大华 / 宇视 / 华为 / 自定义模板）+ IP + 账号密码 + 通道/码流 自动生成 RTSP 地址
- **服务器管理**：配置多个 RTMP 服务器（地址 / 端口 / app / 鉴权参数）
- **推流鉴权**：键值参数（`?secret=` `?sign=` `?user=&pass=` 等）或自定义 Query 模板（支持 `{stream_key}` `{app}` 占位符）
- **推流执行**：默认 `-c copy` 转封装（CPU 占用极低），可选 H.264/AAC 转码（码率 / 分辨率 / 帧率）；拉流协议支持 TCP / UDP
- **本地文件推流**：可将本地 MP4 文件作为推流源，支持「循环推流」（`-stream_loop -1`）与原速（`-re`）推送；单文件播完即视为完成，不触发重连
- **在线探测**：
  - 相机：TCP 端口探测 + ffprobe RTSP 流深度探测
  - 流媒体服务器节点：TCP 端口可达性探测（RTMP 默认 1935），状态以「● 在线/离线/探测中/未探测」在列表中显示
- **自动重连**：拉流失败 / 推流断开自动重连，指数退避，可配置基础间隔、最大间隔与最大重试次数；用户主动停止不触发重连
- **任务管理**：多路并发推流、单个/批量启停、程序启动时自动开始推流；任务来源可为相机 RTSP 或本地 MP4 文件
- **日志管理**：应用日志 + 每路任务独立 FFmpeg 日志，文件自动轮转（`log/` 目录），可配置日志保存天数（过期自动清理），UI 内实时查看、分级过滤；日志中的账号密码与鉴权参数自动掩码
- **配置管理**：SQLite 持久化（`data/config.db`），支持 JSON 导入 / 导出
- **系统托盘**：关闭窗口最小化到托盘，推流后台继续运行
- **HTTP 远程 API**：内置零依赖 HTTP 服务（默认端口 `8900`），可远程查看/修改配置、查看相机/服务器/任务状态、远程启停推流任务，支持令牌鉴权与跨域（CORS）

## 环境准备

### 1. Python

需要 Python 3.10+：

```bash
pip install -r requirements.txt
```

### 2. FFmpeg

程序按以下优先级查找 `ffmpeg` / `ffprobe`：

1. 「设置」页中配置的路径
2. **程序目录下的 `ffmpeg/` 文件夹**（开发便利：将 `ffmpeg.exe`、`ffprobe.exe` 及 DLL 放入即可，本仓库已内置；**正式发布请勿随包分发，详见「开源组件与许可证」**）
3. 系统 `PATH`

手动安装方式：

- **Windows**：从 <https://www.gyan.dev/ffmpeg/builds/> 下载，解压后将 `bin` 目录内容放入本项目 `ffmpeg/` 文件夹
- **Ubuntu/Debian**：`sudo apt install ffmpeg`
- **CentOS/RHEL**：`sudo yum install epel-release && sudo yum install ffmpeg`

## 运行

```bash
python main.py
```

## 使用流程

1. **服务器管理** → 添加流媒体服务器（如 SRS：地址 + 端口 1935 + app `live`，按需启用鉴权），可点击「探测选中 / 全部探测」验证 TCP 端口可达性（状态列显示 ●）
2. **相机管理** → 添加相机（选择品牌自动生成 RTSP 地址，或直接粘贴地址），可点击「探测」验证在线状态
3. **推流任务** → 添加任务：
   - 来源选择「相机」：选择相机 + 服务器 + 流 Key
   - 来源选择「本地文件」：浏览选择 MP4，可勾选「循环推流」；点击「启动」开始推流
4. **日志** 页查看实时运行情况；日志文件位于 `log/`
5. **设置** → 可配置 FFmpeg 路径、探测超时、日志保留天数，以及 **HTTP 远程 API**（启用开关、监听地址/端口、访问令牌；修改后需重启程序生效）

### 各服务器鉴权说明

| 服务器 | 常见鉴权形式 | 配置方法 |
|---|---|---|
| SRS | `rtmp://host/live/key?secret=xxx` | 键值参数：`secret` = xxx |
| ZLMediaKit | `rtmp://host/live/key?sign=xxx` | 键值参数：`sign` = xxx |
| nginx-rtmp | `rtmp://host/live/key?user=a&pass=b`（on_publish 回调校验） | 键值参数：`user`、`pass` |
| 其他 | 任意 Query | 自定义模板，如 `token=abc&t={stream_key}` |

### 品牌 RTSP 模板

| 品牌 | 主码流示例 |
|---|---|
| 海康威视 | `rtsp://user:pass@ip:554/Streaming/Channels/101` |
| 大华 | `rtsp://user:pass@ip:554/cam/realmonitor?channel=1&subtype=0` |
| 宇视 | `rtsp://user:pass@ip:554/unicast/c1/s0/live` |
| 华为 | `rtsp://user:pass@ip:554/LiveMedia/ch1/Media1` |
| 自定义 | 支持 `{username} {password} {ip} {port} {channel} {stream}` 占位符 |

## 开源组件与许可证

本项目包含第三方开源组件，其版权与许可证详见 **[THIRD-PARTY.md](THIRD-PARTY.md)**。要点：

- **Qt / PySide6**：LGPL-3.0（动态链接使用，符合 LGPL 要求）
- **FFmpeg**：默认 LGPL-2.1；但**当前随附的 `ffmpeg/` 二进制为 GPL + nonfree 构建**
  （构建含 `--enable-gpl --enable-nonfree --enable-libfdk-aac --enable-libx264` 等），
  按 FFmpeg 许可**禁止再分发**，且整体受 GPL v3 约束。

> ⚠️ **分发前必读（FFmpeg 合规）**：当前仓库内置的 `ffmpeg/` 为 **GPL + nonfree** 构建
> （含 `--enable-gpl --enable-nonfree --enable-libfdk-aac --enable-libx264` 等），
> 按 FFmpeg 许可**禁止再分发**，且整体受 GPL v3 约束。
>
> **合规发布做法（推荐）**：打包时使用 `python build.py --no-ffmpeg` 跳过内置 FFmpeg；
> 程序运行时会自动回退到系统 `PATH` 中的 ffmpeg/ffprobe。请在发布说明中告知用户
> 自行安装 **LGPL-only** 构建的 ffmpeg（如 BtbN 的 `lgpl` 版、gyan.dev 的 `shared-lgpl` 版，
> 或系统包管理器 `apt install ffmpeg` 等）。
>
> 若确需将 ffmpeg 一并打包，则必须先替换为 LGPL-only 构建（移除 `--enable-gpl`/`--enable-nonfree`
> 及 libx264/x265/xvid/fdk-aac 等，H.264 改用 OpenH264 或 NVENC/AMF 硬件编码）。
> 详见 **[THIRD-PARTY.md](THIRD-PARTY.md)**。

## 打包发布

```bash
pip install pyinstaller
python build.py              # 目录模式（默认）：dist/StreamPusher/StreamPusher.exe
python build.py --onefile    # 单文件模式：dist/StreamPusher.exe
python build.py --console    # 保留控制台窗口，便于排查报错（调试用）
python build.py --no-ffmpeg  # 不打包内置 FFmpeg（合规发布推荐，需用户侧提供 LGPL ffmpeg）
```

### 外部目录与可移植性

程序运行所依赖的外部目录一律以「**可执行文件所在目录**」为基准，与启动时的命令行工作目录无关，
因此无论是双击运行、从文件管理器任意位置调用，还是 `--onedir`/`--onefile` 均正确访问：

| 目录 | 位置 | 说明 |
| --- | --- | --- |
| `data/` | 与可执行文件并列 | SQLite 配置库 `config.db`（相机/服务器/任务/设置） |
| `log/` | 与可执行文件并列 | 应用日志 `app.log` 与各任务独立 `tasks/<任务>.log` |
| `ffmpeg/` | 与可执行文件并列 | 可选：内置 ffmpeg/ffprobe；`build.py` 默认自动复制，使用 `--no-ffmpeg` 时跳过，程序改从系统 PATH 查找 |

打包脚本会把这些目录一并准备好（不存在时自动创建）。**请勿将程序放到需要管理员权限的受保护目录
（如 `C:\Program Files`）**，否则 `data/`、`log/` 可能因无写入权限而初始化失败；建议放在用户目录或普通文件夹。

## 目录结构

```
stream_pusher/
├── main.py                 # 程序入口
├── build.py                # PyInstaller 打包脚本
├── ffmpeg/                 # 内置 FFmpeg（ffmpeg.exe / ffprobe.exe / DLL）
├── models/                 # 数据模型（相机 / 服务器 / 任务）
├── core/                   # FFmpeg 封装、RTSP 模板、RTMP 鉴权、探测、推流状态机
├── services/               # 相机 / 服务器 / 任务管理、SQLite 配置存储
├── logger/                 # 日志（轮转 + UI 信号桥接）
├── ui/                     # PySide6 界面
├── resources/styles.qss    # 暗色主题
├── data/                   # 运行时生成：config.db
└── log/                    # 运行时生成：app.log 与 tasks/<任务>.log（可配置保存天数）
```

## HTTP 远程 API

程序内置一个基于标准库 `http.server` 的 HTTP 服务（零额外依赖），默认 **关闭**，
需在「设置 → HTTP 远程 API」中勾选启用并设置监听地址（默认 `0.0.0.0`）、端口（默认 `8900`）
与访问令牌，保存后**重启程序**生效。

- 所有响应均为 `application/json; charset=utf-8`，并带 `Access-Control-Allow-Origin: *`（便于前端跨域调用）。
- 若设置了访问令牌，请求需携带 `Authorization: Bearer <token>` 请求头，或 URL 参数 `?token=<token>`，否则返回 `401`。未设置令牌时任何请求均可访问。
- 写操作（新增/修改/删除配置与实体、启停任务）会经由主线程桥（Qt `BlockingQueuedConnection`）
  执行，避免在工作线程中直接操作 SQLite 或 Qt 对象导致崩溃；只读查询直接读取内存缓存，安全高效。
- 约定 `<id>` 为资源的 `id` 字段（实体创建时由系统自动生成，返回体中可见）。

### 通用错误码

| 状态码 | 含义 |
| --- | --- |
| 400 | 请求体不是合法 JSON，或 body 不是对象 |
| 401 | 缺少/错误的访问令牌 |
| 404 | 资源不存在（如 `id` 无效） |
| 409 | 操作冲突（如启动一个不存在或缺少相机/服务器的任务） |

### 端点一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查，返回 `{"status":"ok"}` |
| GET | `/api/status` | 概览：ffmpeg 就绪状态 + 相机/服务器/任务列表（含在线/推流状态） |
| GET | `/api/config` | 读取全部配置项（JSON 对象） |
| PUT / POST | `/api/config` | 修改配置（仅允许指定键），返回 `{"saved": {...}}` |
| GET | `/api/cameras` | 相机列表（每项含 `online`） |
| POST | `/api/cameras` | 新增相机，body 为相机对象，`id` 自动生成，返回 `201` |
| GET / PUT / DELETE | `/api/cameras/<id>` | 查看 / 更新 / 删除单台相机 |
| GET | `/api/servers` | 服务器节点列表（每项含 `online`） |
| POST | `/api/servers` | 新增服务器节点，返回 `201` |
| GET / PUT / DELETE | `/api/servers/<id>` | 查看 / 更新 / 删除单个节点 |
| GET | `/api/tasks` | 推流任务列表（每项含 `state`） |
| POST | `/api/tasks` | 新增任务（可指定 `source_type=camera|file` 等），返回 `201` |
| GET / PUT / DELETE | `/api/tasks/<id>` | 查看 / 更新 / 删除单个任务 |
| POST | `/api/tasks/<id>/start` | 远程启动推流，返回 `200`；失败返回 `409` |
| POST | `/api/tasks/<id>/stop` | 远程停止推流，返回 `200` |
| GET | `/api/logs?task=<任务名>&lines=200` | 读取日志；不带 `task` 读 `app.log`，带 `task` 读对应任务日志 |

### 字段说明

#### 相机（Camera）
| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `id` | str | 自动生成 | 资源唯一标识（创建时忽略传入值） |
| `name` | str | `""` | 显示名称 |
| `brand` | str | `direct` | `direct`(直填地址) / `hikvision` / `dahua` / `uniview` / `huawei` / `custom` |
| `ip` | str | `""` | 设备 IP（`brand=direct` 时无需） |
| `port` | int | `554` | RTSP 端口 |
| `username` / `password` | str | `""` | 设备账号密码 |
| `channel` | int | `1` | 通道号 |
| `stream_type` | str | `main` | `main`(主码流) / `sub`(子码流) |
| `rtsp_url` | str | `""` | `brand=direct` 时直接使用的 RTSP 地址 |
| `custom_template` | str | `""` | `brand=custom` 时的自定义地址模板 |
| `transport` | str | `tcp` | 拉流传输协议：`tcp` / `udp` |
| `remark` | str | `""` | 备注 |
| `online` | bool | — | **仅响应返回**，当前是否在线（本地不探测，恒为 `false`） |

#### 流媒体服务器（Server）
| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `id` | str | 自动生成 | 资源唯一标识 |
| `name` | str | `""` | 显示名称 |
| `type` | str | `SRS` | `SRS` / `ZLMediaKit` / `nginx-rtmp` / `其他` |
| `host` | str | `""` | 服务器地址（IP 或域名） |
| `port` | int | `1935` | 监听端口（RTMP 默认 1935） |
| `app` | str | `live` | 应用名（app） |
| `auth_enabled` | bool | `false` | 是否启用鉴权 |
| `auth_type` | str | `query` | `query`(键值拼接) / `custom`(自定义模板) |
| `auth_params` | object | `{}` | 鉴权键值对 |
| `custom_query` | str | `""` | `auth_type=custom` 时的自定义 Query 模板（支持 `{stream_key}`、`{app}` 占位符） |
| `remark` | str | `""` | 备注 |
| `online` | bool | — | **仅响应返回**，TCP 端口是否可达 |

#### 推流任务（StreamTaskConfig）
| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `id` | str | 自动生成 | 资源唯一标识 |
| `name` | str | `""` | 任务名称 |
| `camera_id` | str | `""` | `source_type=camera` 时的相机 ID（必填） |
| `server_id` | str | `""` | 目标服务器 ID（必填） |
| `stream_key` | str | `""` | 推流流名 / Key |
| `auto_start` | bool | `false` | 程序启动时是否自动开始 |
| `source_type` | str | `camera` | `camera`(RTSP 相机) / `file`(本地 MP4 文件) |
| `file_path` | str | `""` | `source_type=file` 时的本地文件路径（必填） |
| `loop_file` | bool | `false` | `source_type=file` 时是否循环推流 |
| `transcode_enabled` | bool | `false` | 是否转码（默认 `-c copy` 转封装） |
| `video_bitrate` | str | `2000k` | 转码码率（如 `2000k`） |
| `resolution` | str | `""` | 转码分辨率（如 `1280x720`，空为不缩放） |
| `fps` | int | `0` | 转码帧率（`0` 为不改变） |
| `max_retries` | int | `0` | 最大重连次数（`0` 表示无限重试） |
| `retry_interval` | int | `5` | 基础重连间隔（秒） |
| `max_retry_interval` | int | `60` | 最大重连间隔（秒） |
| `state` | str | — | **仅响应返回**：`未启动` / `启动中` / `推流中` / `重连中` / `已停止` / `错误` |

#### 配置项（Config）
| 键 | 类型 | 说明 |
| --- | --- | --- |
| `ffmpeg_path` | str | FFmpeg 可执行文件路径（留空则自动查找） |
| `ffprobe_path` | str | FFprobe 可执行文件路径（留空则自动查找） |
| `probe_timeout` | str | 在线探测超时（秒） |
| `log_retention_days` | str | 日志保留天数 |
| `http_enabled` | str | HTTP 服务是否启用（`"0"`/`"1"`） |
| `http_host` | str | HTTP 监听地址（如 `0.0.0.0`） |
| `http_port` | str | HTTP 监听端口（如 `8900`） |
| `api_token` | str | 访问令牌；修改后需重启程序使监听参数生效 |

### 调用示例

> 以下示例假设服务监听 `http://127.0.0.1:8900`，令牌为 `abc123`；实际使用时请将 `<id>` 替换为真实 id。
> 未设置令牌时可省略 `-H "Authorization: Bearer ..."` 与 `?token=`。

```bash
BASE=http://127.0.0.1:8900
AUTH='-H "Authorization: Bearer abc123"'

# 1) 健康检查
curl $AUTH $BASE/api/health
# -> {"status":"ok"}

# 2) 概览（含 ffmpeg 就绪、各列表与在线/状态）
curl $AUTH $BASE/api/status
# -> {"app":"StreamPusher","ffmpeg_ready":true,"ffmpeg_version":"...",
#     "counts":{"cameras":1,"servers":1,"tasks":1},
#     "cameras":[{"id":"...","name":"相机A","online":false,...}],
#     "servers":[{"id":"...","name":"SRS","online":true,...}],
#     "tasks":[{"id":"...","name":"任务1","state":"推流中",...}]}

# 3) 读取全部配置
curl $AUTH $BASE/api/config
# -> {"ffmpeg_path":"","probe_timeout":"12","http_enabled":"1",...}

# 4) 修改配置（仅允许表中的键，其余被忽略）
curl -X PUT -H "Content-Type: application/json" $AUTH \
  -d '{"probe_timeout":"20","log_retention_days":"30"}' $BASE/api/config
# -> {"saved":{"probe_timeout":"20","log_retention_days":"30"}}

# 5) 相机列表 / 详情
curl $AUTH $BASE/api/cameras
curl $AUTH $BASE/api/cameras/<相机ID>

# 6) 新增相机（直填 RTSP 地址）
curl -X POST -H "Content-Type: application/json" $AUTH \
  -d '{"name":"前门","brand":"direct","rtsp_url":"rtsp://admin:12345@192.168.1.64:554/stream"}' \
  $BASE/api/cameras
# -> 201，返回含自动生成的 id

# 7) 更新 / 删除相机
curl -X PUT -H "Content-Type: application/json" $AUTH \
  -d '{"name":"前门改"}' $BASE/api/cameras/<相机ID>
curl -X DELETE $AUTH $BASE/api/cameras/<相机ID>

# 8) 服务器节点列表 / 详情
curl $AUTH $BASE/api/servers
curl $AUTH $BASE/api/servers/<服务器ID>

# 9) 新增 SRS 服务器（带鉴权）
curl -X POST -H "Content-Type: application/json" $AUTH \
  -d '{"name":"SRS","type":"SRS","host":"192.168.1.10","port":1935,"app":"live",
       "auth_enabled":true,"auth_type":"query","auth_params":{"secret":"xxx"}}' \
  $BASE/api/servers
# -> 201

# 10) 任务列表 / 详情
curl $AUTH $BASE/api/tasks
curl $AUTH $BASE/api/tasks/<任务ID>

# 11) 新增「相机」推流任务
curl -X POST -H "Content-Type: application/json" $AUTH \
  -d '{"name":"前门推流","source_type":"camera","camera_id":"<相机ID>","server_id":"<服务器ID>","stream_key":"cam1"}' \
  $BASE/api/tasks

# 12) 新增「本地文件」循环推流任务
curl -X POST -H "Content-Type: application/json" $AUTH \
  -d '{"name":"循环推流","source_type":"file","file_path":"D:/videos/test.mp4",
       "loop_file":true,"server_id":"<服务器ID>","stream_key":"loop"}' \
  $BASE/api/tasks

# 13) 远程启停任务
curl -X POST $AUTH $BASE/api/tasks/<任务ID>/start   # -> {"ok":true,"state":"启动中"}
curl -X POST $AUTH $BASE/api/tasks/<任务ID>/stop    # -> {"ok":true}

# 14) 读取日志（不带 task 读 app.log；带 task 读对应任务日志）
curl "$AUTH $BASE/api/logs?lines=100"
curl "$AUTH $BASE/api/logs?task=<任务名>&lines=100"
# -> {"file":".../logs/app.log","lines":["2026-... [INFO] ...", ...]}
```

## 常见问题

- **推流马上断开重连**：多为 RTSP 地址、账号密码或服务器鉴权参数错误，查看该任务日志中的 FFmpeg 输出定位
- **画面卡顿 / 花屏**：优先使用 TCP 拉流协议；带宽不足时可启用转码降低码率
- **CPU 占用高**：关闭转码，使用默认转封装（`-c copy`）模式
