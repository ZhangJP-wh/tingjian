#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ln -sf "$(.venv/bin/python -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')" .venv/bin/ffmpeg
chmod +x 听笺前台.command
if [[ "${1:-}" == --models ]]; then
  .venv/bin/python download_models.py
fi
