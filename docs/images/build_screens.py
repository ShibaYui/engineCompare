#!/usr/bin/env python3
"""產生 README.md「畫面」章節的終端機示意圖（2x PNG，< 300 KB）。

依 bench_engine.py 的實際輸出格式與實測數據重繪，帳號與路徑使用通用值（you@mac, ~/engineCompare）。
用法：
  python3 docs/images/build_screens.py
"""

import html
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]

HTML_TEMPLATE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: #0f141b;
    font-family: "SF Mono", "Menlo", "Monaco", "PingFang TC", "Heiti TC", monospace;
    font-variant-east-asian: full-width;
    -webkit-font-smoothing: antialiased;
  }}
  .frame {{
    width: 100%;
    height: 100%;
    padding: 16px;
    background: #141a22;
    display: flex;
    flex-direction: column;
  }}
  .window {{
    flex: 1;
    background: #0b0f14;
    border: 1px solid #2a3441;
    border-radius: 10px;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}
  .titlebar {{
    height: 32px;
    background: #161c24;
    border-bottom: 1px solid #242d39;
    display: flex;
    align-items: center;
    padding: 0 14px;
    position: relative;
  }}
  .dots {{ display: flex; gap: 7px; }}
  .dot {{ width: 11px; height: 11px; border-radius: 50%; }}
  .dot.r {{ background: #ff5f56; }}
  .dot.y {{ background: #ffbd2e; }}
  .dot.g {{ background: #27c93f; }}
  .title {{
    position: absolute;
    left: 0; right: 0;
    text-align: center;
    color: #8b96a5;
    font-size: 12px;
    letter-spacing: 0.2px;
  }}
  pre {{
    flex: 1;
    padding: 16px 20px;
    color: #d7dee7;
    font-size: 13px;
    line-height: 1.52;
    white-space: pre;
  }}
  .prompt {{ color: #58d68d; font-weight: 600; }}
  .cmd    {{ color: #ffffff; font-weight: 600; }}
  .step   {{ color: #5dade2; }}
  .ok     {{ color: #58d68d; }}
  .hi     {{ color: #f7dc6f; font-weight: 600; }}
  .dim    {{ color: #7f8c9a; }}
  .rule   {{ color: #4a596a; }}
  table.bench {{
    border-collapse: collapse;
    font-size: 13px;
    line-height: 1.5;
    width: 676px;
    margin: 2px 0;
  }}
  table.bench th {{
    color: #7f8c9a;
    font-weight: normal;
    text-align: right;
    padding: 3px 10px;
    border-bottom: 1px dashed #3e4c5c;
  }}
  table.bench th:first-child, table.bench td:first-child {{
    text-align: left;
    padding-left: 0;
  }}
  table.bench td {{
    text-align: right;
    padding: 3px 10px;
  }}
</style>
</head>
<body>
  <div class="frame">
    <div class="window">
      <div class="titlebar">
        <div class="dots"><span class="dot r"></span><span class="dot y"></span><span class="dot g"></span></div>
        <div class="title">{title}</div>
      </div>
      <pre>{body}</pre>
    </div>
  </div>
</body>
</html>
"""

SCREENS = [
    {
        "filename": "bench-progress.png",
        "width": 840,
        "height": 486,
        "title": "you@mac: ~/engineCompare — bench_compare.sh 循序啟停與量測過程",
        "lines": [
            ('<span class="prompt">you@mac</span> <span class="dim">~/engineCompare $</span> '
             '<span class="cmd">ENABLE_VISION=1 ./bench_compare.sh --long-prompt</span>'),
            "",
            '<span class="step">▶ [自動模式] 釋放先前引擎記憶體，準備測試 llama-server (埠 1234)...</span>',
            '<span class="step">▶ 等待 llama-server (埠 1234，log：llama-server.log) 就緒（最多 180s）...</span>',
            "",
            '<span class="ok">▶ 測試 llama-server（埠 1234，模型 qwen4-35b-a3b-unbound，3 次）</span>',
            '  [1/3] TTFT 308ms · decode <span class="hi">45.2 tok/s</span> · 256 tokens',
            '  [2/3] TTFT 50ms · decode <span class="hi">45.9 tok/s</span> · 256 tokens',
            '  [3/3] TTFT 38ms · decode <span class="hi">45.8 tok/s</span> · 256 tokens',
            '  [長上下文] prefill <span class="hi">982 tok/s</span> (2478 tokens, TTFT 2523ms)',
            '<span class="step">▶ 停止 llama-server 並釋放記憶體...</span>',
            "",
            '<span class="step">▶ [自動模式] 釋放先前引擎記憶體，準備測試 splash (埠 8000)...</span>',
            '<span class="step">▶ 等待 splash (埠 8000，log：splash.log) 就緒（最多 180s）...</span>',
            "",
            '<span class="ok">▶ 測試 splash（埠 8000，模型 nokeepai/Qwen4-35B-A3B-Unbound-GGUF:Q6_K，3 次）</span>',
            '  [1/3] TTFT 88ms · decode <span class="hi">64.0 tok/s</span> · 256 tokens',
            '  [2/3] TTFT 25ms · decode <span class="hi">72.3 tok/s</span> · 256 tokens',
            '  [3/3] TTFT 25ms · decode <span class="hi">73.4 tok/s</span> · 256 tokens',
            '  [長上下文] prefill <span class="hi">2852 tok/s</span> (2472 tokens, TTFT 867ms)',
            '<span class="step">▶ 停止 splash 並釋放記憶體...</span>',
        ],
    },
    {
        "filename": "bench-summary.png",
        "width": 840,
        "height": 420,
        "title": "you@mac: ~/engineCompare — 引擎效率對照表（中位數輸出）",
        "lines": [
            '<span class="rule">==================================================================================</span>',
            '<span class="cmd">引擎效率對照表</span>',
            '<span class="rule">==================================================================================</span>',
            ('<table class="bench">'
             '<thead><tr><th>引擎</th><th>樣本</th><th>TTFT(ms)</th><th>decode(tok/s)</th><th>總耗時(s)</th><th>產量(tok)</th></tr></thead>'
             '<tbody>'
             '<tr><td>llama-server</td><td>3</td><td>49.6</td><td>45.8</td><td>5.6</td><td>256</td></tr>'
             '<tr><td>llama-server (長上下文)</td><td>1</td><td>2522.8</td><td>—</td><td>—</td><td>3</td></tr>'
             '<tr class="ok"><td>splash</td><td>3</td><td>24.6</td><td>72.3</td><td>3.6</td><td>256</td></tr>'
             '<tr class="ok"><td>splash (長上下文)</td><td>1</td><td>866.8</td><td>—</td><td>—</td><td>3</td></tr>'
             '<tr><td>llama-server (長上下文)</td><td>—</td><td></td><td></td><td></td><td class="hi">prefill 982 tok/s</td></tr>'
             '<tr class="ok"><td>splash (長上下文)</td><td>—</td><td></td><td></td><td></td><td class="hi">prefill 2852 tok/s</td></tr>'
             '</tbody></table>'),
            '<span class="rule">==================================================================================</span>',
            '<span class="dim">註：數值為中位數；樣本數建議 ≥3。兩引擎勿同時載入以排除記憶體干擾。</span>',
            '<span class="dim">長上下文列的 prefill 已用隨機 filler 避開 prompt 快取；產量 &lt;16 tok 時</span>',
            '<span class="dim">decode/總耗時無統計意義，顯示為 —。第一次 TTFT 含 cold start，非中位數。</span>',
        ],
    },
]


def find_chrome():
    for c in CHROME_CANDIDATES:
        if c and Path(c).is_file():
            return c
    sys.exit("✘ 找不到無頭 Chrome / Chromium，無法產出畫面示意圖")


def render_screen(chrome, spec):
    out_path = OUT_DIR / spec["filename"]
    doc = HTML_TEMPLATE.format(
        width=spec["width"],
        height=spec["height"],
        title=html.escape(spec["title"]),
        body="\n".join(spec["lines"]),
    )
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "screen.html"
        profile_dir = Path(tmp) / "profile"
        profile_dir.mkdir()
        html_path.write_text(doc, encoding="utf-8")
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            "--force-device-scale-factor=2",
            f"--window-size={spec['width']},{spec['height']}",
            f"--screenshot={out_path}",
            html_path.as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    size_kb = out_path.stat().st_size / 1024
    print(f"✔ {out_path.relative_to(OUT_DIR.parent.parent)} ({size_kb:.1f} KB)")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    chrome = find_chrome()
    for spec in SCREENS:
        render_screen(chrome, spec)


if __name__ == "__main__":
    main()
