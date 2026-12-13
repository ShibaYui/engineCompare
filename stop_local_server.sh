#!/bin/bash
# 安全停止背景啟動的本地推理引擎（預設停用 llama-server，並清理本專案啟動的 splash；--all 可同時停止所有 splash）
# 用法：./stop_local_server.sh [--all|--llama|--splash]

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
LLAMA_PID_FILE="$PROJECT_DIR/llama-server.pid"
SPLASH_PID_FILE="$PROJECT_DIR/splash.pid"

STOP_LLAMA=1
STOP_SPLASH_PID=1
STOP_SPLASH_ALL=0

for arg in "$@"; do
  case "$arg" in
    --all)
      STOP_LLAMA=1
      STOP_SPLASH_PID=1
      STOP_SPLASH_ALL=1
      ;;
    --llama)
      STOP_LLAMA=1
      STOP_SPLASH_PID=0
      STOP_SPLASH_ALL=0
      ;;
    --splash)
      STOP_LLAMA=0
      STOP_SPLASH_PID=1
      STOP_SPLASH_ALL=1
      ;;
    -h|--help)
      echo "用法: $0 [--all|--llama|--splash]"
      echo "  (無參數)   停止 llama-server，並停止記錄在 splash.pid 的 splash"
      echo "  --all      同時停止 llama-server 與任何背景執行中的 splash serve"
      echo "  --llama    僅停止 llama-server"
      echo "  --splash   僅停止 splash"
      exit 0
      ;;
    *)
      echo "✘ 未知參數: $arg" >&2
      exit 1
      ;;
  esac
done

wait_pid_exit() {
  local pid="$1"
  local label="$2"
  local i
  for i in $(seq 1 30); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -9 "$pid" 2>/dev/null || true
    sleep 0.5
    echo "⚠ $label (PID $pid) 未在 15 秒內結束，已強制終止"
  fi
}

stop_pid_file() {
  local pid_file="$1"
  local label="$2"
  if [ -f "$pid_file" ]; then
    local pid
    pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait_pid_exit "$pid" "$label"
      echo "✔ 已停止 $label (PID $pid)"
    fi
    rm -f "$pid_file"
  fi
}

if [ "$STOP_LLAMA" -eq 1 ]; then
  stop_pid_file "$LLAMA_PID_FILE" "llama-server"
  if pgrep -x llama-server >/dev/null 2>&1; then
    pkill -x llama-server 2>/dev/null || true
    for _ in $(seq 1 30); do
      pgrep -x llama-server >/dev/null 2>&1 || break
      sleep 0.5
    done
    if pgrep -x llama-server >/dev/null 2>&1; then
      pkill -9 -x llama-server 2>/dev/null || true
      sleep 0.5
    fi
    echo "✔ 已清理剩餘 llama-server 程序"
  fi
fi

if [ "$STOP_SPLASH_PID" -eq 1 ]; then
  stop_pid_file "$SPLASH_PID_FILE" "splash"
fi

if [ "$STOP_SPLASH_ALL" -eq 1 ]; then
  splash_pids="$(pgrep -f "/splash/.*libexec/.*(install/launcher\.py|server\.server)" 2>/dev/null || true)"
  if [ -n "$splash_pids" ]; then
    for spid in $splash_pids; do
      if kill -0 "$spid" 2>/dev/null; then
        kill "$spid" 2>/dev/null || true
        wait_pid_exit "$spid" "splash"
        echo "✔ 已清理剩餘 splash 程序 (PID $spid)"
      fi
    done
  fi
fi
