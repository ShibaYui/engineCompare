#!/bin/bash
# 一鍵循序比較 llama-server 與 splash 的推論效率（避免同時載入 Q6_K 造成 Metal OOM）
#
# 用法：
#   ./bench_compare.sh                    # 預設比較 1234(llama-server) 與 8000(splash)
#   ./bench_compare.sh --long-prompt      # 加測長上下文 prefill
#   ./bench_compare.sh --ports 8000       # 只測 splash
#   ./bench_compare.sh --runs 5           # 自訂重複次數
#
# 常用環境變數（會自動傳遞給底層 start_qwen4_*.sh）：
#   QUANT=Q6_K|Q4_K_M|RCO-IQ3_S  切換量化版本（預設 Q6_K）
#   CTX_SIZE=65536               上下文窗口（預設 65536）

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

exec "$PYTHON_BIN" "$PROJECT_DIR/bench_engine.py" --auto "$@"
