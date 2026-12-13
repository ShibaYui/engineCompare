Note: llama-server 與 Splash 本地推論效率對比操作手冊
===

[TOC]

在 Apple Silicon Mac 上，以全自動循序啟停方式重現 `Qwen4-35B-A3B-Unbound` 於 `llama-server`（1207 MTP 推測解碼）與 `Splash`（DFlash2 推測解碼）的首字延遲（TTFT）、長上下文預讀（prefill）與生成速度（decode）對照測試，解決 48 GB 統一記憶體同時載入雙引擎會觸發記憶體爆滿（Metal OOM）的量測問題。

* 白話版

這套工具就像在同一條賽道上，讓兩位賽車手（`llama-server` 與 `Splash`）輪流開同一台大引擎跑車（`Qwen4-35B-A3B-Unbound` 模型），並拿碼錶幫他們計時。因為跑車太耗電腦記憶體，兩位車手同時發動會直接當機，所以工具會自動安排「第一位跑完熄火、清場後再換第二位上場」。

它做的幾件事：

1. **準備環境與模型**：自動安裝兩套推論程式，並下載約 51 GB 的模型檔與圖片讀取配件，斷線也能接著抓並自動檢查檔案有沒有壞。
2. **輪流開關防當機**：先關掉舊程式清出記憶體，再單獨啟動其中一套引擎，測完立刻關閉，避免記憶體爆滿。
3. **碼錶計時算成績**：連測數次「第一個字多快跳出來」、「每秒吐幾個字」與「一次讀長文章的速度」，最後印出中位數成績單。

裝好以後（見下面的安裝與快速上手），每次一句：

```bash=
./bench_compare.sh --long-prompt
```

跑完會在畫面上看到「引擎效率對照表」，列出兩邊的反應時間與吐字速度。想自己查單一項目或調次數：

```bash=
./bench_compare.sh --long-prompt --ports 8000       # 只測 Splash 這套引擎
./bench_compare.sh --runs 5 --max-tokens 512        # 每套連測 5 次、每次生成 512 個詞
QUANT=Q4_K_M ./bench_compare.sh --long-prompt       # 改測較省記憶體的 Q4_K_M 版本
```

它不做的事：不評分回答內容好不好、不提供聊天網頁介面，也不會在測完後把引擎留在背景耗電（除非另外加 `--keep-running`）。要先有的東西：一台 Apple Silicon Mac（建議 48 GB 以上記憶體，系統 macOS 26.4 以上）、Homebrew，以及約 60 GB 可用硬碟空間。

* 工作流程

```mermaid
sequenceDiagram
    participant User as 使用者
    participant Compare as bench_compare.sh / bench_engine.py
    participant Stop as stop_local_server.sh
    participant Llama as llama-server (埠 1234)
    participant Splash as splash (埠 8000)

    User->>Compare: 執行 ./bench_compare.sh --long-prompt
    Compare->>Stop: 執行 stop_local_server.sh --all 釋放記憶體
    Stop-->>Compare: 確認無殘留程序
    Compare->>Llama: 呼叫 _model/start_qwen4_llama.sh 背景啟動
    Compare->>Llama: 輪詢 /health 直到回傳 200
    Llama-->>Compare: 就緒，並由 /v1/models 回報模型 ID
    Compare->>Llama: 串流 /v1/chat/completions（3 次生成 + 1 次長上下文）
    Llama-->>Compare: 回傳串流 chunk 與 usage 統計
    Compare->>Stop: 終止 llama-server 並呼叫 --all 釋放記憶體
    Compare->>Splash: 呼叫 _model/start_qwen4_splash.sh 背景啟動
    Compare->>Splash: 輪詢 /health 與 /ready 直到皆回傳 200
    Splash-->>Compare: 完成 15 步 warmup 後就緒，回報模型 ID
    Compare->>Splash: 串流 /v1/chat/completions（3 次生成 + 1 次長上下文）
    Splash-->>Compare: 回傳串流 chunk 與 usage 統計
    Compare->>Stop: 終止 splash 並呼叫 --all 釋放記憶體
    Compare-->>User: 輸出中位數「引擎效率對照表」
```

* 檔案結構

```bash
20261213_engineCompare/         # 專案根目錄
├── .gitignore                  # 排除 *.gguf、*.safetensors、_model/<QUANT>/、*.log、*.pid
├── README.md                   # 專案快速說明
├── playbook.md                 # 本文件：HackMD 操作手冊與實測紀錄
├── note.txt                    # 原始踩坑修補過程與完整實測 log 備查
├── setup.sh                    # 新環境一鍵安裝 llama.cpp、splash、python3 並設執行權限
├── bench_compare.sh            # 一鍵循序對比包裝腳本（呼叫 bench_engine.py --auto）
├── bench_engine.py             # 串流基準測試主程式（啟停控制、健康檢查、TTFT/decode/prefill 量測）
├── stop_local_server.sh        # 安全停止 llama-server 與 splash 並等待記憶體釋放
├── docs/
│   └── images/                 # README「畫面」章節的執行示意圖與 build_screens.py 產圖腳本
└── _model/
    ├── NOTICE                  # Qwen4-35B-A3B-Unbound Apache 2.0 授權與歸屬聲明
    ├── download_all.sh         # 依序執行 download_model.sh 與 download_draft.sh
    ├── download_model.sh       # 下載並 SHA-256 校驗 GGUF 主模型與 mmproj（支援續傳）
    ├── download_draft.sh       # 下載 Splash 推測解碼所需的 DFlash2 draft
    ├── start_qwen4_llama.sh    # llama-server 啟動腳本（埠 1234、64K ctx、Q8 KV、1207 MTP）
    └── start_qwen4_splash.sh   # splash 啟動腳本（埠 8000、64K ctx、DFlash2、模型別名註冊）
```

* 快速上手

```bash=
# 第一次使用：先完成「前置需求與安裝」與「第一次導入」（或一鍵 ./setup.sh --download）

# 每次使用：自動依序啟停兩套引擎，加測長上下文 prefill 並印出中位數對照表
./bench_compare.sh --long-prompt
```


## 技術概述

### 架構摘要

