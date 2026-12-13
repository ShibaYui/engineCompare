#!/bin/bash
# Qwen4-35B-A3B-Unbound llama-server 啟動腳本（Apple Silicon / Metal 48GB 最佳化）
# 預設載入 Q6_K + N-gram CPU/mmap 懶載入 + 64K Q8 KV Cache + 1207 MTP 推測解碼
#
# 常用環境變數覆寫：
#   QUANT=Q6_K|Q4_K_M|RCO-IQ3_S  切換量化版本（預設 Q6_K）
#   PORT=1234                    監聽埠（預設 1234）
#   CTX_SIZE=65536               上下文窗口（預設 65536）
#   LAZY_MODE=on|auto|off        N-gram/PLE 懶載入（預設 on）
#   ENABLE_MTP=1|0               是否啟用 1207 MTP 推測解碼（預設 1）
#   ENABLE_VISION=1|0            是否掛載 mmproj-Q8_0.gguf（預設 1）

set -euo pipefail

MODEL_DIR="$(cd "$(dirname "$0")" && pwd)"
QUANT="${QUANT:-Q6_K}"
PORT="${PORT:-1234}"
CTX_SIZE="${CTX_SIZE:-65536}"
LAZY_MODE="${LAZY_MODE:-on}"
ENABLE_MTP="${ENABLE_MTP:-1}"
ENABLE_VISION="${ENABLE_VISION:-1}"
MODEL_ALIAS="${MODEL_ALIAS:-qwen4-35b-a3b-unbound}"

MAIN_MODEL="$MODEL_DIR/$QUANT/Qwen4-35B-A3B-Unbound-$QUANT-00001-of-00002.gguf"
MMPROJ_FILE="$MODEL_DIR/mmproj-Q8_0.gguf"

if [ ! -f "$MAIN_MODEL" ]; then
  echo "✘ 找不到模型主檔：$MAIN_MODEL" >&2
  echo "請先執行：$MODEL_DIR/download_model.sh" >&2
  exit 1
fi

ARGS=(
  -m "$MAIN_MODEL"
  --alias "$MODEL_ALIAS"
  --host 127.0.0.1
  --port "$PORT"
  --jinja
  -c "$CTX_SIZE"
  -ngl 99
  -fa on
  -ctk q8_0
  -ctv q8_0
  --load-mode mmap
  --lazy-mode "$LAZY_MODE"
  -ot per_layer_token_embd=CPU
  --temp 0.7
  --top-p 0.95
  --top-k 20
  --repeat-penalty 1.0
)

if [ -n "${PLE_FILE:-}" ] && [ -f "$PLE_FILE" ]; then
  ARGS+=(--ple "$PLE_FILE")
fi

if [ "$ENABLE_VISION" = "1" ] && [ -f "$MMPROJ_FILE" ]; then
  ARGS+=(--mmproj "$MMPROJ_FILE")
fi

if [ "$ENABLE_MTP" = "1" ]; then
  ARGS+=(--spec-type draft-mtp --spec-draft-n-max "${MTP_MAX:-3}")
fi

exec llama-server "${ARGS[@]}"
