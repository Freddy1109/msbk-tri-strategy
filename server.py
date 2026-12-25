#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略實驗室 獨立伺服器（Port 8788，完全獨立運作）
支援：
  - GET / 或 /index.html       -> 頁面一：單股三軌評分診斷（即時輸入台／美股代號）
  - GET /top10.html            -> 頁面二：台股／美股三軌 Top 10 強勢股篩選
  - GET /api/analyze?code=XXXX -> 即時抓取日線並計算三種策略分數與訊號
  - GET /api/top10             -> 回傳最新台股／美股三軌 Top 10 快照
  - GET /api/backtest          -> 回傳 10 年台美股回測實證資料（策略三推導依據）
  - POST /api/rescan?region=TW -> 觸發即時重掃該市場 Top 10 並更新快照
"""

import http.server
import json
import os
import socketserver
import sys
import urllib.parse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import tri_engine as te

PORT = int(os.environ.get("TRI_PORT", "8788"))


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class TriHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def log_message(self, format, *args):
        pass

    def _send_json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/analyze":
            code = (qs.get("code") or [""])[0].strip()
            force = (qs.get("force") or ["0"])[0] == "1"
            if not code:
                return self._send_json({"ok": False, "error": "請輸入股票代號（如 2330、6446、NVDA）"}, 400)
            try:
                res = te.analyze_stock(code, force=force)
                return self._send_json(res, 200 if res.get("ok") else 404)
            except Exception as e:
                return self._send_json({"ok": False, "error": f"分析失敗：{e}"}, 500)

        if path == "/api/top10":
            snap_path = os.path.join(BASE_DIR, "top10_snapshot.json")
            if os.path.exists(snap_path):
                with open(snap_path, encoding="utf-8") as f:
                    return self._send_json(json.load(f))
            return self._send_json({"error": "尚未產出快照，請點選重新掃描"}, 404)

        if path == "/api/backtest":
            bt_path = os.path.join(BASE_DIR, "backtest_evidence.json")
            if os.path.exists(bt_path):
                with open(bt_path, encoding="utf-8") as f:
                    return self._send_json(json.load(f))
            return self._send_json({"error": "查無回測實證檔"}, 404)

        if path == "/api/health":
            return self._send_json({"ok": True, "port": PORT})

        if path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/rescan":
            qs = urllib.parse.parse_qs(parsed.query)
            region = (qs.get("region") or ["ALL"])[0].upper()
            snap_path = os.path.join(BASE_DIR, "top10_snapshot.json")
            cur = {}
            if os.path.exists(snap_path):
                with open(snap_path, encoding="utf-8") as f:
                    cur = json.load(f)
            try:
                if region in ("TW", "ALL"):
                    cur["TW"] = te.scan_market_top10("TW")
                if region in ("US", "ALL"):
                    cur["US"] = te.scan_market_top10("US")
                with open(snap_path, "w", encoding="utf-8") as f:
                    json.dump(cur, f, ensure_ascii=False, indent=2)
                return self._send_json({"ok": True, "data": cur})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
        return self._send_json({"ok": False, "error": "Not Found"}, 404)


def main():
    print(f"MSBK 三軌策略實驗室 獨立伺服器已啟動：http://127.0.0.1:{PORT}/")
    print(f"  頁面一（單股三軌診斷）：http://127.0.0.1:{PORT}/index.html")
    print(f"  頁面二（台美股 Top 10）：http://127.0.0.1:{PORT}/top10.html")
    with ThreadedTCPServer(("127.0.0.1", PORT), TriHandler) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
