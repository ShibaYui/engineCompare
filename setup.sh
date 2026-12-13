#!/bin/bash
# 新環境一鍵建置腳本（Apple Silicon macOS）：安裝 llama.cpp、Splash 與 Python 3 並驗證版本
# 用法：./setup.sh [--download]

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
DO_DOWNLOAD=0

for arg in "$@"; do
  case "$arg" in
    --download) DO_DOWNLOAD=1 ;;
    -h|--help)
      echo "用法: $0 [--download]"
      echo "  --download  安裝完工具後接續下載 Qwen4 GGUF 主模型與 DFlash2 draft"
      exit 0
      ;;
    *)
      echo "✘ 未知參數: $arg" >&2
      exit 1
      ;;
  esac
done

echo "==> [1/4] 檢查平台與 Homebrew"
if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
  echo "✘ 本基準環境僅支援 Apple Silicon macOS (arm64)" >&2
  exit 1
fi

macos_ver="$(sw_vers -productVersion 2>/dev/null || echo "0")"
macos_major="${macos_ver%%.*}"
rest="${macos_ver#*.}"
macos_minor="${rest%%.*}"
if [ "${macos_major:-0}" -lt 26 ] || { [ "${macos_major:-0}" -eq 26 ] && [ "${macos_minor:-0}" -lt 4 ]; }; then
  echo "⚠ 偵測到 macOS $macos_ver；incoai/tap/splash 要求 macOS 26.4 以上，後續安裝 splash 可能會失敗。" >&2
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "✘ 找不到 Homebrew，請先安裝：https://brew.sh/" >&2
  exit 1
fi

echo "==> [2/4] 安裝推論引擎與執行工具（llama.cpp / incoai/tap/splash / python3）"
for pkg in llama.cpp python3; do
  if brew list --formula "$pkg" >/dev/null 2>&1; then
    echo "  ✔ $pkg 已安裝"
  else
    echo "  ▶ 安裝 $pkg ..."
    brew install "$pkg"
  fi
done

if ! brew tap | grep -qx "incoai/tap"; then
  echo "  ▶ 加入 Homebrew tap: incoai/tap ..."
  brew tap incoai/tap
fi

if brew list --formula "incoai/tap/splash" >/dev/null 2>&1 || brew list --formula "splash" >/dev/null 2>&1; then
  echo "  ✔ splash 已安裝"
else
  echo "  ▶ 安裝 incoai/tap/splash ..."
  brew install incoai/tap/splash
fi

echo "==> [3/4] 設定腳本執行權限"
chmod +x \
  "$PROJECT_DIR/setup.sh" \
  "$PROJECT_DIR/bench_engine.py" \
  "$PROJECT_DIR/bench_compare.sh" \
  "$PROJECT_DIR/stop_local_server.sh" \
  "$PROJECT_DIR/_model/download_all.sh" \
  "$PROJECT_DIR/_model/download_model.sh" \
  "$PROJECT_DIR/_model/download_draft.sh" \
  "$PROJECT_DIR/_model/start_qwen4_llama.sh" \
  "$PROJECT_DIR/_model/start_qwen4_splash.sh"

echo "==> [4/4] 驗證工具鏈版本"
echo "  python3:      $(python3 --version)"
echo "  llama-server: $(llama-server --version 2>&1 | head -n 1)"
echo "  splash:       $(splash --version 2>&1 | head -n 1)"

if [ "$DO_DOWNLOAD" -eq 1 ]; then
  echo ""
  exec "$PROJECT_DIR/_model/download_all.sh"
fi

echo ""
echo "✔ 環境建置完成！"
echo "下一步："
echo "  1. 下載測試模型與 DFlash2 draft（預設 Q6_K ~51 GiB，支援斷點續傳）："
echo "     $PROJECT_DIR/_model/download_all.sh"
echo "  2. 一鍵循序比較 llama-server 與 splash 效率："
echo "     $PROJECT_DIR/bench_compare.sh --long-prompt"
