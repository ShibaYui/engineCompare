#!/bin/bash
# Qwen4-35B-A3B-Unbound（破甲）Splash 啟動腳本（Apple Silicon / M5 Pro 48GB）
# 使用不同埠與不同引擎（預設 8000）；48GB 機型跑 Q6_K 時不可與 llama-server 同時載入
# （會觸發 Metal OOM），請先用 ../stop_local_server.sh 停用另一引擎再啟動。
#
# Splash 用 DFlash2 draft 取代 llama.cpp 的 1207 MTP 推測解碼，
# PLE n-gram 表預設從 SSD 串流（不整表吃進 RAM）。
#
# 常用環境變數覆寫：
#   QUANT=Q6_K|Q4_K_M|RCO-IQ3_S  切換量化版本（預設 Q6_K）
#   PORT=8000                    監聽埠（預設 8000）
#   CTX_SIZE=65536               上下文窗口（預設 65536）
#   ENABLE_VISION=1|0            是否掛載 BF16 投影機（預設 0；需 _model/mmproj-BF16.gguf）
#   PLE_MEMORY=auto|off|2G       PLE 表串流快取大小（預設 auto）
#   DRAFT_MODEL=PATH             DFlash2 draft 目錄（預設 _model/DFlash2）
#   MODEL_ALIAS=NAME             額外註冊的 API 模型別名（預設 qwen4-35b-a3b-unbound，亦自動附加 qwen4）

set -euo pipefail

MODEL_DIR="$(cd "$(dirname "$0")" && pwd)"
QUANT="${QUANT:-Q6_K}"
PORT="${PORT:-8000}"
CTX_SIZE="${CTX_SIZE:-65536}"
ENABLE_VISION="${ENABLE_VISION:-0}"
PLE_MEMORY="${PLE_MEMORY:-auto}"
DRAFT_MODEL="${DRAFT_MODEL:-$MODEL_DIR/DFlash2}"
MODEL_ALIAS="${MODEL_ALIAS:-qwen4-35b-a3b-unbound}"

MODEL_REPO="nokeepai/Qwen4-35B-A3B-Unbound-GGUF"
TARGET_DIR="$MODEL_DIR/$QUANT"
MAIN_MODEL="$TARGET_DIR/Qwen4-35B-A3B-Unbound-$QUANT-00001-of-00002.gguf"

if [ ! -f "$MAIN_MODEL" ]; then
  echo "✘ 找不到模型主檔：$MAIN_MODEL" >&2
  echo "請先執行：$MODEL_DIR/download_model.sh" >&2
  exit 1
fi

if [ ! -d "$DRAFT_MODEL" ]; then
  echo "✘ 找不到 DFlash2 draft 目錄：$DRAFT_MODEL" >&2
  echo "請先執行：$MODEL_DIR/download_draft.sh" >&2
  exit 1
fi

ARGS=(
  serve
  --model "$MODEL_REPO:$QUANT"
  --model-dir "$TARGET_DIR"
  --draft-model "$DRAFT_MODEL"
  --port "$PORT"
  --max-context "$CTX_SIZE"
  --ple-memory "$PLE_MEMORY"
  --served-model-name "$MODEL_ALIAS"
)

if [ "$MODEL_ALIAS" != "qwen4" ]; then
  ARGS+=(--served-model-name qwen4)
fi

# Splash 的 --mmproj 只收 BF16/F32/F16，且與 --language-only 互斥。
# 如需開啟視覺，請設 ENABLE_VISION=1（需先下載 _model/mmproj-BF16.gguf）。
if [ "$ENABLE_VISION" = "1" ]; then
  MMPROJ_FILE="${MMPROJ_FILE:-$MODEL_DIR/mmproj-BF16.gguf}"
  if [ ! -f "$MMPROJ_FILE" ]; then
    echo "✘ 找不到 BF16 投影機：$MMPROJ_FILE" >&2
    echo "請先執行：VISION_ONLY=1 MMPROJ=BF16 $MODEL_DIR/download_model.sh" >&2
    exit 1
  fi
  ARGS+=(--mmproj "$MMPROJ_FILE")
else
  ARGS+=(--language-only)
fi

exec splash "${ARGS[@]}"
