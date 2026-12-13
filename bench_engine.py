#!/usr/bin/env python3
"""比較本地推理引擎效率：串流計時測 TTFT / prefill / decode tokens/s。

用法：
  python3 bench_engine.py                          # 測已啟動的 1234(llama) 與 8000(splash)
  python3 bench_engine.py --auto --long-prompt     # 自動依序啟停 llama-server 與 splash 並產出對照表
  python3 bench_engine.py --ports 1234 8000        # 自訂埠
  python3 bench_engine.py --runs 5                 # 每引擎跑幾次取中位數
  python3 bench_engine.py --max-tokens 512         # 產生長度
  python3 bench_engine.py --long-prompt            # 加測長上下文 prefill

注意：48GB 機型跑 Q6_K 時，llama-server 與 splash 不可同時載入（會 Metal OOM）。
欲一次比較兩者，請加 --auto 或執行 ./bench_compare.sh。
"""

import argparse
import json
import os
import random
import signal
import statistics
import string
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
STOP_SCRIPT = PROJECT_DIR / "stop_local_server.sh"
LLAMA_START_SCRIPT = PROJECT_DIR / "_model" / "start_qwen4_llama.sh"
SPLASH_START_SCRIPT = PROJECT_DIR / "_model" / "start_qwen4_splash.sh"

DEFAULT_PORTS = [1234, 8000]
DEFAULT_LABELS = {1234: "llama-server", 8000: "splash"}

PROMPTS = {
    "短": "用一句話介紹自己。",
    "中": "用 300 字介紹 Apple Silicon 的統一記憶體架構。",
    "長": "寫一首關於秋天的四十行長詩，每行不少於十字。",
}