| 元件 | 版本 | 用途 |
|------|------|------|
| `llama-server` (`llama.cpp`) | 1.1.1 (build 12977) | 對照組推論引擎（埠 `1234`，1207 MTP 推測解碼 + PLE CPU/mmap 懶載入） |
| `splash` (`incoai/tap/splash`) | 1.8.1 | 實驗組推論引擎（埠 `8000`，DFlash2 推測解碼 + PLE SSD 串流） |
| `Qwen4-35B-A3B-Unbound-GGUF` | `Q6_K` / `Q4_K_M` / `RCO-IQ3_S` | 受測 MoE 主模型（預設 `Q6_K` 分割雙檔約 49.68 GiB，Apache 2.0 by nokeep） |
| `mmproj-Q8_0.gguf` / `mmproj-BF16.gguf` | `Q8_0` (586 MiB) / `BF16` (861 MiB) | 視覺多模態投影檔（`llama-server` 用 `Q8_0`；`Splash` 僅收 `BF16`/`F16`/`F32`） |
| `Qwen4-35B-A3B-DFlash2` | BF16 safetensors (754 MiB) | `Splash` 推測解碼專用 draft 模型（`incoai/Qwen4-35B-A3B-DFlash2`） |
| `Python` | 3.x（僅標準函式庫） | 執行 `bench_engine.py` 控制伺服器生命週期與 SSE 串流計時 |

### 兩引擎組態與實測基準對照

以下為 Apple Silicon Mac（48 GiB 統一記憶體）載入 `Q6_K` 的架構差異與三輪實測中位數摘要：

| 比較項目 | `llama-server` (埠 `1234`) | `Splash` (埠 `8000`) |
|------|------|------|
| 推測解碼機制 | `1207 MTP`（`--spec-type draft-mtp --spec-draft-n-max 3`，無需額外 draft 檔） | `DFlash2`（`--draft-model _model/DFlash2`，754 MiB safetensors） |
| PLE (n-gram 表) 策略 | `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU` | `--ple-memory auto` 從 SSD 串流（約 20,752 MiB 留 SSD，row cache 337 MiB） |
| Routed Experts 與 KV | `-ngl 99` 全上 Metal GPU、`-fa on`、KV `-ctk q8_0 -ctv q8_0` | `--expert-memory auto`（約 26,881 MiB）、KV `int8`、cached states `int8`、activations `bf16` |
| 視覺投影預設行為 | 預設開啟（`ENABLE_VISION=1`），掛載 `mmproj-Q8_0.gguf` | 預設關閉（`ENABLE_VISION=0`，`--language-only`）；設 `1` 時掛載 `mmproj-BF16.gguf` |
| 就緒端點與模型名稱驗證 | 僅 `/health`（無 `/ready`）；單模型模式忽略請求中的 `model` 字串 | 提供 `/health` 與 `/ready`（含 15 步 warmup）；嚴格比對 `--served-model-name` |
| Decode 吞吐量（同開視覺 `ENABLE_VISION=1`） | `45.8 tok/s`（256 tokens 總耗時 `5.6 s`，暖 TTFT `49.6 ms`） | `72.3 tok/s`（256 tokens 總耗時 `3.6 s`，暖 TTFT `24.6 ms`，快約 **1.58x**） |
| Decode 吞吐量（同關視覺 `ENABLE_VISION=0`） | `45.8 tok/s`（256 tokens 總耗時 `5.6 s`，暖 TTFT `44.3 ms`） | `70.0 tok/s`（256 tokens 總耗時 `3.7 s`，暖 TTFT `24.7 ms`，快約 **1.53x**） |
| 長上下文 Prefill（~2.47k tokens，無快取） | `982–1022 tok/s`（TTFT `2421.6–2522.8 ms`；頁快取預熱時曾達 `3696 tok/s`） | `2849–2852 tok/s`（TTFT `866.8–868.5 ms`，冷態比較快約 **2.8–2.9x**） |

### 核心設計理念

1. **循序獨佔記憶體避免 Metal OOM**：在 48 GiB 機型跑 `Q6_K` 時，`llama-server` 與 `Splash` 各自需佔用約 27–33 GiB 統一記憶體；`bench_engine.py --auto` 強制執行「停舊引擎 → 等待程序完全退出 → 啟新引擎 → 測完釋放」，徹底排除記憶體競爭與 `kIOGPUCommandBufferCallbackErrorOutOfMemory`。
2. **自動對齊雙引擎 API 差異**：`Splash` 嚴格檢查請求的 `model` 欄位且需等 `/ready` 完成 15 步 warmup；`llama-server` 則無 `/ready` 端點。測試器統一先查 `/v1/models` 取得真實 ID，並將 `/ready` 回傳 `404`/`405`/`501` 視為無該端點而放行。
3. **防快取作弊與零外部相依**：長上下文 prefill 測試會在固定長文後附加 64 字元隨機英文字串，避開伺服器端的 prompt prefix cache；所有網路請求與寬度對齊皆以 Python 3 標準函式庫完成，不需建立虛擬環境即可執行。


## 前置需求與安裝

> [!Tip]
> **硬體與系統門檻**
>
> * **硬體**：Apple Silicon Mac（`arm64`）。跑預設 `Q6_K` 建議 **48 GB 以上統一記憶體**；32 GB 以下機型請在下載與測試時指定 `QUANT=Q4_K_M` 或 `QUANT=RCO-IQ3_S`。
> * **作業系統**：**macOS 26.4 以上**（`incoai/tap/splash` 1.8.1 的最低系統要求）。
> * **磁碟與網路**：約 **55–60 GB** 可用空間，且能連線至 `huggingface.co` 與 Homebrew 套件庫。

```bash=
# 1. 確認架構為 Apple Silicon (arm64) 且 macOS 版本 >= 26.4
uname -s -m
sw_vers -productVersion

# 2. 確認 Homebrew 與 curl 已就緒（若無 Homebrew 請見 https://brew.sh/）
brew --version
curl --version

# 3. 確認可用磁碟空間大於 60 GB
df -h .
```


## 腳本與設定

本章以流程圖說明每支腳本與設定檔的行為，不貼原始碼；原始碼以 repo 內的檔案為準（各小節第一行即路徑）。

### 環境建置腳本 `setup.sh`

