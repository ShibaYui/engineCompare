# engineCompare

在 Apple Silicon Mac 上，自動循序啟停 `llama-server`（1207 MTP 推測解碼）與 `Splash`（DFlash2 推測解碼）並量測 `Qwen4-35B-A3B-Unbound` 的首字延遲（TTFT）、長上下文 prefill 與 decode 吞吐量，解決 48 GB 統一記憶體同時載入雙引擎會觸發 Metal OOM 的對比測試工具。

本文件對應版本 `2026-12-14`（實測工具鏈：`llama-server` `version: 1.1.1 (build 12977, commit 1579b0254)`、`Splash 1.8.1`）。完整操作手冊、流程圖與故障排除見 [playbook.md](playbook.md)。

## 白話版：這是什麼、怎麼用

這套工具就像在同一條賽道上，讓兩位賽車手（`llama-server` 與 `Splash`）輪流開同一台大引擎跑車（`Qwen4-35B-A3B-Unbound` 模型），並拿碼錶幫他們計時。因為跑車太耗電腦記憶體，兩位車手同時發動會直接當機，所以工具會自動安排「第一位跑完熄火、清場後再換第二位上場」。

它做的幾件事：

1. **準備環境與模型**：自動安裝兩套推論程式，並下載約 51 GB 的模型檔與圖片讀取配件，斷線也能接著抓並自動檢查檔案有沒有壞。
2. **輪流開關防當機**：先關掉舊程式清出記憶體，再單獨啟動其中一套引擎，測完立刻關閉，避免記憶體爆滿。
3. **碼錶計時算成績**：連測數次「第一個字多快跳出來」、「每秒吐幾個字」與「一次讀長文章的速度」，最後印出中位數成績單。

裝好以後（見下面的安裝與快速上手），每次一句：

```bash
./bench_compare.sh --long-prompt
```

跑完會在畫面上看到「引擎效率對照表」，列出兩邊的反應時間與吐字速度。想自己查單一項目或調次數：

```bash
./bench_compare.sh --long-prompt --ports 8000       # 只測 Splash 這套引擎
./bench_compare.sh --runs 5 --max-tokens 512        # 每套連測 5 次、每次生成 512 個詞
QUANT=Q4_K_M ./bench_compare.sh --long-prompt       # 改測較省記憶體的 Q4_K_M 版本
```

它不做的事：不評分回答內容好不好、不提供聊天網頁介面，也不會在測完後把引擎留在背景耗電（除非另外加 `--keep-running`）。要先有的東西：一台 Apple Silicon Mac（建議 48 GB 以上記憶體，系統 macOS 26.4 以上）、Homebrew，以及約 60 GB 可用硬碟空間。

## 支援平台與下載

