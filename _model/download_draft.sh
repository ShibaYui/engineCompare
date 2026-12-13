#!/bin/bash
# 下載 Splash 所需的 DFlash2 draft（推測解碼用，754 MiB）
# 主模型不需要重下載：Splash 直接吃 _model/$QUANT 的分割 GGUF。

set -euo pipefail

MODEL_DIR="$(cd "$(dirname "$0")" && pwd)"
DRAFT_REPO="${DRAFT_REPO:-incoai/Qwen4-35B-A3B-DFlash2}"
DEST="${1:-$MODEL_DIR/DFlash2}"

mkdir -p "$DEST"

for f in config.json model.safetensors; do
  if [ -s "$DEST/$f" ]; then
    echo "✔ 已存在：$DEST/$f"
    continue
  fi
  echo "↓ $DRAFT_REPO/$f"
  curl -fSL --progress-bar -o "$DEST/$f.part" \
    "https://huggingface.co/$DRAFT_REPO/resolve/main/$f"
  mv "$DEST/$f.part" "$DEST/$f"
done

echo "✔ draft 就緒：$DEST"