> [!Important]
> **`setup.sh`：** 檢查 Apple Silicon 與 macOS 版本、透過 Homebrew 安裝 `llama.cpp` / `splash` / `python3`，並補齊所有腳本執行權限。

```mermaid
flowchart TD
    A["執行 ./setup.sh [--download]"] --> B{"解析命令列參數"}
    B -->|"-h / --help"| B1["印出用法並結束 (結束碼 0)"]
    B -->|"未知參數"| B2["印出 ✘ 未知參數 (結束碼 1)"]
    B -->|"無參數或 --download"| C{"uname 為 Darwin + arm64？"}
    C -->|否| C1["印出 ✘ 本基準環境僅支援 Apple Silicon macOS (結束碼 1)"]
    C -->|是| D{"sw_vers >= 26.4？"}
    D -->|否| D1["印出 ⚠ macOS 版本低於 26.4 警告，繼續執行"]
    D -->|是| E{"command -v brew 存在？"}
    D1 --> E
    E -->|否| E1["印出 ✘ 找不到 Homebrew (結束碼 1)"]
    E -->|是| F["檢查並 brew install llama.cpp python3"]
    F --> G["若無 incoai/tap 則執行 brew tap incoai/tap"]
    G --> H["檢查並 brew install incoai/tap/splash"]
    H --> I["chmod +x 根目錄與 _model/ 下共 9 支腳本"]
    I --> J["印出 python3 / llama-server / splash 版本"]
    J --> K{"有帶 --download？"}
    K -->|是| L["exec _model/download_all.sh"]
    K -->|否| M["印出 ✔ 環境建置完成！與下一步提示 (結束碼 0)"]
```

| 參數 | 作用 |
|------|------|
| `--download` | 工具鏈安裝與驗證完成後，直接 `exec _model/download_all.sh` 接續下載模型與 draft |
| `-h`, `--help` | 顯示參數說明並以結束碼 `0` 離開 |

> [!Note]
> **為什麼對 macOS 版本只印警告而不直接中止？**
>
> `llama.cpp` 在較舊版 macOS 仍可正常安裝與測試；僅印出 `⚠` 警告可讓舊系統使用者先裝好 `llama-server` 單獨跑 `--ports 1234`。

### 模型總下載腳本 `_model/download_all.sh`

> [!Important]
> **`_model/download_all.sh`：** 依序串聯 `_model/download_model.sh` 與 `_model/download_draft.sh`，一次備齊兩套引擎所需的全部權重檔。

```mermaid
flowchart TD
    A["執行 ./_model/download_all.sh"] --> B{"解析命令列參數"}
    B -->|"-h / --help"| B1["印出支援的環境變數說明 (結束碼 0)"]
    B -->|"其他參數"| B2["印出 ✘ 未知參數 (結束碼 1)"]
    B -->|"無參數"| C["執行 _model/download_model.sh"]
    C -->|結束碼非 0| C1["set -e 中止腳本 (繼承失敗結束碼)"]
    C -->|結束碼 0| D["執行 _model/download_draft.sh"]
    D --> E["全部權重與 draft 就緒 (結束碼 0)"]
```

| 參數 | 作用 |
|------|------|
| `QUANT`（環境變數） | 透傳給 `download_model.sh`，可選 `Q6_K`（預設）、`Q4_K_M`、`RCO-IQ3_S` |
| `ENABLE_VISION`（環境變數） | 透傳給 `download_model.sh`，`1`（預設）下載視覺投影檔、`0` 略過 |
| `MMPROJ`（環境變數） | 透傳給 `download_model.sh`，`all`（預設）、`Q8_0` 或 `BF16` |
| `SKIP_VERIFY`（環境變數） | 透傳給 `download_model.sh`，`1` 跳過 SHA-256 校驗、`0`（預設）強制校驗 |

> [!Note]
> **為什麼要把總下載拆成包裝腳本？**
>
> `Splash` 與 `llama-server` 共用同一份分割 GGUF 主模型，但 `Splash` 額外需要 `DFlash2` draft。獨立出 `download_all.sh` 可避免使用者只跑了 `download_model.sh` 就啟動 `Splash` 而撞上缺 draft 錯誤。

### GGUF 主模型與視覺投影下載腳本 `_model/download_model.sh`

> [!Important]
> **`_model/download_model.sh`：** 從 Hugging Face 下載指定量化的 `Qwen4-35B-A3B-Unbound` 分割 GGUF、兩種精度的 `mmproj` 與 `NOTICE`，支援斷點續傳與 SHA-256 校驗。

```mermaid
flowchart TD
    A["執行 ./_model/download_model.sh [--vision-only]"] --> B{"VISION_ONLY == 1？"}
    B -->|否| C{"檢查 QUANT 值"}
    C -->|"Q6_K / Q4_K_M / RCO-IQ3_S"| D["將對應 00001 與 00002 雙分割 GGUF 與 SHA-256 加入清單"]
    C -->|"其他值"| C1["印出 ✘ 不支援的 QUANT (結束碼 1)"]
    B -->|是| E{"ENABLE_VISION == 1？"}
    D --> E
    E -->|是| F{"檢查 MMPROJ 值"}
    F -->|"all / Q8_0 / BF16"| G["將 mmproj-Q8_0.gguf 及/或 mmproj-BF16.gguf 加入清單"]
    F -->|"其他值"| F1["印出 ✘ 不支援的 MMPROJ (結束碼 1)"]
    E -->|否| H["將 NOTICE (校驗標記 skip) 加入清單"]
    G --> H
    H --> I["逐一處理清單檔案：檢查本地目標檔是否已存在"]
    I --> J{"檔案已存在且 shasum -a 256 相符？"}
    J -->|是| K["印出 ✔ 已存在且校驗通過，直接略過 curl"]
    J -->|否| L["執行 curl -L -C - --fail --retry 5 下載或續傳"]
    L --> M{"SKIP_VERIFY != 1 且非 skip？"}
    M -->|是| N{"shasum -a 256 相符？"}
    N -->|否| N1["印出 ✘ SHA-256 校驗失敗與預期/實際雜湊 (結束碼 1)"]
    N -->|是| O["印出 ✔ 校驗通過"]
    M -->|否| O
    K --> P["下一個檔案；全部完成後印出 ✔ 模型下載與驗證完成！ (結束碼 0)"]
    O --> P
```

