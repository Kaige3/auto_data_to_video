# VideoFactory - 全自动短视频素材采集与处理流水线

VideoFactory 是一个基于“工程思维”构建的企业级短视频素材处理系统。它将数据采集、视频下载、语音转文字（ASR）以及后续处理等步骤完全解耦，通过 SQLite 数据库实现状态流转和任务协同。

## 🌟 核心特性

- **数据驱动流转**：摒弃脆弱的 JSON 文本，使用 SQLite 数据库统一管理素材元数据、指标快照和加工结果。
- **职责完全解耦**：拦截器（眼）、下载器（搬运工）、ASR（大脑）各自作为独立进程运行，互不阻塞。
- **防重复与防封禁**：基于 ID 的物理存储命名法（彻底告别文件重名），并内置模拟真人的随机休眠机制。
- **智能增量分析**：流水表记录视频点赞、曝光等数据的变化轨迹，轻松计算“24小时爆发力”。

## 📁 目录结构与模块说明

```text
VideoFactory/
├── asr_extractor.py       # 大脑：自动轮询数据库，将下载好的视频提取音频并转录为文字 (依赖 Whisper)
├── data_manager.py        # 核心：SQLite 数据库操作与本地资源目录管理，负责所有的状态流转
├── fast_extract.py        # 眼：基于 Playwright 拦截有米有数 GraphQL 接口，提取数据入库
├── safe_downloader.py     # 搬运工：自动轮询数据库，下载处于“待下载”状态的视频
├── manual_asr_test.py     # 工具：根据视频 ID，手动强制执行下载与 ASR 提取
├── start_factory.bat      # 启动器：一键启动拦截、下载、ASR三个后台服务
├── requirements.txt       # Python 依赖清单
└── data/                  # 本地资源与数据目录 (运行后自动生成)
    ├── youmi_data.db      # SQLite 核心数据库文件
    ├── raw_videos/        # 下载的原始 MP4 视频 (按 ID 命名)
    └── audio_cache/       # ASR 提取过程中的临时音频缓存
```

## 🛠️ 环境准备

### 1. 安装 Python 依赖

建议使用 Python 3.10+ 版本，并在虚拟环境中执行：

```bash
pip install -r requirements.txt
```

### 2. 安装系统依赖 (FFmpeg)

ASR 提取音频需要系统安装 `FFmpeg`。
- **Windows**: 请下载 FFmpeg 的预编译版，并将其 `bin` 目录加入到系统的环境变量 `PATH` 中。
- **Mac/Linux**: 使用 `brew install ffmpeg` 或 `sudo apt install ffmpeg` 安装。

## 🚀 运行与使用

### 方式一：一键启动流水线 (推荐)

在 Windows 环境下，直接双击运行项目根目录的：
**`start_factory.bat`**

它会同时弹出三个终端窗口，分别运行：
1. `fast_extract.py` (等待页面加载并拦截数据)
2. `safe_downloader.py` (后台静默下载)
3. `asr_extractor.py` (后台静默提取文案)

**操作步骤：**
1. 启动后，会自动弹出一个受控的 Chrome 浏览器。
2. 登录目标网站。
3. **关键**：在弹出的浏览器中手动滚动页面，或使用影刀等 RPA 工具接管 CDP 端口（9222）自动翻页。
4. 此时，拦截器会将数据写入数据库，下载器和 ASR 程序将自动接力处理，整个过程完全自动化。

### 方式二：手动处理指定视频

如果你想单独测试某个视频的提取流程，可以使用提供的工具脚本。
只需传入该视频在数据库中的 `id`：

```bash
python manual_asr_test.py <视频ID>
# 例如: python manual_asr_test.py fc794da65079fc9a8489dfd6ee2851b5
```
该脚本会自动查询数据库中的视频链接、执行下载、提取音频并输出 Whisper 识别出的文案，最后将文案回写至数据库。

## 🗄️ 数据库状态流转说明 (status)

| 状态码 | 含义 | 负责处理的模块 |
| :---: | :--- | :--- |
| `0` | 待下载 | 被 `fast_extract.py` 抓取入库的初始状态 |
| `1` | 已下载，待 ASR | 被 `safe_downloader.py` 成功下载后的状态 |
| `2` | ASR 已完成，待 LLM | 被 `asr_extractor.py` 成功提取文案后的状态 |
| `-1` | 处理失败 | 任何环节发生致命错误（如链接失效）时的状态 |

## ⚠️ 注意事项

- **FFmpeg 报错**：如果运行 ASR 时提示 `ModuleNotFoundError: No module named 'ffmpeg'`，请确保已经执行了 `pip install ffmpeg-python`。如果提示找不到 ffmpeg 命令，请检查系统环境变量。
- **拦截失败**：如果 `fast_extract.py` 没有输出拦截日志，请确保你是在**程序弹出的那个浏览器**中进行操作的，而不是你自己日常使用的 Chrome。
