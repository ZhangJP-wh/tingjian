# 听笺

在 Apple 芯片 Mac 上下载影音、整理文字稿、生成 AI 总结和核心观点。可以粘贴分享链接，也可以导入本地文件。支持导出 Word、MP4 和 MP3，在任务卡片中预览或补做成果。

## 安装

准备原生 arm64 的 Python 3.12 和 Node.js 22 或更新版本。使用 Homebrew 时可运行 `brew install python@3.12 node`。下载仓库 ZIP 并解压，在终端进入项目目录执行

```sh
bash install.sh --models
.venv/bin/python app.py --foreground
```

首次安装会从 PyPI 安装依赖，并从 Hugging Face 下载数 GB 的 mlx-community/Qwen3-ASR-1.7B-bf16 和 mlx-community/Qwen3-1.7B-4bit 权重。只需下载或转换影音时可用 `bash install.sh` 跳过模型，以后运行 `.venv/bin/python download_models.py` 补装。

启动后访问 [听笺前台](http://127.0.0.1:18765/)，保持终端运行。以后可双击“听笺前台.command”。也可运行 `.venv/bin/python app.py`，手动访问 [后台入口](http://127.0.0.1:8765/)。两种模式共享文库。

## 使用

1. 粘贴 YouTube、哔哩哔哩、小宇宙、X、抖音、小红书、视频号或 TikTok 链接，或选择本地文件。平台限制、登录状态、网络和内容类型会影响可用性。仅处理有权保存的内容。
2. 勾选成果后点击“开始处理”。文字稿优先使用字幕，缺少字幕时调用本地语音识别。小宇宙单集仅提供音频源。识别和总结结果请对照原始内容核实。
3. 在本地文库查看成果。点击已完成的文字稿或总结可预览并打开 Word 原稿，临时编辑不会写回。重试和补做保留编号。同一链接按相同要求重新提交会替换旧任务并清理旧文件，请先备份需要保留的版本。

### 可选的发言人识别

另行获取与 sherpa-onnx 兼容且有权使用的模型，将分段模型放在 `models/speaker/sherpa-onnx-pyannote-segmentation-3-0/model.onnx`，说话人嵌入模型放在 `models/speaker/speaker.onnx`。自动安装脚本不包含这两个模型，缺少时仍可转录，发言人可能显示为待确认。

## 隐私与数据

任务、来源链接和成果保存在 `outputs/`，请妥善保管。服务仅面向本机，请勿公开端口。下载会访问来源平台，授权重试可能读取所选浏览器的登录状态。转录与总结使用本地模型。主动使用墨问功能时会复制或发送当前文字，请先检查内容。不要提交个人文件、登录凭据或模型权重。