| 參數 | 作用 |
|------|------|
| `--vision-only` / `VISION_ONLY=1` | 略過約 50 GB 的主模型，只下載或校驗視覺投影檔（適合事後補齊 `mmproj-BF16.gguf`） |
| `QUANT` | 主模型量化檔位：`Q6_K`（預設，約 49.68 GiB）、`Q4_K_M`、`RCO-IQ3_S` |
| `ENABLE_VISION` | `1`（預設）一併下載視覺投影檔；`0` 僅下載純文字主模型與 `NOTICE` |
| `MMPROJ` | `all`（預設，同時抓 `Q8_0` 與 `BF16`）、`Q8_0`（586 MiB，`llama-server` 用）、`BF16`（861 MiB，`Splash` 用） |
| `SKIP_VERIFY` | `0`（預設）下載前後執行 `shasum -a 256` 校驗；`1` 略過雜湊計算 |

> [!Note]
> **為什麼在呼叫 `curl -C -` 之前要先算一次既有檔案的 SHA-256？**
>
> 對已經完整下載完畢的檔案直接執行 `curl -C -` 續傳，部分伺服器會回傳 HTTP 416 Range Not Satisfiable 導致腳本失敗；先核對雜湊相符即跳過，既避開 HTTP 416 又能確保既有檔案未損毀。

### DFlash2 Draft 下載腳本 `_model/download_draft.sh`

> [!Important]
> **`_model/download_draft.sh`：** 下載 `Splash` 推測解碼所需的 `incoai/Qwen4-35B-A3B-DFlash2`（`config.json` 與 `model.safetensors`，約 754 MiB）。

```mermaid
flowchart TD
    A["執行 ./_model/download_draft.sh [DEST]"] --> B["mkdir -p 建立目標目錄 (預設 _model/DFlash2)"]
    B --> C["迴圈檢查 config.json 與 model.safetensors"]
    C --> D{"目標檔已存在且非空 (-s)？"}
    D -->|是| E["印出 ✔ 已存在：<路徑>，略過下載"]
    D -->|否| F["curl -fSL 下載至 <檔名>.part 暫存檔"]
    F -->|失敗| F1["curl 回傳非 0，留下 .part 並中止腳本"]
    F -->|成功| G["mv <檔名>.part 為正式檔名"]
    E --> H["兩檔皆處理完畢，印出 ✔ draft 就緒 (結束碼 0)"]
    G --> H
```

| 參數 | 作用 |
|------|------|
| `$1`（位置參數 `DEST`） | 自訂儲存目錄（預設為 `_model/DFlash2`） |
| `DRAFT_REPO`（環境變數） | Hugging Face 來源 repo（預設 `incoai/Qwen4-35B-A3B-DFlash2`） |

> [!Note]
> **為什麼用 `.part` 暫存檔再 `mv`？**
>
> 腳本以 `[ -s "$DEST/$f" ]`（檔案存在且大小大於 0）判斷是否跳過；先寫入 `.part`、成功後才原子更名，可避免下載中斷留下的半截檔案在下次執行時被誤判為已完成。

### `llama-server` 啟動腳本 `_model/start_qwen4_llama.sh`

> [!Important]
> **`_model/start_qwen4_llama.sh`：** 以 Apple Silicon 48 GB 最佳化參數啟動 `llama-server`（預設埠 `1234`、64K context、Q8 KV cache、PLE CPU/mmap 懶載入、1207 MTP 推測解碼）。

```mermaid
flowchart TD
    A["執行 ./_model/start_qwen4_llama.sh"] --> B["載入環境變數預設值 (QUANT=Q6_K, PORT=1234, CTX_SIZE=65536 等)"]
    B --> C{"_model/$QUANT/...-00001-of-00002.gguf 存在？"}
    C -->|否| C1["印出 ✘ 找不到模型主檔 與 download_model.sh 提示 (結束碼 1)"]
    C -->|是| D["組裝基礎參數：--host 127.0.0.1 --port $PORT --jinja -ngl 99 -fa on -ctk q8_0 -ctv q8_0 --load-mode mmap --lazy-mode $LAZY_MODE -ot per_layer_token_embd=CPU"]
    D --> E{"有設定 PLE_FILE 且檔案存在？"}
    E -->|是| E1["附加 --ple $PLE_FILE"]
    E -->|否| F{"ENABLE_VISION == 1 且 mmproj-Q8_0.gguf 存在？"}
    E1 --> F
    F -->|是| F1["附加 --mmproj _model/mmproj-Q8_0.gguf"]
    F -->|否| G{"ENABLE_MTP == 1？"}
    F1 --> G
    G -->|是| G1["附加 --spec-type draft-mtp --spec-draft-n-max ${MTP_MAX:-3}"]
    G -->|否| H["exec llama-server ${ARGS[@]} 取代當前程序"]
    G1 --> H
```

| 參數 | 作用 |
|------|------|
| `QUANT` | 載入的量化子目錄：`Q6_K`（預設）、`Q4_K_M`、`RCO-IQ3_S` |
| `PORT` | 監聽埠號（預設 `1234`，僅綁定 `127.0.0.1`） |
| `CTX_SIZE` | 上下文長度 `-c`（預設 `65536`） |
| `LAZY_MODE` | PLE / n-gram 懶載入模式 `--lazy-mode`：`on`（預設）、`auto`、`off` |
| `ENABLE_MTP` / `MTP_MAX` | `ENABLE_MTP=1`（預設）啟用 `draft-mtp` 推測解碼；`MTP_MAX` 控制最大猜測步數（預設 `3`） |
| `ENABLE_VISION` | `1`（預設）在 `mmproj-Q8_0.gguf` 存在時自動掛載；`0` 強制純文字模式 |
| `MODEL_ALIAS` | `--alias` 對外顯示的模型別名（預設 `qwen4-35b-a3b-unbound`） |
| `PLE_FILE` | 選配的外部 PLE 檔案路徑，存在時附加 `--ple` |

