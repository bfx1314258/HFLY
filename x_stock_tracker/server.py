from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from x_stock_tracker.services import AppError, SUGGESTED_X_USERS, analyze_user


INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>X 美股推荐价格追踪</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f8fb;
      --card: #ffffff;
      --text: #111827;
      --muted: #6b7280;
      --line: #e5e7eb;
      --primary: #2563eb;
      --good: #047857;
      --bad: #b91c1c;
      --warn: #b45309;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
    }
    main {
      width: min(1180px, calc(100vw - 32px));
      margin: 40px auto;
    }
    .hero, .card {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 24px;
      box-shadow: 0 20px 50px rgba(15, 23, 42, 0.06);
    }
    .hero {
      padding: 34px;
      margin-bottom: 20px;
    }
    h1 {
      margin: 0 0 10px;
      font-size: clamp(30px, 5vw, 48px);
      letter-spacing: -0.04em;
    }
    p { color: var(--muted); line-height: 1.7; }
    .form {
      display: grid;
      grid-template-columns: 1fr auto auto;
      gap: 12px;
      margin: 26px 0 16px;
    }
    input, button {
      border-radius: 14px;
      border: 1px solid var(--line);
      padding: 14px 16px;
      font: inherit;
    }
    input { min-width: 0; }
    button {
      cursor: pointer;
      background: #fff;
      color: var(--text);
      font-weight: 700;
    }
    button.primary {
      border-color: var(--primary);
      background: var(--primary);
      color: white;
    }
    button:disabled { cursor: wait; opacity: 0.65; }
    .suggestions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }
    .suggestions button {
      padding: 8px 11px;
      border-radius: 999px;
      color: var(--primary);
      font-weight: 600;
    }
    .grid {
      display: grid;
      grid-template-columns: 360px 1fr;
      gap: 20px;
    }
    .card { padding: 22px; }
    .user h2 { margin: 4px 0; }
    .pill {
      display: inline-flex;
      align-items: center;
      padding: 5px 9px;
      border-radius: 999px;
      background: #eef2ff;
      color: #3730a3;
      font-size: 12px;
      font-weight: 700;
    }
    .stats {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 10px;
      margin-top: 16px;
    }
    .stat {
      padding: 12px;
      border-radius: 14px;
      background: #f9fafb;
      border: 1px solid var(--line);
    }
    .stat strong { display: block; font-size: 22px; }
    .table-wrap { overflow-x: auto; }
    table {
      width: 100%;
      border-collapse: collapse;
      min-width: 800px;
    }
    th, td {
      padding: 12px 10px;
      border-bottom: 1px solid var(--line);
      text-align: left;
      vertical-align: top;
    }
    th {
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .symbol { font-weight: 800; }
    .good { color: var(--good); font-weight: 800; }
    .bad { color: var(--bad); font-weight: 800; }
    .warn { color: var(--warn); }
    .tweet {
      max-width: 360px;
      color: #374151;
      line-height: 1.5;
    }
    .notice {
      margin-top: 16px;
      padding: 14px 16px;
      border-radius: 16px;
      background: #fff7ed;
      border: 1px solid #fed7aa;
      color: #9a3412;
    }
    .empty {
      text-align: center;
      padding: 48px 16px;
      color: var(--muted);
    }
    @media (max-width: 860px) {
      .form, .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <span class="pill">X + Yahoo Finance</span>
      <h1>X 美股推荐价格追踪</h1>
      <p>输入 X 用户主页地址或 @用户名，工具会拉取近期推文、识别美股 ticker，查询推荐日期附近的收盘价并与当前价格对比。实时 X 数据需要后端配置 <code>X_BEARER_TOKEN</code>。</p>
      <div class="form">
        <input id="xUrl" placeholder="例如：https://x.com/jimcramer 或 @elonmusk" />
        <button class="primary" id="analyzeBtn">分析用户</button>
        <button id="sampleBtn">加载示例数据</button>
      </div>
      <div class="suggestions" id="suggestions"></div>
      <div id="notice"></div>
    </section>

    <section class="grid" id="results" hidden>
      <aside class="card user" id="userCard"></aside>
      <section class="card">
        <div class="table-wrap" id="tableWrap"></div>
      </section>
    </section>
  </main>

  <script>
    const suggestions = __SUGGESTIONS__;
    const xUrl = document.querySelector("#xUrl");
    const analyzeBtn = document.querySelector("#analyzeBtn");
    const sampleBtn = document.querySelector("#sampleBtn");
    const notice = document.querySelector("#notice");
    const results = document.querySelector("#results");
    const userCard = document.querySelector("#userCard");
    const tableWrap = document.querySelector("#tableWrap");

    document.querySelector("#suggestions").innerHTML = suggestions.map(item => (
      `<button type="button" title="${escapeHtml(item.reason)}" data-handle="${item.handle}">@${item.handle}</button>`
    )).join("");

    document.querySelector("#suggestions").addEventListener("click", event => {
      const button = event.target.closest("button[data-handle]");
      if (!button) return;
      xUrl.value = `https://x.com/${button.dataset.handle}`;
      analyze(false);
    });

    analyzeBtn.addEventListener("click", () => analyze(false));
    sampleBtn.addEventListener("click", () => analyze(true));
    xUrl.addEventListener("keydown", event => {
      if (event.key === "Enter") analyze(false);
    });

    async function analyze(sample) {
      setLoading(true);
      notice.innerHTML = "";
      try {
        const params = new URLSearchParams();
        params.set("sample", sample ? "1" : "0");
        if (!sample) params.set("x_url", xUrl.value);
        const response = await fetch(`/api/analyze?${params.toString()}`);
        const payload = await response.json();
        if (!response.ok || !payload.ok) throw payload;
        render(payload, sample);
      } catch (error) {
        results.hidden = true;
        notice.innerHTML = `<div class="notice">${escapeHtml(error.message || "请求失败，请稍后重试。")}</div>`;
      } finally {
        setLoading(false);
      }
    }

    function setLoading(loading) {
      analyzeBtn.disabled = loading;
      sampleBtn.disabled = loading;
      analyzeBtn.textContent = loading ? "分析中..." : "分析用户";
    }

    function render(payload, sample) {
      const user = payload.user;
      const summary = payload.summary;
      results.hidden = false;
      notice.innerHTML = sample ? `<div class="notice">当前展示示例推文；配置 X_BEARER_TOKEN 后可实时拉取任意公开 X 用户。</div>` : "";
      userCard.innerHTML = `
        <span class="pill">@${escapeHtml(user.username)}</span>
        <h2>${escapeHtml(user.name || user.username)}</h2>
        <p>${escapeHtml(user.description || "暂无简介")}</p>
        <div class="stats">
          <div class="stat"><strong>${formatNumber(user.public_metrics?.followers_count)}</strong><span>粉丝</span></div>
          <div class="stat"><strong>${payload.tweet_count}</strong><span>已扫描推文</span></div>
          <div class="stat"><strong>${summary.mentions}</strong><span>ticker 提及</span></div>
          <div class="stat"><strong>${summary.average_change_percent ?? "--"}%</strong><span>平均涨跌幅</span></div>
        </div>
      `;

      if (!payload.rows.length) {
        tableWrap.innerHTML = `<div class="empty">近期推文中没有识别到美股 ticker。</div>`;
        return;
      }

      tableWrap.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>股票</th>
              <th>信号</th>
              <th>推荐价</th>
              <th>现价</th>
              <th>涨跌</th>
              <th>推文</th>
            </tr>
          </thead>
          <tbody>
            ${payload.rows.map(renderRow).join("")}
          </tbody>
        </table>
      `;
    }

    function renderRow(row) {
      const changeClass = row.change_percent >= 0 ? "good" : "bad";
      const signal = row.signal === "recommendation" ? "推荐/看多" : "仅提及";
      const priceCells = row.price_status === "ok" ? `
        <td>${row.currency} ${row.recommendation_price}<br><small>${row.recommendation_price_date}</small></td>
        <td>${row.currency} ${row.current_price}<br><small>${new Date(row.current_price_time).toLocaleString()}</small></td>
        <td class="${changeClass}">${row.change_absolute > 0 ? "+" : ""}${row.change_absolute}<br>${row.change_percent > 0 ? "+" : ""}${row.change_percent}%</td>
      ` : `
        <td colspan="3" class="warn">${escapeHtml(row.price_error || "行情不可用")}</td>
      `;
      const tweetLink = row.tweet_url ? `<a href="${row.tweet_url}" target="_blank" rel="noreferrer">查看原推文</a>` : "";
      return `
        <tr>
          <td class="symbol">$${escapeHtml(row.symbol)}</td>
          <td>${signal}</td>
          ${priceCells}
          <td><div class="tweet">${escapeHtml(row.tweet_text)}</div>${tweetLink}</td>
        </tr>
      `;
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
      }[char]));
    }

    function formatNumber(value) {
      if (value === undefined || value === null) return "--";
      return Intl.NumberFormat("zh-CN", { notation: "compact" }).format(value);
    }
  </script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            html = INDEX_HTML.replace("__SUGGESTIONS__", json.dumps(SUGGESTED_X_USERS, ensure_ascii=False))
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return
        if parsed.path == "/api/analyze":
            self._handle_analyze(parse_qs(parsed.query))
            return
        if parsed.path == "/api/health":
            self._json(200, {"ok": True})
            return
        self._json(404, {"ok": False, "message": "Not found"})

    def log_message(self, format: str, *args: object) -> None:
        return

    def _handle_analyze(self, query: dict[str, list[str]]) -> None:
        try:
            sample = (query.get("sample", ["0"])[0] == "1")
            x_url = query.get("x_url", [""])[0]
            payload = analyze_user(x_url=x_url, sample=sample)
            self._json(200, payload)
        except AppError as exc:
            self._json(exc.status, {"ok": False, "code": exc.code, "message": exc.message})
        except Exception as exc:  # pragma: no cover - final safety net for HTTP clients
            self._json(500, {"ok": False, "code": "internal_error", "message": str(exc)})

    def _json(self, status: int, payload: dict[str, object]) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the X stock recommendation tracker web app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Listening on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

