#!/usr/bin/env bash
# 下载仓库里没放的大文件：两个配音声库（约 260MB）和手写体字体（约 25MB）。
# 用法：在 animation/ 目录下执行  bash tools/fetch_assets.sh
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p voices assets/fonts
TTS=https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models
for f in vits-piper-zh_CN-huayan-medium vits-melo-tts-zh_en; do
  if [ ! -d "voices/$f" ]; then
    echo "下载声库 $f ..."
    curl -fL --retry 3 -o "voices/$f.tar.bz2" "$TTS/$f.tar.bz2"
    tar xjf "voices/$f.tar.bz2" -C voices
    rm "voices/$f.tar.bz2"
  fi
done

# Melo 的词典里没有「姐姐」「妹妹」，补上正确的轻声读法
LEX=voices/vits-melo-tts-zh_en/lexicon.txt
grep -q '^姐姐 ' "$LEX" || printf '姐姐 j ie j ie 3 3 5 5\n妹妹 m ei m ei 4 4 5 5\n' >> "$LEX"

if [ ! -f assets/fonts/LXGWWenKai-Medium.ttf ]; then
  echo "下载字体 霞鹜文楷 ..."
  curl -fL --retry 3 -o assets/fonts/LXGWWenKai-Medium.ttf \
    https://github.com/lxgw/LxgwWenKai/releases/latest/download/LXGWWenKai-Medium.ttf
fi

echo "完成。emoji 字体用的是系统自带的 Noto Color Emoji（Debian/Ubuntu: apt install fonts-noto-color-emoji）。"