> [!Note]
> **為什麼要用 `-ot per_layer_token_embd=CPU` 搭配 `--load-mode mmap --lazy-mode on`？**
>
> `Qwen4-35B-A3B` 帶有約 20 GiB 的 PLE（per-layer token embedding / n-gram 表）。將它留在 CPU 並透過 `mmap` 懶載入，才能把寶貴的 Metal GPU 記憶體留給 Routed Experts 與 64K Q8 KV Cache，讓 48 GB 機型裝得下整份 `Q6_K`。

### `Splash` 啟動腳本 `_model/start_qwen4_splash.sh`

> [!Important]
> **`_model/start_qwen4_splash.sh`：** 啟動 `splash serve`（預設埠 `8000`、64K context、DFlash2 推測解碼、PLE SSD 串流），並註冊相容的模型別名與檢查 BF16 視覺投影檔。

```mermaid
flowchart TD
    A["執行 ./_model/start_qwen4_splash.sh"] --> B["載入環境變數預設值 (QUANT=Q6_K, PORT=8000, ENABLE_VISION=0 等)"]
    B --> C{"_model/$QUANT/...-00001-of-00002.gguf 存在？"}
    C -->|否| C1["印出 ✘ 找不到模型主檔 與 download_model.sh 提示 (結束碼 1)"]
    C -->|是| D{"DRAFT_MODEL 目錄 (_model/DFlash2) 存在？"}
    D -->|否| D1["印出 ✘ 找不到 DFlash2 draft 目錄 與 download_draft.sh 提示 (結束碼 1)"]
    D -->|是| E["組裝參數：serve --model nokeepai/Qwen4-35B-A3B-Unbound-GGUF:$QUANT --model-dir _model/$QUANT --draft-model ... --served-model-name $MODEL_ALIAS"]
    E --> F{"MODEL_ALIAS != qwen4？"}
    F -->|是| F1["額外附加 --served-model-name qwen4"]
    F -->|否| G{"ENABLE_VISION == 1？"}
    F1 --> G
    G -->|否| H["附加 --language-only"]
    G -->|是| I{"MMPROJ_FILE (_model/mmproj-BF16.gguf) 存在？"}
    I -->|否| I1["印出 ✘ 找不到 BF16 投影機 與 VISION_ONLY=1 MMPROJ=BF16 補抓指令 (結束碼 1)"]
    I -->|是| J["附加 --mmproj $MMPROJ_FILE"]
    H --> K["exec splash ${ARGS[@]} 取代當前程序"]
    J --> K
```

| 參數 | 作用 |
|------|------|
| `QUANT` | 量化版本：`Q6_K`（預設）、`Q4_K_M`、`RCO-IQ3_S` |
| `PORT` | 監聽埠號（預設 `8000`） |
| `CTX_SIZE` | `--max-context` 最大上下文窗口（預設 `65536`） |
| `ENABLE_VISION` / `MMPROJ_FILE` | `0`（預設）傳入 `--language-only`；設 `1` 時載入 `MMPROJ_FILE`（預設 `_model/mmproj-BF16.gguf`） |
| `PLE_MEMORY` | `--ple-memory` PLE 表串流快取策略：`auto`（預設）、`off` 或如 `2G` |
| `DRAFT_MODEL` | `--draft-model` DFlash2 目錄路徑（預設 `_model/DFlash2`） |
| `MODEL_ALIAS` | `--served-model-name` 註冊的模型別名（預設 `qwen4-35b-a3b-unbound`，腳本還會自動多綁一個 `qwen4`） |

> [!Warning]
> **`Splash` 的視覺投影只收 `BF16`/`F16`/`F32`，且兩套引擎預設 `ENABLE_VISION` 不同**
>
> * 把 `llama-server` 用的 `mmproj-Q8_0.gguf` 餵給 `Splash` 會被拒絕啟動，必須使用 `mmproj-BF16.gguf`。
> * 未指定環境變數時，`start_qwen4_llama.sh` 預設 `ENABLE_VISION=1`，而 `start_qwen4_splash.sh` 預設 `ENABLE_VISION=0`。若要做「同開視覺」或「同關視覺」的嚴格對等測試，請在執行 `bench_compare.sh` 時明確指定 `ENABLE_VISION=1` 或 `ENABLE_VISION=0`。

### 伺服器停止腳本 `stop_local_server.sh`

> [!Important]
> **`stop_local_server.sh`：** 依 PID 檔與程序特徵安全終止背景的 `llama-server` 與 `splash`，最多等待 15 秒確認記憶體完全釋放，逾時才以 `kill -9` 強制清理。

```mermaid
flowchart TD
    A["執行 ./stop_local_server.sh [無參數 | --all | --llama | --splash]"] --> B{"解析旗標設定目標"}
    B -->|"未知參數"| B1["印出 ✘ 未知參數 (結束碼 1)"]
    B -->|"-h / --help"| B2["印出用法說明 (結束碼 0)"]
    B -->|"合法旗標"| C{"STOP_LLAMA == 1？"}
    C -->|是| D["若 llama-server.pid 存在：SIGTERM 該 PID 並輪詢最多 15s，未退則 kill -9，刪除 pid 檔"]
    D --> E["若 pgrep -x llama-server 仍有殘留：pkill -x 並輪詢最多 15s，未退則 pkill -9"]
    C -->|否| F{"STOP_SPLASH_PID == 1？"}
    E --> F
    F -->|是| G["若 splash.pid 存在：SIGTERM 該 PID 並輪詢最多 15s，未退則 kill -9，刪除 pid 檔"]
    F -->|否| H{"STOP_SPLASH_ALL == 1？"}
    G --> H
    H -->|是| I["pgrep -f 搜尋 splash launcher.py / server.server，逐一 SIGTERM + 15s 等待 / kill -9"]
    H -->|否| J["清理完成 (結束碼 0)"]
    I --> J
```

| 參數 | 作用 |
|------|------|
| （無參數） | 停止所有 `llama-server`，並僅停止記錄在 `splash.pid`（由本專案啟動）的 `splash` |
| `--all` | 停止所有 `llama-server` 以及系統上任何背景執行中的 `splash serve`（對比測試切換引擎時必用） |
| `--llama` | 僅停止 `llama-server`，保留 `splash` |
| `--splash` | 僅停止 `splash`（含 `splash.pid` 與全域 `splash serve`），保留 `llama-server` |