從 [GitHub repo](https://github.com/ShibaYui/engineCompare) 取得整個專案目錄（`git clone git@github.com:ShibaYui/engineCompare.git` 或下載壓縮包），本套件全為 Bash 與 Python 3 標準函式庫腳本，下載即可用，不需編譯。

| 平台 | 檔名 |
|------|------|
| Apple Silicon Mac（macOS 26.4+） | 整個專案目錄（主要入口：`setup.sh`、`_model/download_all.sh`、`bench_compare.sh`） |

目標機器需先具備 `brew`（Homebrew）與 `curl` 在 `PATH` 上，並預留約 55–60 GB 磁碟空間；`llama-server`、`splash` 與 `python3` 會由 `setup.sh` 自動安裝。

## 校驗

套件本身為純文字腳本；下載的 GGUF 主模型與視覺投影檔已在 [_model/download_model.sh](_model/download_model.sh) 內建 SHA-256 白名單並於下載前後自動執行 `shasum -a 256` 核對，亦可手動重跑校驗：

```bash
# macOS：對既有模型與 mmproj 重新核對 SHA-256（已通過者不會重新下載）
./_model/download_model.sh

# 確認 Splash 用的 DFlash2 draft 檔案齊全
ls -lh _model/DFlash2/config.json _model/DFlash2/model.safetensors
```

> [!Warning]
> **macOS 會隔離瀏覽器下載的壓縮包腳本**
>
> 若以瀏覽器下載 ZIP 解壓，執行前請先在專案目錄解除隔離標記：`xattr -dr com.apple.quarantine .`。請只對來源確認無誤的專案目錄執行。

## 安裝

```bash
# 1. 安裝 llama.cpp、incoai/tap/splash、python3 並補齊腳本執行權限
./setup.sh

# 2. 確認三個執行期工具皆已裝妥並印出版本
python3 --version && llama-server --version | head -n 1 && splash --version
```

## 快速上手

```bash
# 1. 下載預設 Q6_K 主模型、Q8_0/BF16 雙視覺投影檔與 DFlash2 draft（約 51 GB，支援續傳）
./_model/download_all.sh

# 2. 自動依序啟停兩套引擎、加測長上下文 prefill 並輸出中位數對照表
./bench_compare.sh --long-prompt

# 3. （選配）記憶體低於 48 GB 時，改抓並測試 Q4_K_M 檔位
QUANT=Q4_K_M ./_model/download_all.sh && QUANT=Q4_K_M ./bench_compare.sh --long-prompt
```

> [!Warning]
> **48 GB 機型跑 `Q6_K` 時請勿同時啟動兩套引擎**
>
> `llama-server` 與 `splash` 各需約 27–33 GiB 統一記憶體，同時載入會觸發 Metal OOM。手動切換引擎前請先執行 `./stop_local_server.sh --all`。

完整進階旗標（如 `ENABLE_VISION=1` 同開視覺對比、`--keep-running`）與三輪實測數據見 [playbook.md](playbook.md)。

## 畫面

兩張圖依 `bench_compare.sh`（`bench_engine.py`）的實際版面與實測訊息重繪，是示意圖不是截圖；版面或訊息改了執行 `python3 docs/images/build_screens.py` 重新產生。

![bench_compare.sh 自動依序釋放記憶體、啟動 llama-server 與 splash 並逐輪印出 TTFT、decode 與長上下文 prefill 速度](docs/images/bench-progress.png)

![測試完成後輸出的中位數引擎效率對照表，並列兩套引擎的 TTFT、decode tok/s、總耗時與長上下文 prefill tok/s](docs/images/bench-summary.png)

## 設定檔

本套件不讀寫 `~/.config` 全域設定檔；執行期僅在專案目錄內讀寫模型目錄、PID 與日誌檔，組態皆透過環境變數（`QUANT`、`CTX_SIZE`、`ENABLE_VISION`、`PORT`）覆寫。

| 設定檔 | 路徑 | 用途 |
|------|------|------|
| 權重與 Draft 目錄 | `_model/Q6_K/`（或指定 `QUANT` 子目錄）、`_model/DFlash2/`、`_model/mmproj-*.gguf` | 由 `./_model/download_all.sh` 產生（或以 `ln -s` 連結既有權重），供兩套引擎載入 |
| `llama-server.pid` / `splash.pid` | `./llama-server.pid`、`./splash.pid` | `--auto` 執行期自動寫入背景引擎 PID，供 `stop_local_server.sh` 回收記憶體 |
| `llama-server.log` / `splash.log` | `./llama-server.log`、`./splash.log` | `--auto` 每次啟動時自動覆寫，記錄載入耗時、warmup 與錯誤輸出 |

各環境變數預設值與完整對照表見 [playbook.md](playbook.md)。

## 結束碼

下表涵蓋 `bench_compare.sh`（`bench_engine.py`）、`setup.sh`、`stop_local_server.sh` 與 `_model/*.sh` 的所有結束碼：

| 代碼 | 意義 | 常見原因 |
|------|------|------|
| 0 | 正常結束 | 測試完成並印出對照表、環境安裝／下載校驗完成，或傳入 `-h` / `--help` |
| 1 | 執行或檢查失敗 | 非 Apple Silicon、缺 `brew`/`curl`、缺模型或 draft 檔、SHA-256 校驗不符、`--labels` 與 `--ports` 數量不符、Shell 腳本收到未知旗標，或兩套引擎皆未就緒 |
| 2 | Python CLI 參數錯誤 | 傳給 `bench_compare.sh` / `bench_engine.py` 未定義的旗標或型別錯誤（`argparse` 預設） |
| 130 | 使用者中斷 | 測試途中按下 `Ctrl+C`（程式會先自動清理背景伺服器與釋放記憶體再退出） |

## 版本紀錄

- `2026-12-14`：首版復現套件。支援 `bench_compare.sh` 自動循序啟停防 OOM、`/v1/models` 自動偵測、補齊 `Splash` 視覺用 `mmproj-BF16.gguf` 與 `--vision-only` 下載模式。
- 本套件無獨立 `-version` 旗標，工具鏈版本由 `./setup.sh` 第四步（或 `llama-server --version`、`splash --version`）印出；完整修補紀錄見 [note.txt](note.txt) 與 [playbook.md](playbook.md)。

## 授權

- 專案腳本與文件：MIT License，版權所有 2026 Yu1，全文見 [LICENSE](LICENSE)。
- 模型權重歸屬：測試下載之 `Qwen4-35B-A3B-Unbound by nokeep`（https://nokeep.ai）採用 Apache License 2.0，轉散佈或提供服務時須保留歸屬聲明，全文見 [_model/NOTICE](_model/NOTICE)。

## 回報問題

到 [GitHub Issues](https://github.com/ShibaYui/engineCompare/issues) 回報。回報時請附上：`sw_vers -productVersion` 與硬體記憶體容量、`llama-server --version` 與 `splash --version` 的輸出、執行的完整指令，以及 `llama-server.log` / `splash.log` 最後 30 行錯誤訊息。