def display_width(text):
    """計算終端顯示寬度（CJK 全形字計 2 欄）。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def pad_right(text, width):
    return text + " " * max(0, width - display_width(text))


def http_json(url, payload=None, timeout=600):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def is_port_ready(port):
    """檢查本地伺服器是否已就緒：/health 必須 200；若提供 /ready 則亦須 200。"""
    health_url = f"http://127.0.0.1:{port}/health"
    try:
        with urllib.request.urlopen(health_url, timeout=3) as r:
            if r.status != 200:
                return False
    except Exception:
        return False

    ready_url = f"http://127.0.0.1:{port}/ready"
    try:
        with urllib.request.urlopen(ready_url, timeout=3) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        # llama-server 無 /ready 端點（404/405/501），此時以 /health 200 為準
        return e.code in (404, 405, 501)
    except Exception:
        return False


def wait_health(port, timeout=60, proc=None, log_path=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc is not None and proc.poll() is not None:
            print(f"✘ 埠 {port} 伺服器程序提前結束（exit code {proc.returncode}）", file=sys.stderr)
            if log_path and log_path.exists():
                lines = log_path.read_text(errors="replace").splitlines()[-20:]
                if lines:
                    print(f"--- {log_path.name} 最後 {len(lines)} 行 ---", file=sys.stderr)
                    print("\n".join(lines), file=sys.stderr)
            return False
        if is_port_ready(port):
            return True
        time.sleep(2)
    return False


def detect_model(port, fallback="qwen4"):
    """從 /v1/models 自動取得該埠伺服器實際載入的模型 ID。"""
    url = f"http://127.0.0.1:{port}/v1/models"
    try:
        obj = http_json(url, timeout=5)
        data = obj.get("data") or []
        for item in data:
            if isinstance(item, dict) and item.get("id"):
                return item["id"]
    except Exception:
        pass
    return fallback


def resolve_engine_spec(port, label):
    """對照埠號與標籤所屬的啟動腳本、日誌與 PID 檔。"""
    low = label.lower()
    if port == 1234 or "llama" in low:
        return {
            "kind": "llama",
            "script": LLAMA_START_SCRIPT,
            "log": PROJECT_DIR / "llama-server.log",
            "pid_file": PROJECT_DIR / "llama-server.pid",
        }
    if port == 8000 or "splash" in low:
        return {
            "kind": "splash",
            "script": SPLASH_START_SCRIPT,
            "log": PROJECT_DIR / "splash.log",
            "pid_file": PROJECT_DIR / "splash.pid",
        }
    return None


def stop_all_servers():
    """呼叫 stop_local_server.sh --all 確保所有本地推理引擎釋放 GPU 記憶體。"""
    if STOP_SCRIPT.exists():
        subprocess.run([str(STOP_SCRIPT), "--all"], check=False)


def start_engine(port, label):
    """在背景啟動對應引擎，回傳 (Popen, spec)。"""
    spec = resolve_engine_spec(port, label)
    if spec is None:
        raise RuntimeError(f"無法判斷埠 {port} ({label}) 對應的啟動腳本")
    if not spec["script"].is_file():
        raise RuntimeError(f"找不到啟動腳本：{spec['script']}")

    env = os.environ.copy()
    env["PORT"] = str(port)
    log_file = open(spec["log"], "w", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            [str(spec["script"])],
            cwd=str(PROJECT_DIR),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    finally:
        log_file.close()

    spec["pid_file"].write_text(f"{proc.pid}\n", encoding="utf-8")
    return proc, spec


def stop_spawned(proc, spec):
    """安全停止由腳本啟動的單一引擎程序並清理 PID 檔。"""
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=20)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
    if spec is not None and spec["pid_file"].exists():
        try:
            spec["pid_file"].unlink()
        except OSError:
            pass


def stream_chat(port, prompt, max_tokens, model, temperature=0):
    """串流一次 chat completion，回傳計時與 token 統計。"""
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"reasoning_effort": "off", "enable_thinking": False},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
    )
    t_start = time.perf_counter()
    t_first_token = None
    n_chunks = 0
    usage = None
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            choices = obj.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                if delta.get("content") or delta.get("reasoning_content"):
                    if t_first_token is None:
                        t_first_token = time.perf_counter()
                    n_chunks += 1
    t_end = time.perf_counter()
    if t_first_token is None:
        raise RuntimeError("串流回應沒有任何內容")
    comp_tokens = (usage or {}).get("completion_tokens") or n_chunks
    prompt_tokens = (usage or {}).get("prompt_tokens")
    return {
        "ttft": t_first_token - t_start,
        "total": t_end - t_start,
        "decode_span": t_end - t_first_token,
        "completion_tokens": comp_tokens,
        "prompt_tokens": prompt_tokens,
        "decode_tps": comp_tokens / max(t_end - t_first_token, 1e-9),
    }


def nonstream_chat(port, prompt, max_tokens, model):
    """非串流一次，盡量取 server 回報的 timings（llama-server 與 splash 皆有）。"""
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0,
        "chat_template_kwargs": {"reasoning_effort": "off", "enable_thinking": False},
    }
    t0 = time.perf_counter()
    obj = http_json(url, payload)
    wall = time.perf_counter() - t0
    out = {"wall": wall, "timings": None}
    if isinstance(obj, dict):
        out["timings"] = obj.get("timings")
    return out


def fmt(v, spec=".1f"):
    return "—" if v is None else format(v, spec)


def run_benchmark_for_port(port, lab, args):
    """針對單一就緒埠執行一般與長上下文基準測試。"""
    model_id = args.model or detect_model(port)
    print(f"\n▶ 測試 {lab}（埠 {port}，模型 {model_id}，{args.runs} 次）", flush=True)
    runs = []
    for i in range(args.runs):
        try:
            r = stream_chat(port, PROMPTS["長"], args.max_tokens, model=model_id)
            runs.append(r)
            print(
                f"  [{i+1}/{args.runs}] TTFT {r['ttft']*1000:.0f}ms · "
                f"decode {r['decode_tps']:.1f} tok/s · "
                f"{r['completion_tokens']} tokens",
                flush=True,
            )
        except Exception as e:
            print(f"  [{i+1}/{args.runs}] 失敗：{e}", file=sys.stderr)

    out = {}
    if runs:
        out[lab] = runs

    if args.long_prompt:
        filler = (
            "統一記憶體是 Apple Silicon 的核心設計，CPU 與 GPU 共享同一塊 DRAM。" * 120
            + f"{''.join(random.choices(string.ascii_letters, k=64))}\n"
        )
        try:
            r = stream_chat(port, filler + "請只回答：收到。", 16, model=model_id)
            prefill_tps = (r["prompt_tokens"] or 0) / max(r["ttft"], 1e-9)
            out[lab + " (長上下文)"] = [
                {
                    "ttft": r["ttft"],
                    "total": r["total"],
                    "decode_span": r["decode_span"],
                    "completion_tokens": r["completion_tokens"],
                    "prompt_tokens": r["prompt_tokens"],
                    "decode_tps": r["decode_tps"],
                    "prefill_tps": prefill_tps,
                }
            ]
            print(
                f"  [長上下文] prefill {prefill_tps:.0f} tok/s "
                f"({r['prompt_tokens']} tokens, TTFT {r['ttft']*1000:.0f}ms)",
                flush=True,
            )
        except Exception as e:
            print(f"  [長上下文] 失敗：{e}", file=sys.stderr)
    return out


def print_table(results):
    print("\n" + "=" * 82)
    print("引擎效率對照表")
    print("=" * 82)
    header = (
        f"{pad_right('引擎', 24)}{'樣本':>4}{'TTFT(ms)':>10}"
        f"{'decode(tok/s)':>15}{'總耗時(s)':>11}{'產量(tok)':>10}"
    )
    print(header)
    print("-" * 82)
    for lab, runs in results.items():
        n = len(runs)
        ttft = statistics.median(r["ttft"] for r in runs) * 1000
        toks = statistics.median(r["completion_tokens"] for r in runs)
        is_long = "長上下文" in lab
        dtps = None if (is_long and toks < 16) else statistics.median(r["decode_tps"] for r in runs)
        total = None if (is_long and toks < 16) else statistics.median(r["total"] for r in runs)
        print(
            f"{pad_right(lab, 24)}{n:>4}{fmt(ttft):>10}"
            f"{fmt(dtps):>15}{fmt(total):>11}{fmt(toks, '.0f'):>10}"
        )
    for lab, runs in results.items():
        if "prefill_tps" in runs[0]:
            pt = statistics.median(r["prefill_tps"] for r in runs)
            print(f"{pad_right(lab, 24)}{'—':>4}{'':>10}{'':>15}{'':>11}  prefill {fmt(pt, '.0f')} tok/s")
    print("=" * 82)
    print("註：數值為中位數；樣本數建議 ≥3。兩引擎勿同時載入以排除記憶體干擾。")
    print("長上下文列的 prefill 已用隨機 filler 避開 prompt 快取；產量 <16 tok 時")
    print("decode/總耗時無統計意義，顯示為 —。第一次 TTFT 含 cold start，非中位數。")


def main():
    ap = argparse.ArgumentParser(description="本地推理引擎效率比較")
    ap.add_argument("--ports", type=int, nargs="+", default=DEFAULT_PORTS)
    ap.add_argument("--labels", type=str, default=None, help="逗號分隔，對應 --ports 順序")
    ap.add_argument("--model", type=str, default=None, help="覆寫請求中的 model 名稱（預設自動讀取 /v1/models）")
    ap.add_argument("--runs", type=int, default=3, help="每引擎重複次數")
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--long-prompt", action="store_true", help="額外測一次長上下文 prefill（約 2k tokens）")
    ap.add_argument("--skip-health", action="store_true")
    ap.add_argument("--wait-timeout", type=int, default=None, help="等待單一引擎就緒秒數（預設被動 60s / --auto 180s）")
    ap.add_argument("--auto", action="store_true", help="自動依序停用舊引擎 -> 啟動目標引擎 -> 測試 -> 釋放記憶體，避免同時載入 OOM")
    ap.add_argument("--keep-running", action="store_true", help="搭配 --auto 時保留最後一個啟動的伺服器不關閉")
    args = ap.parse_args()

    labels = (
        args.labels.split(",")
        if args.labels
        else [DEFAULT_LABELS.get(p, f"port{p}") for p in args.ports]
    )
    if len(labels) != len(args.ports):
        sys.exit("✘ --labels 數量需與 --ports 一致")

    wait_timeout = args.wait_timeout if args.wait_timeout is not None else (180 if args.auto else 60)
    results = {}

    if args.auto:
        spawned_proc = None
        spawned_spec = None
        try:
            for idx, (p, lab) in enumerate(zip(args.ports, labels)):
                print(f"\n▶ [自動模式] 釋放先前引擎記憶體，準備測試 {lab} (埠 {p})...", flush=True)
                stop_spawned(spawned_proc, spawned_spec)
                spawned_proc = None
                spawned_spec = None
                stop_all_servers()

                try:
                    spawned_proc, spawned_spec = start_engine(p, lab)
                except Exception as e:
                    print(f"✘ 無法啟動 {lab}：{e}", file=sys.stderr)
                    continue

                print(f"▶ 等待 {lab} (埠 {p}，log：{spawned_spec['log'].name}) 就緒（最多 {wait_timeout}s）...", flush=True)
                if not wait_health(p, timeout=wait_timeout, proc=spawned_proc, log_path=spawned_spec["log"]):
                    print(f"✘ {lab} 未就緒，跳過", file=sys.stderr)
                    stop_spawned(spawned_proc, spawned_spec)
                    spawned_proc = None
                    spawned_spec = None
                    continue

                results.update(run_benchmark_for_port(p, lab, args))

                is_last = idx == len(args.ports) - 1
                if not (is_last and args.keep_running):
                    print(f"▶ 停止 {lab} 並釋放記憶體...", flush=True)
                    stop_spawned(spawned_proc, spawned_spec)
                    spawned_proc = None
                    spawned_spec = None
                    stop_all_servers()
        except KeyboardInterrupt:
            print("\n⚠ 使用者中斷，正在清理背景伺服器...", file=sys.stderr)
            stop_spawned(spawned_proc, spawned_spec)
            stop_all_servers()
            sys.exit(130)
        finally:
            if not args.keep_running:
                stop_spawned(spawned_proc, spawned_spec)
    else:
        ready = set()
        if not args.skip_health:
            for p, lab in zip(args.ports, labels):
                print(f"▶ 等待 {lab} (埠 {p}) 就緒...", flush=True)
                if wait_health(p, timeout=wait_timeout):
                    ready.add(p)
                else:
                    hint = ""
                    spec = resolve_engine_spec(p, lab)
                    if spec is not None:
                        rel_script = spec["script"].relative_to(PROJECT_DIR)
                        hint = f"（請先執行 ./{rel_script}，或改用 --auto / ./bench_compare.sh）"
                    print(f"✘ {lab} 未就緒，跳過{hint}", file=sys.stderr)

        for p, lab in zip(args.ports, labels):
            if not args.skip_health and p not in ready:
                continue
            results.update(run_benchmark_for_port(p, lab, args))

    if not results:
        sys.exit("✘ 沒有任何引擎測試成功")

    print_table(results)


if __name__ == "__main__":
    main()