> [!Note]
> **為什麼無參數時不直接 `pkill` 系統上所有的 `splash`？**
>
> 使用者可能在日常把某個 `splash` 當成本地常駐服務；無參數時只殺 `splash.pid` 可避免誤殺外部工作，而在 `bench_engine.py --auto` 內則一律呼叫 `--all` 確保 GPU 記憶體百分之百淨空。

### 一鍵對比包裝腳本 `bench_compare.sh`

> [!Important]
> **`bench_compare.sh`：** 自動挑選 `.venv/bin/python` 或系統 `python3`，並以 `exec ... bench_engine.py --auto "$@"` 啟動安全循序對比。

```mermaid
flowchart TD
    A["執行 ./bench_compare.sh [任意參數...]"] --> B{".venv/bin/python 存在且可執行？"}
    B -->|是| C["選用 .venv/bin/python"]
    B -->|否| D["選用 command -v python3"]
    C --> E["exec $PYTHON_BIN bench_engine.py --auto \"$@\""]
    D --> E
```

| 參數 | 作用 |
|------|------|
| `"$@"`（所有命令列旗標） | 原封不動轉交給 `bench_engine.py --auto`（例如 `--long-prompt`、`--runs 5`、`--ports 8000`） |
| `QUANT` / `CTX_SIZE` / `ENABLE_VISION` | 環境變數會經由 `bench_engine.py` 的 `os.environ.copy()` 自動透傳給底層 `start_qwen4_*.sh` |

### 串流基準測試主程式 `bench_engine.py`

> [!Important]
> **`bench_engine.py`：** 負責引擎生命週期控制（`--auto` 模式與被動模式）與 OpenAI 相容 SSE 串流計時，計算 TTFT、decode tok/s 與長上下文 prefill tok/s 中位數並繪製對齊表格。

#### 引擎調度與健康檢查流程

```mermaid
flowchart TD
    A["執行 python3 bench_engine.py [參數]"] --> B{"--labels 數量與 --ports 一致？"}
    B -->|否| B1["sys.exit: ✘ --labels 數量需與 --ports 一致 (結束碼 1)"]
    B -->|是| C{"有加 --auto？"}
    C -->|是| D["逐埠迴圈：先 stop_spawned + stop_local_server.sh --all"]
    D --> E["start_engine：以 start_new_session=True 啟動對應腳本，輸出重導向 *.log 並寫入 *.pid"]
    E --> F["wait_health (預設最多 180s)：每 2 秒檢查 proc.poll() 與 /health + /ready"]
    F -->|"程序提前退出"| F1["印出 ✘ 伺服器程序提前結束 與 log 最後 20 行，跳過該埠"]
    F -->|"逾時或就緒"| G{"埠已就緒？"}
    G -->|否| G1["印出 ✘ <引擎> 未就緒，跳過，清理程序"]
    G -->|是| H["呼叫 run_benchmark_for_port 執行量測"]
    H --> I{"最後一埠且有加 --keep-running？"}
    I -->|否| I1["印出 ▶ 停止 <引擎> 並釋放記憶體，呼叫 stop_spawned + --all"]
    I -->|是| J["保留最後一個伺服器在背景執行"]
    I1 --> K["進入下一埠或結束迴圈"]
    J --> K
    C -->|否| L["被動模式：依序 wait_health (預設 60s，除非 --skip-health) 後量測已啟動的埠"]
    K --> M{"results 有任何成功數據？"}
    L --> M
    M -->|否| M1["sys.exit: ✘ 沒有任何引擎測試成功 (結束碼 1)"]
    M -->|是| N["print_table 計算中位數並輸出引擎效率對照表 (結束碼 0)"]
```

#### 單一引擎串流量測流程（`run_benchmark_for_port`）

```mermaid
flowchart TD
    A["進入 run_benchmark_for_port(port, label)"] --> B["若未指定 --model 則查詢 GET /v1/models 取得第一個模型 id (失敗退回 qwen4)"]
    B --> C["重複 --runs 次：POST /v1/chat/completions (四十行秋詩提示詞, stream=True, temperature=0, 關閉 thinking)"]
    C --> D["記錄送出時間 t_start、首個非空 delta 時間 t_first_token、結束時間 t_end 與 usage"]
    D --> E["計算單次 TTFT = t_first_token - t_start；decode_tps = completion_tokens / (t_end - t_first_token)"]
    E --> F{"有加 --long-prompt？"}
    F -->|否| G["回傳該埠測試結果"]
    F -->|是| H["組裝 120 句重複敘述 + 64 字元隨機英文字母 (~2.47k tokens) + 請只回答：收到。"]
    H --> I["串流請求 (max_tokens=16)，計算 prefill_tps = prompt_tokens / ttft"]
    I --> G
```

| 參數 | 作用 |
|------|------|
| `--auto` | 自動依序「停舊引擎 → 啟動目標引擎 → 測試 → 釋放記憶體」，等待逾時預設拉長為 `180` 秒 |
| `--ports PORT [PORT ...]` | 要測試的埠號清單（預設 `1234 8000`；`1234` 對應 `llama-server`，`8000` 對應 `splash`） |
| `--labels STR` | 以逗號分隔的自訂顯示名稱，數量須與 `--ports` 一致 |
| `--model ID` | 強制覆寫請求 payload 中的 `model` 名稱（預設自動查詢 `/v1/models`） |
| `--runs N` | 每個引擎的一般生成重複次數（預設 `3`，表格取中位數） |
| `--max-tokens N` | 一般生成測試的 `max_tokens` 上限（預設 `256`） |
| `--long-prompt` | 額外執行 1 次約 2.47k tokens 的隨機尾綴長上下文測試，量測冷快取 `prefill tok/s` |
| `--wait-timeout SEC` | 等待單一引擎 `/health`（與 `/ready`）就緒的秒數上限（預設被動 `60` 秒、`--auto` `180` 秒） |
| `--skip-health` | 被動模式下略過測試前的健康檢查，直接發送推論請求 |
| `--keep-running` | 搭配 `--auto` 時，測完最後一個引擎後不將其關閉，方便後續手動呼叫 API |

