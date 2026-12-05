#!/usr/bin/env bash
# Cloud ENVIRONMENT setup script (paste into claude.ai/code → environment → Setup script).
# Runs as root once per environment build; the result is cached ~7 days. No secrets are available here.
set -e
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg fontconfig tesseract-ocr >/dev/null
# whisper.cpp (transcription)
if ! command -v whisper-cli >/dev/null; then
  git clone -q --depth 1 https://github.com/ggml-org/whisper.cpp /opt/whisper.cpp
  cmake -S /opt/whisper.cpp -B /opt/whisper.cpp/build -DCMAKE_BUILD_TYPE=Release >/dev/null
  cmake --build /opt/whisper.cpp/build -j"$(nproc)" --target whisper-cli >/dev/null
  ln -sf /opt/whisper.cpp/build/bin/whisper-cli /usr/local/bin/whisper-cli
fi
# HyperFrames CLI + its headless Chrome, pinned to the version bootstrap.sh checks for (HFV there). Keep the two equal:
# with 0.9.85 here every run reinstalled 0.9.106 at bootstrap (2026-12-02 audit).
npm install -g --silent hyperframes@0.9.106 >/dev/null 2>&1 || true
(mkdir -p /tmp/hf && cd /tmp/hf && npx -y hyperframes@0.9.106 doctor >/dev/null 2>&1) || true
# face-tracking reframe (editor.py / face.py); bootstrap.sh still installs it if this cached build lacks it
python3 -m pip install -q "opencv-python-headless<5" >/dev/null 2>&1 || python3 -m pip install -q --break-system-packages "opencv-python-headless<5" >/dev/null 2>&1 || true
echo "setup ok: $(ffmpeg -version | head -1 | cut -c1-30) | whisper-cli $(command -v whisper-cli)"
