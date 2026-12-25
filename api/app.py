#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略獨立實驗室 — Vercel Python WSGI Entrypoint (api.app:app)
支援 24 小時雲端運作（Mac 關機時手機亦可隨時查詢任意台／美股與 Top 10 榜單）：
- GET  / & /index.html       -> 頁面一：單股三軌評分診斷
- GET  /top10.html           -> 頁面二：台股／美股三軌 Top 10 篩選
- GET  /api/analyze?code=... -> 雲端即時抓取日線並運算三種策略分數
- GET  /api/top10            -> 讀取最新三軌 Top 10 快照（每日排程自動更新）
- POST /api/rescan?region=   -> 雲端即時重掃指定市場（約 5～10 秒回傳最新 Top 10）
- GET  /api/backtest         -> 讀取 10 年台美股實證回測資料
- GET  /manifest.webmanifest, /sw.js, /icons/*.png -> iPhone / Android PWA 支援
"""

import json
import os
import sys
import urllib.parse
from typing import Any, Dict, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import tri_engine as te

# In-memory warm-lambda override when user clicks "重掃目前市場" on cloud
_RUNTIME_TOP10: Dict[str, Any] = {}

STATIC_ROUTES: Dict[str, Tuple[str, str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/index.html": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/top10.html": ("top10.html", "text/html; charset=utf-8", "no-cache"),
    "/top10": ("top10.html", "text/html; charset=utf-8", "no-cache"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8", "public, max-age=3600"),
    "/sw.js": ("sw.js", "application/javascript; charset=utf-8", "no-cache"),
    "/icons/icon-192.png": ("icons/icon-192.png", "image/png", "public, max-age=86400"),
    "/icons/icon-512.png": ("icons/icon-512.png", "image/png", "public, max-age=86400"),
    "/icons/apple-touch-icon.png": ("icons/apple-touch-icon.png", "image/png", "public, max-age=86400"),
}


def _json_response(start_response, payload: Any, status: str = "200 OK", cors=None):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = (cors or []) + [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Cache-Control", "no-store"),
        ("Content-Length", str(len(body))),
    ]
    start_response(status, headers)
    return [body]


def _load_top10_snapshot() -> Dict[str, Any]:
    snap_path = os.path.join(ROOT_DIR, "top10_snapshot.json")
    base: Dict[str, Any] = {}
    if os.path.isfile(snap_path):
        with open(snap_path, encoding="utf-8") as f:
            base = json.load(f)
    # Merge any newer runtime rescan from this warm instance
    for mkt in ("TW", "US"):
        if mkt in _RUNTIME_TOP10:
            base[mkt] = _RUNTIME_TOP10[mkt]
    return base


def app(environ, start_response):
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    path = environ.get("PATH_INFO") or "/"
    qs = urllib.parse.parse_qs(environ.get("QUERY_STRING") or "")

    cors = [
        ("Access-Control-Allow-Origin", "*"),
        ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
        ("Access-Control-Allow-Headers", "Content-Type"),
    ]

    if method == "OPTIONS":
        start_response("204 No Content", cors)
        return [b""]

    if path == "/api/health":
        return _json_response(start_response, {"ok": True, "runtime": "vercel-python"}, cors=cors)

    if path == "/api/analyze":
        code = (qs.get("code") or [""])[0].strip()
        force = (qs.get("force") or ["0"])[0] == "1"
        if not code:
            return _json_response(
                start_response,
                {"ok": False, "error": "請輸入股票代號（如 2330、6446、NVDA）"},
                status="400 Bad Request",
                cors=cors,
            )
        try:
            res = te.analyze_stock(code, force=force)
            return _json_response(start_response, res, status="200 OK" if res.get("ok") else "404 Not Found", cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": f"分析失敗：{e}"}, status="500 Internal Server Error", cors=cors)

    if path == "/api/top10":
        data = _load_top10_snapshot()
        if data:
            return _json_response(start_response, data, cors=cors)
        return _json_response(start_response, {"error": "尚未產出快照"}, status="404 Not Found", cors=cors)

    if path == "/api/backtest":
        bt_path = os.path.join(ROOT_DIR, "backtest_evidence.json")
        if os.path.isfile(bt_path):
            with open(bt_path, encoding="utf-8") as f:
                return _json_response(start_response, json.load(f), cors=cors)
        return _json_response(start_response, {"error": "查無回測實證檔"}, status="404 Not Found", cors=cors)

    if path == "/api/rescan" and method == "POST":
        region = (qs.get("region") or ["TW"])[0].upper()
        if region not in ("TW", "US"):
            region = "TW"
        try:
            import datetime
            tz = datetime.timezone(datetime.timedelta(hours=8))
            now_str = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
            # Keep on-demand cloud rescan safely inside Vercel's 30s serverless timeout
            fresh = te.scan_market_top10(region, max_stocks=260 if os.environ.get("VERCEL") else 0)
            fresh["updated_at"] = now_str
            _RUNTIME_TOP10[region] = fresh
            cur = _load_top10_snapshot()
            cur["updated_at"] = now_str
            cur["source"] = "cloud-manual-rescan"
            # Persist locally when writable (local dev), silently ignore read-only FS on Vercel
            try:
                snap_path = os.path.join(ROOT_DIR, "top10_snapshot.json")
                with open(snap_path, "w", encoding="utf-8") as f:
                    json.dump(cur, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            return _json_response(start_response, {"ok": True, "data": cur}, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    route_info = STATIC_ROUTES.get(path)
    if route_info:
        rel_path, content_type, cache_ctrl = route_info
        abs_path = os.path.join(ROOT_DIR, rel_path)
        if os.path.isfile(abs_path):
            with open(abs_path, "rb") as f:
                body = f.read()
            headers = cors + [
                ("Content-Type", content_type),
                ("Cache-Control", cache_ctrl),
                ("Content-Length", str(len(body))),
            ]
            if path == "/sw.js":
                headers.append(("Service-Worker-Allowed", "/"))
            start_response("200 OK", headers)
            return [body]

    return _json_response(start_response, {"ok": False, "error": "Not Found"}, status="404 Not Found", cors=cors)