> [!Note]
> **為什麼請求要傳 `"chat_template_kwargs": {"reasoning_effort": "off", "enable_thinking": False}`？**
>
> 關閉思考鏈可確保兩套引擎都直接輸出正文、且都在 `max_tokens` 內穩定產出相同型態的文字；不過程式同時檢查 `delta.content` 與 `delta.reasoning_content`，即使換測強制開啟思考的模型也不會漏記首字時間（TTFT）。

> [!Warning]
> **`--auto` 模式下每次啟動會覆寫 `llama-server.log` 與 `splash.log`**
>
> `start_engine` 以 `"w"` 模式開啟專案根目錄的 `llama-server.log` 與 `splash.log`；若需保留前一輪引擎內部 log（如 draft acceptance rate），請在執行下一輪測試前先另存備份。

### 版控排除規則 `.gitignore`

> [!Important]
> **`.gitignore`：** 防止超過 50 GB 的模型權重、執行期日誌與 PID 檔被誤提交進 Git 版控。

| 類型 | 規則 | 目的 |
|------|------|------|
| 模型權重與暫存 | `*.gguf`, `*.gguf_file`, `*.safetensors`, `*.part` | 排除所有量化模型本體與下載中的半成品暫存檔 |
| 量化與 Draft 目錄 | `_model/Q6_K/`, `_model/Q4_K_M/`, `_model/RCO-IQ3_S/`, `_model/DFlash2/` | 排除下載落地的各檔位模型子目錄，僅保留 `_model/*.sh` 與 `_model/NOTICE` |
| Python 環境 | `.venv/`, `__pycache__/`, `*.pyc` | 排除選配的本地虛擬環境與位元組碼快取 |
| 執行期狀態與系統檔 | `*.log`, `*.pid`, `.DS_Store` | 排除 `llama-server.log`、`splash.log`、`*.pid` 與 macOS 目錄中繼檔 |


## 第一次導入

