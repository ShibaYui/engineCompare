#!/bin/bash
# 一鍵下載對比測試所需模型：Qwen4-35B-A3B-Unbound GGUF + DFlash2 draft
# 可透過環境變數覆寫：QUANT=Q6_K|Q4_K_M|RCO-IQ3_S、ENABLE_VISION=1|0、MMPROJ=all|Q8_0|BF16、SKIP_VERIFY=1|0

set -euo pipefail

MODEL_DIR="$(cd "$(dirname "$0")" && pwd)"

for arg in "$@"; do
  case "$arg" in
    -h|--help)
      echo "用法: $0"
      echo "環境變數："
      echo "  QUANT=Q6_K|Q4_K_M|RCO-IQ3_S  指定量化檔位（預設 Q6_K）"
      echo "  ENABLE_VISION=1|0            是否下載視覺投影檔（預設 1）"
      echo "  MMPROJ=all|Q8_0|BF16         視覺投影精度（預設 all）"
      echo "  SKIP_VERIFY=1|0              是否跳過 SHA-256 校驗（預設 0）"
      exit 0
      ;;
    *)
      echo "✘ 未知參數: $arg" >&2
      exit 1
      ;;
  esac
done

"$MODEL_DIR/download_model.sh"
echo ""
"$MODEL_DIR/download_draft.sh"
