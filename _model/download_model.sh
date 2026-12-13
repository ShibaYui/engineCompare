#!/bin/bash
# 下載 Qwen4-35B-A3B-Unbound GGUF（支援斷點續傳 + SHA-256 校驗）
# 預設：Q6_K（~49.68 GiB 主檔+PLE）+ mmproj-Q8_0.gguf（~586 MiB，llama.cpp）+ mmproj-BF16.gguf（~861 MiB，Splash）
#
# 環境變數：
#   QUANT=Q6_K|Q4_K_M|RCO-IQ3_S   指定量化檔位（預設 Q6_K）
#   ENABLE_VISION=1|0             是否下載視覺投影檔（預設 1）
#   MMPROJ=all|Q8_0|BF16          視覺投影精度：Q8_0(llama.cpp) / BF16(Splash) / all(兩者，預設)
#   VISION_ONLY=1|0               只下載/校驗視覺投影檔，跳過主模型（亦可用 --vision-only）
#   SKIP_VERIFY=1|0               跳過 SHA-256 校驗（預設 0）

set -euo pipefail

MODEL_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_BASE="https://huggingface.co/nokeepai/Qwen4-35B-A3B-Unbound-GGUF/resolve/main"
QUANT="${QUANT:-Q6_K}"
ENABLE_VISION="${ENABLE_VISION:-1}"
MMPROJ="${MMPROJ:-all}"
VISION_ONLY="${VISION_ONLY:-0}"
SKIP_VERIFY="${SKIP_VERIFY:-0}"

for arg in "$@"; do
  case "$arg" in
    --vision-only) VISION_ONLY=1 ;;
    -h|--help)
      echo "用法: $0 [--vision-only]"
      echo "環境變數："
      echo "  QUANT=Q6_K|Q4_K_M|RCO-IQ3_S   指定量化檔位（預設 Q6_K）"
      echo "  ENABLE_VISION=1|0             是否下載視覺投影檔（預設 1）"
      echo "  MMPROJ=all|Q8_0|BF16          視覺投影精度（預設 all）"
      echo "  VISION_ONLY=1|0               僅補齊視覺投影檔，略過主模型"
      echo "  SKIP_VERIFY=1|0               跳過 SHA-256 校驗（預設 0）"
      exit 0
      ;;
    *)
      echo "✘ 未知參數: $arg" >&2
      exit 1
      ;;
  esac
done

FILES=()
if [ "$VISION_ONLY" != "1" ]; then
  case "$QUANT" in
    Q6_K)
      FILES+=(
        "Q6_K/Qwen4-35B-A3B-Unbound-Q6_K-00001-of-00002.gguf|110d46146ab6c3c14ac8ce7c1e642f1d59912544673188924a06b4a463cb33d3"
        "Q6_K/Qwen4-35B-A3B-Unbound-Q6_K-00002-of-00002.gguf|537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e"
      )
      ;;
    Q4_K_M)
      FILES+=(
        "Q4_K_M/Qwen4-35B-A3B-Unbound-Q4_K_M-00001-of-00002.gguf|0f548b26489c00fcdb83355dcfc4bf6b0aaea9a6cd1ad5a8dda325c1157fb398"
        "Q4_K_M/Qwen4-35B-A3B-Unbound-Q4_K_M-00002-of-00002.gguf|4efe6316660dd33f098820555c7f94b5c4d8c895421185b228314be08c8fd651"
      )
      ;;
    RCO-IQ3_S)
      FILES+=(
        "RCO-IQ3_S/Qwen4-35B-A3B-Unbound-RCO-IQ3_S-00001-of-00002.gguf|e4d812fd1e5df4a959d1d62ceecc146fd38ca7e593c12d731c42670f6786a44c"
        "RCO-IQ3_S/Qwen4-35B-A3B-Unbound-RCO-IQ3_S-00002-of-00002.gguf|419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4"
      )
      ;;
    *)
      echo "✘ 不支援的 QUANT='$QUANT'（可用：Q6_K, Q4_K_M, RCO-IQ3_S）" >&2
      exit 1
      ;;
  esac
fi

if [ "$ENABLE_VISION" = "1" ]; then
  case "$MMPROJ" in
    all)
      FILES+=("mmproj-Q8_0.gguf|e06be4b4d600cbb7a5f6cea9aabe17727d7db755ec6e7dc7c19dd4c25028acd6")
      FILES+=("mmproj-BF16.gguf|0b6ddbf8bf4aa1ed9534457cd2cb694b16bea0914410e41c454dc6938018237e")
      ;;
    Q8_0)
      FILES+=("mmproj-Q8_0.gguf|e06be4b4d600cbb7a5f6cea9aabe17727d7db755ec6e7dc7c19dd4c25028acd6")
      ;;
    BF16)
      FILES+=("mmproj-BF16.gguf|0b6ddbf8bf4aa1ed9534457cd2cb694b16bea0914410e41c454dc6938018237e")
      ;;
    *)
      echo "✘ 不支援的 MMPROJ='$MMPROJ'（可用：all, Q8_0, BF16）" >&2
      exit 1
      ;;
  esac
fi

# 保留開源授權歸屬檔
FILES+=("NOTICE|skip")

download_file() {
  local rel_path="$1"
  local expected_sha="$2"
  local target="$MODEL_DIR/$rel_path"
  local url="$REPO_BASE/$rel_path?download=true"

  mkdir -p "$(dirname "$target")"

  if [ -f "$target" ] && [ "$SKIP_VERIFY" != "1" ] && [ "$expected_sha" != "skip" ]; then
    local existing_sha
    existing_sha="$(shasum -a 256 "$target" | awk '{print $1}')"
    if [ "$existing_sha" = "$expected_sha" ]; then
      echo "✔ 已存在且校驗通過：$rel_path ($existing_sha)"
      return 0
    fi
  elif [ -s "$target" ] && [ "$expected_sha" = "skip" ]; then
    echo "✔ 已存在：$rel_path"
    return 0
  fi

  echo "▶ 下載：$rel_path"
  if command -v curl >/dev/null 2>&1; then
    curl -L -C - --fail --retry 5 --retry-delay 3 -o "$target" "$url"
  else
    echo "✘ 找不到 curl" >&2
    exit 1
  fi

  if [ "$SKIP_VERIFY" != "1" ] && [ "$expected_sha" != "skip" ]; then
    echo "  ▶ 校驗 SHA-256..."
    local actual_sha
    actual_sha="$(shasum -a 256 "$target" | awk '{print $1}')"
    if [ "$actual_sha" != "$expected_sha" ]; then
      echo "✘ SHA-256 校驗失敗：$rel_path" >&2
      echo "  預期：$expected_sha" >&2
      echo "  實際：$actual_sha" >&2
      exit 1
    fi
    echo "  ✔ 校驗通過 ($actual_sha)"
  fi
}

if [ "$VISION_ONLY" = "1" ]; then
  echo "==> 開始下載視覺投影檔 (MMPROJ=$MMPROJ) 至 $MODEL_DIR"
else
  echo "==> 開始下載 Qwen4-35B-A3B-Unbound ($QUANT) 至 $MODEL_DIR"
fi
for entry in "${FILES[@]}"; do
  rel_path="${entry%%|*}"
  expected_sha="${entry##*|}"
  download_file "$rel_path" "$expected_sha"
done

echo ""
echo "✔ 模型下載與驗證完成！"