> [!Tip]
> **本章只需走一次**
>
> 先確認「[前置需求與安裝](#前置需求與安裝)」的硬體、macOS 26.4+ 與 Homebrew 都已就緒；完成本章後，日常重跑對比請直接看「[使用方式](#使用方式)」。

### 取得方式

本專案全由 Bash 與 Python 腳本組成，**下載即可用，不需編譯**；但必須先透過安裝與下載腳本備齊外部推論引擎與約 51 GB 的模型權重（模型權重內建 SHA-256 自動校驗）。

```bash=
# 1. 取得專案（若已在專案目錄內可略過；<repo-url> 請替換為實際儲存庫位址）
git clone <repo-url> 20261213_engineCompare
cd 20261213_engineCompare

# 2. 若專案是從瀏覽器下載壓縮檔解開，先解除 macOS 隔離標記
xattr -dr com.apple.quarantine . 2>/dev/null || true

# 3. 執行環境建置（自動安裝 llama.cpp / splash / python3 並設定 chmod +x）
./setup.sh

# 4A. 新環境：下載 Q6_K 主模型 + Q8_0/BF16 雙視覺投影檔 + DFlash2 draft（自動驗證 SHA-256）
./_model/download_all.sh

# 4B. （替代方案）若本機其他目錄已有載好的權重，改用符號連結免重抓 51 GB
# ln -s /path/to/existing/_model/Q6_K _model/Q6_K
# ln -s /path/to/existing/_model/DFlash2 _model/DFlash2
# ln -s /path/to/existing/_model/mmproj-Q8_0.gguf _model/mmproj-Q8_0.gguf
# ln -s /path/to/existing/_model/mmproj-BF16.gguf _model/mmproj-BF16.gguf
```

### 環境套件

基礎系統工具（`Homebrew`、`curl`）請先在「[前置需求與安裝](#前置需求與安裝)」確認；下表為 `setup.sh` 在執行機上安裝與使用的執行期套件（本專案無編譯機與第三方 `pip` 套件需求）：

| 套件 | 版本 | 用途 | 安裝指令 |
|------|------|------|----------|
| `llama.cpp` | 1.1.1 (build 12977+) | 必要（執行機）：提供 `llama-server` 推論服務 | `brew install llama.cpp` |
| `incoai/tap/splash` | 1.8.1+ | 必要（執行機）：提供 `splash` 推論服務（需 macOS 26.4+） | `brew tap incoai/tap && brew install incoai/tap/splash` |
| `python3` | 3.9+ | 必要（執行機）：以標準函式庫執行 `bench_engine.py` | `brew install python3` |

### 設定檔位置與影響範圍

> [!Important]
> **無 `~/.config` 外部設定檔：組態全由環境變數與專案目錄下的執行期檔案控制**
>
> 本套件不寫入使用者家目錄下的全域設定檔；所有模型路徑、量化檔位與執行狀態皆收斂在專案根目錄與 `_model/` 內，透過環境變數在執行當下覆寫。

```bash=
# 1. 檢查權重與授權檔是否已就位（預設 Q6_K 應看到 Q6_K/、DFlash2/、兩個 mmproj-*.gguf 與 NOTICE）
ls -lh _model/ _model/Q6_K/ _model/DFlash2/
```

| 設定檔 | 路徑 | 影響的功能 | 詳見 |
|------|------|------|------|
| 環境變數覆寫（無實體檔） | 執行指令前綴（`QUANT`、`CTX_SIZE`、`ENABLE_VISION`、`PORT` 等） | 同時控制下載檔位與兩套引擎啟動時的上下文長度、埠號及視覺投影開關 | [腳本與設定](#腳本與設定) |
| `llama-server.pid` / `splash.pid` | `<專案根目錄>/llama-server.pid`、`<專案根目錄>/splash.pid` | 執行期自動產生，記錄背景引擎 PID 供 `stop_local_server.sh` 與 `--auto` 安全回收記憶體 | [腳本與設定](#腳本與設定) |
| `llama-server.log` / `splash.log` | `<專案根目錄>/llama-server.log`、`<專案根目錄>/splash.log` | 執行期自動產生，記錄引擎載入耗時、VRAM/SSD 分佈、warmup 與錯誤訊息 | [腳本與設定](#腳本與設定) |
| `.gitignore` | `<專案根目錄>/.gitignore` | 控制 Git 忽略權重、log 與 pid 檔 | [腳本與設定](#腳本與設定) |


## 使用方式

> [!Warning]
> **48 GB 機型跑 `Q6_K` 時嚴禁同時啟動兩套引擎**
>
> 手動測試或切換引擎前，務必先執行 `./stop_local_server.sh --all`；日常對比請一律使用會自動清場的 `./bench_compare.sh`。

### 標準一鍵循序對比（含長上下文 Prefill）

```bash=
# 1. 預設組態對比（llama-server 開視覺 Q8_0；Splash 預設純文字）
./bench_compare.sh --long-prompt

# 2. 兩邊「同開視覺」嚴格對等比較（llama-server 掛 Q8_0；Splash 掛 BF16）
ENABLE_VISION=1 ./bench_compare.sh --long-prompt

# 3. 兩邊「同關視覺」純文字嚴格對等比較
ENABLE_VISION=0 ./bench_compare.sh --long-prompt
```

### 切換量化檔位或自訂抽樣數

```bash=
# 1. 若尚未下載 Q4_K_M，先下載該檔位主模型（DFlash2 與 mmproj 可直接共用）
QUANT=Q4_K_M ./_model/download_model.sh

# 2. 以 Q4_K_M 執行 5 次重複抽樣、每次生成 512 tokens
QUANT=Q4_K_M ./bench_compare.sh --runs 5 --max-tokens 512 --long-prompt
```

### 只測單一引擎或測完保留服務常駐

```bash=
# 1. 只自動啟停並測試 Splash（埠 8000），測完保留在背景供其他工具呼叫
./bench_compare.sh --long-prompt --ports 8000 --keep-running

# 2. 對已經在背景常駐的伺服器重跑測試（不重啟引擎）
python3 bench_engine.py --ports 8000 --long-prompt

# 3. 使用完畢後手動釋放所有背景推論引擎記憶體
./stop_local_server.sh --all
```

### 單獨補齊視覺投影檔

```bash=
# 在已有主模型、但缺少 Splash 用的 mmproj-BF16.gguf 時，略過 50 GB 主模型直接補抓
./_model/download_model.sh --vision-only
```


## 故障排除

### 驗證指令

```bash=
# 1) 檢查背景是否有殘留引擎吃掉統一記憶體
pgrep -fl "llama-server|splash" || echo "無殘留引擎程序"
# → 測試未執行時應印出「無殘留引擎程序」

# 2) 檢查預設 Q6_K 權重、雙 mmproj 與 DFlash2 是否齊全
ls -lh _model/Q6_K/*.gguf _model/mmproj-*.gguf _model/DFlash2/model.safetensors
# → 應列出 2 個 Q6_K 分割檔、mmproj-Q8_0.gguf、mmproj-BF16.gguf 與 model.safetensors

# 3) 查看最近一次啟動失敗或異常的引擎內部 log 尾段
tail -n 30 llama-server.log splash.log
# → 無 error / Insufficient Memory / 找不到模型主檔 字樣
```

### 常見問題

| 問題 | 原因 | 解決方案 |
|------|------|----------|
| 執行 `./bench_compare.sh` 立刻顯示 `✘ 埠 1234/8000 伺服器程序提前結束（exit code 1）` 並印出 `✘ 找不到模型主檔` | 尚未下載模型權重，或切換了 `QUANT` 但未下載對應檔位 | 執行 `./_model/download_all.sh`（或指定 `QUANT=<檔位> ./_model/download_model.sh`），或以 `ln -s` 連結本機既有權重 |
| `llama-server.log` 出現 `Insufficient Memory (00000008:kIOGPUCommandBufferCallbackErrorOutOfMemory)` | 48 GB 機型同時常駐了 `Splash` 與 `llama-server`，統一記憶體不足 | 先執行 `./stop_local_server.sh --all` 清空背景程序，改用 `./bench_compare.sh` 循序測試，或換用 `QUANT=Q4_K_M` |
| `ENABLE_VISION=1` 啟動 `Splash` 時提前結束，顯示 `✘ 找不到 BF16 投影機` 或拒絕載入 `mmproj` | `Splash` 1.8.1 的 `--mmproj` 僅接受 `BF16`/`F16`/`F32`，不接受 `Q8_0`，且本地尚未下載 `mmproj-BF16.gguf` | 執行 `./_model/download_model.sh --vision-only`（或加 `MMPROJ=BF16`）補齊 861 MiB 的 `_model/mmproj-BF16.gguf` |
| 手動打 `Splash` API 回傳 HTTP 404 `Error · model_not_found` | `Splash` 前端嚴格比對請求中的 `model` 欄位，未透過啟動腳本註冊別名或送了未註冊名稱 | 透過 `./_model/start_qwen4_splash.sh` 啟動（已註冊 `qwen4-35b-a3b-unbound` 與 `qwen4`），或先查 `GET /v1/models` |
| `Splash` 啟動後前 20–40 秒連不上埠 `8000` | `Splash` 會先載入權重並跑完 15 步 warmup 後才綁定監聽埠，屬正常啟動流程 | 使用 `--auto`（預設等待 `180` 秒）；若在冷碟首次啟動仍逾時，可加 `--wait-timeout 300` |
| 直接執行 `python3 bench_engine.py` 顯示 `✘ splash 未就緒，跳過` | 不加 `--auto` 時 `bench_engine.py` 為被動模式，只測已啟動的伺服器，不會自己開引擎 | 改跑 `./bench_compare.sh`（即 `bench_engine.py --auto`），或先手動在背景執行 `./_model/start_qwen4_splash.sh` |


## 參考資源

* `Qwen4-35B-A3B-Unbound` 模型與授權說明（Apache 2.0 by nokeep）：https://nokeep.ai/labs/models/qwen4-unbound/
* `Qwen4-35B-A3B-Unbound-GGUF` 權重儲存庫：https://huggingface.co/nokeepai/Qwen4-35B-A3B-Unbound-GGUF
* `Qwen4-35B-A3B-DFlash2` Draft 儲存庫：https://huggingface.co/incoai/Qwen4-35B-A3B-DFlash2
* `llama.cpp` 官方儲存庫：https://github.com/ggml-org/llama.cpp
* 完整踩坑修補與三輪實測原始輸出紀錄：見 repo 內 `note.txt`

###### tags: `LLM` `Benchmark` `AppleSilicon` `llama-cpp` `Splash` `Playbook`
