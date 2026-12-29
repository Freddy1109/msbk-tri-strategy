#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略看盤中樞 — Vercel Python WSGI Entrypoint (api.app:app)
支援 24 小時雲端運作（Mac 關機時手機亦可隨時看自選股三軌分數、綠燈掃描、個股深度評分與 Top 10）：
- GET  / & /index.html       -> 三軌自選股首頁（台股／美日自選，每檔顯示 S1／S2／S3 三種分數）
- GET  /screener(.html)      -> 🟢 綠燈（台／美／日全市場掃描，維持策略一篩選）
- GET  /stock(.html)         -> 🎯 評分（策略一完整評價 ＋ 營業項目 ＋ 總評三軌分數 ＋ 策略二／三評價 ＋ 26.5年回測）
- GET  /top10(.html)         -> 🏆 台股／美股三軌 Top 10 強勢榜
- GET/POST /api/live         -> 即時抓取台美日股價 ＋ 法人買賣超 ＋ 融資維持率
- GET/POST /api/prefs        -> 跨裝置雲端自選設定同步（與既有 Upstash Redis 共享，零設定保留全部既有自選）
- GET  /api/search           -> 台／美／日／韓四市場即時公司搜尋
- GET  /api/stock            -> 台／美／日單股完整三軌評分（S1 + S2 + S3 + 公司營業項目 + 估值 + K線）
- GET  /api/analyze          -> 輕量三軌評分端點（向下相容）
- GET  /api/top10            -> 三軌 Top 10 快照
- POST /api/rescan           -> 雲端即時重掃指定市場 Top 10
- GET  /api/backtest         -> 26.5 年台美股實證回測資料
- GET/POST /api/trigger-screener -> 觸發 GitHub Actions 全市場重掃
"""

import datetime
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import tri_engine as te
from market_data_engine import (
    JP_AI_LIST,
    TOP10_CONFIG,
    TW_WATCHLIST,
    collect_full_market_snapshot,
    search_stocks,
)
from prefs_store import _get_redis_credentials, load_cloud_json, load_cloud_prefs, save_cloud_json, save_cloud_prefs
from owner_auth import check_write_permission, get_owner_status, setup_or_change_pin, verify_pin
from portfolio_store import load_private_portfolio, save_private_portfolio
from stock_signal_engine import analyze_tw_stock

REMOTE_VAULT_BASE = (os.environ.get("REMOTE_VAULT_BASE") or "https://ai-report-r46j.vercel.app").strip().rstrip("/")


def _should_use_remote_vault() -> bool:
    """若本專案未直接綁定 Upstash Redis 且運行於 Vercel，自動共享 AI 晨報的 Upstash Redis 雲端保險箱"""
    url, token = _get_redis_credentials()
    if url and token:
        return False
    return bool(os.environ.get("VERCEL")) and bool(REMOTE_VAULT_BASE)


def _proxy_remote_vault(method: str, api_path: str, environ: Dict[str, Any], body_json: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Any]]:
    target = f"{REMOTE_VAULT_BASE}{api_path}"
    data = json.dumps(body_json, ensure_ascii=False).encode("utf-8") if body_json is not None else None
    headers = {"User-Agent": "msbk-tri-strategy-vault-proxy/1.0"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    pin = (environ.get("HTTP_X_OWNER_PIN") or "").strip()
    if pin:
        headers["X-Owner-Pin"] = pin
    req = urllib.request.Request(target, data=data, method=method, headers=headers)
    status_map = {
        200: "200 OK",
        400: "400 Bad Request",
        401: "401 Unauthorized",
        403: "403 Forbidden",
        404: "404 Not Found",
        500: "500 Internal Server Error",
    }
    try:
        with urllib.request.urlopen(req, timeout=8, context=_SSL_CTX) as resp:
            code = getattr(resp, "status", 200)
            parsed = json.loads(resp.read().decode("utf-8"))
            return status_map.get(code, f"{code} OK"), parsed if isinstance(parsed, dict) else {"ok": True}
    except urllib.error.HTTPError as he:
        try:
            parsed = json.loads(he.read().decode("utf-8"))
            if isinstance(parsed, dict):
                return status_map.get(he.code, f"{he.code} Error"), parsed
        except Exception:
            pass
        return status_map.get(he.code, f"{he.code} Error"), {"ok": False, "error": f"遠端雲端保險箱回應錯誤 ({he.code})"}
    except Exception as e:
        return "502 Bad Gateway", {"ok": False, "error": f"無法連線雲端保險箱：{e}"}

_RUNTIME_TOP10: Dict[str, Any] = {}
_RUNTIME_REGION_CACHE: Dict[str, Dict[str, Any]] = {}
_LIVE_CACHE: Dict[str, Dict[str, Any]] = {}
_LIVE_CACHE_TTL_SEC = 20.0
_LAST_SCREENER_TRIGGER_TS = 0.0
_SCREENER_COOLDOWN_SEC = 90.0
_SSL_CTX = ssl._create_unverified_context()

STATIC_ROUTES: Dict[str, Tuple[str, str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/index.html": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/screener": ("screener.html", "text/html; charset=utf-8", "no-cache"),
    "/screener/": ("screener.html", "text/html; charset=utf-8", "no-cache"),
    "/screener.html": ("screener.html", "text/html; charset=utf-8", "no-cache"),
    "/stock": ("stock.html", "text/html; charset=utf-8", "no-cache"),
    "/stock/": ("stock.html", "text/html; charset=utf-8", "no-cache"),
    "/stock.html": ("stock.html", "text/html; charset=utf-8", "no-cache"),
    "/top10": ("top10.html", "text/html; charset=utf-8", "no-cache"),
    "/top10/": ("top10.html", "text/html; charset=utf-8", "no-cache"),
    "/top10.html": ("top10.html", "text/html; charset=utf-8", "no-cache"),
    "/portfolio": ("portfolio.html", "text/html; charset=utf-8", "no-cache"),
    "/portfolio/": ("portfolio.html", "text/html; charset=utf-8", "no-cache"),
    "/portfolio.html": ("portfolio.html", "text/html; charset=utf-8", "no-cache"),
    "/core5": ("core5.html", "text/html; charset=utf-8", "no-cache"),
    "/core5/": ("core5.html", "text/html; charset=utf-8", "no-cache"),
    "/core5.html": ("core5.html", "text/html; charset=utf-8", "no-cache"),
    "/daily_screener.json": ("daily_screener.json", "application/json; charset=utf-8", "no-store"),
    "/market_snapshot.json": ("market_snapshot.json", "application/json; charset=utf-8", "no-store"),
    "/top10_snapshot.json": ("top10_snapshot.json", "application/json; charset=utf-8", "no-store"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8", "public, max-age=3600"),
    "/sw.js": ("sw.js", "application/javascript; charset=utf-8", "no-cache"),
    "/icons/icon-180.png": ("icons/apple-touch-icon.png", "image/png", "public, max-age=86400"),
    "/icons/icon-192.png": ("icons/icon-192.png", "image/png", "public, max-age=86400"),
    "/icons/icon-512.png": ("icons/icon-512.png", "image/png", "public, max-age=86400"),
    "/icons/apple-touch-icon.png": ("icons/apple-touch-icon.png", "image/png", "public, max-age=86400"),
}


def _json_response(start_response, payload: Any, status: str = "200 OK", cors=None):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = (cors or []) + [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0"),
        ("Content-Length", str(len(body))),
    ]
    start_response(status, headers)
    return [body]


def _read_wsgi_json(environ, max_bytes: int = 200_000) -> Dict[str, Any]:
    try:
        length = int(environ.get("CONTENT_LENGTH") or "0")
    except ValueError:
        length = 0
    if length <= 0 or length > max_bytes:
        return {}
    try:
        raw = environ["wsgi.input"].read(length)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _normalize_extra_stocks(raw: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    seen = set()
    for item in raw[:60]:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code", "")).strip()
        sym = str(item.get("symbol", "")).strip() or code
        mkt = str(item.get("market", "")).strip().upper()
        if not code:
            continue
        key = (mkt, sym.upper())
        if key in seen:
            continue
        seen.add(key)
        entry: Dict[str, Any] = {
            "code": code,
            "symbol": sym,
            "name": str(item.get("name", code)).strip() or code,
            "market": mkt,
        }
        if item.get("tw_market"):
            entry["tw_market"] = str(item.get("tw_market")).strip().lower()
        if item.get("sector"):
            entry["sector"] = str(item.get("sector")).strip()
        cleaned.append(entry)
    return cleaned


def build_live_payload(force: bool = False, extra_stocks: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    norm_extra = _normalize_extra_stocks(extra_stocks or [])
    cache_key = ",".join(sorted(f"{x['market']}:{x['symbol']}" for x in norm_extra))
    now = time.time()
    cached_entry = _LIVE_CACHE.get(cache_key)
    if not force and cached_entry is not None and (now - cached_entry["ts"]) < _LIVE_CACHE_TTL_SEC:
        cached = dict(cached_entry["payload"])
        cached["cached"] = True
        return cached

    t0 = time.time()
    snapshot = collect_full_market_snapshot(norm_extra or None)

    snap_file = os.path.join(ROOT_DIR, "market_snapshot.json")
    if os.path.isfile(snap_file):
        try:
            with open(snap_file, "r", encoding="utf-8") as f:
                fb = json.load(f)
            for k in ("TAIEX", "TPEX"):
                if not snapshot["indices"].get(k, {}).get("price"):
                    if fb.get("indices", {}).get(k):
                        snapshot["indices"][k] = fb["indices"][k]
            for code, m in snapshot["margins"].items():
                fb_m = fb.get("margins", {}).get(code, {})
                if not m.get("is_emerging") and m.get("m_bal", 0) == 0 and fb_m.get("m_bal", 0) > 0:
                    snapshot["margins"][code] = fb_m
                elif not m.get("is_emerging") and m.get("maint_ratio") is None and fb_m.get("maint_ratio") is not None:
                    for fld in ("maint_ratio", "short_maint_ratio", "overall_maint_ratio", "maint_status", "maint_date", "maint_warmup"):
                        m[fld] = fb_m.get(fld)
            for code, ins in snapshot["stock_inst"].items():
                if ins.get("total", 0) == 0 and ins.get("foreign", 0) == 0 and fb.get("stock_inst", {}).get(code, {}).get("total", 0) != 0:
                    snapshot["stock_inst"][code] = fb["stock_inst"][code]
        except Exception:
            pass

    payload = {
        "ok": True,
        "cached": False,
        "elapsed_sec": round(time.time() - t0, 2),
        "generated_at": snapshot["generated_at"],
        "date": snapshot["date"],
        "indices": snapshot["indices"],
        "quotes": snapshot["quotes"],
        "stock_inst": snapshot["stock_inst"],
        "margins": snapshot["margins"],
        "watchlist": TW_WATCHLIST,
        "jp_ai": JP_AI_LIST,
        "top10": TOP10_CONFIG,
    }
    if len(_LIVE_CACHE) >= 8:
        oldest_key = min(_LIVE_CACHE, key=lambda k: _LIVE_CACHE[k]["ts"])
        _LIVE_CACHE.pop(oldest_key, None)
    _LIVE_CACHE[cache_key] = {"ts": time.time(), "payload": payload}
    return payload


def _trigger_github_screener(source: str = "web") -> Dict[str, Any]:
    global _LAST_SCREENER_TRIGGER_TS
    token = (os.environ.get("GH_DISPATCH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GH_REPO") or "Freddy1109/msbk-tri-strategy").strip()
    workflow_file = (os.environ.get("GH_SCREENER_WORKFLOW") or "daily_top10.yml").strip()
    ref = (os.environ.get("GH_BRANCH") or "main").strip()
    run_url = f"https://github.com/{repo}/actions/workflows/{workflow_file}"

    if not token:
        return {
            "ok": False,
            "need_token": True,
            "error": "尚未在 Vercel 設定 GH_DISPATCH_TOKEN（排程仍會於交易日 08:00 / 13:00 / 18:00 / 22:00 自動執行，或可點右側前往 GitHub Actions 手動觸發）",
            "run_url": run_url,
        }

    now = time.time()
    if (now - _LAST_SCREENER_TRIGGER_TS) < _SCREENER_COOLDOWN_SEC:
        wait_sec = max(1, int(_SCREENER_COOLDOWN_SEC - (now - _LAST_SCREENER_TRIGGER_TS)))
        return {
            "ok": True,
            "triggered": False,
            "cooldown": True,
            "wait_sec": wait_sec,
            "message": f"剛剛已觸發過全市場掃描（請稍候 {wait_sec} 秒），雲端掃描完成後會自動部署上線。",
            "run_url": run_url,
        }

    api_url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_file}/dispatches"
    req = urllib.request.Request(
        api_url,
        data=json.dumps({"ref": ref}).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "msbk-tri-strategy-trigger",
        },
    )
    try:
        with urllib.request.urlopen(req, context=_SSL_CTX, timeout=10) as resp:
            if getattr(resp, "status", 204) in (200, 201, 202, 204):
                _LAST_SCREENER_TRIGGER_TS = now
                return {
                    "ok": True,
                    "triggered": True,
                    "source": source,
                    "message": "已即時觸發 GitHub Actions 全市場掃描（台／美／日綠燈 ＋ 自選三軌 ＋ Top 10），約 1～2 分鐘自動上線。",
                    "run_url": run_url,
                }
            return {"ok": False, "error": f"GitHub API 回傳異常狀態", "run_url": run_url}
    except Exception as e:
        return {"ok": False, "error": f"無法連線 GitHub API：{e}", "run_url": run_url}


def _load_merged_screener() -> Optional[Dict[str, Any]]:
    scr_path = os.path.join(ROOT_DIR, "daily_screener.json")
    if not os.path.isfile(scr_path):
        return None
    try:
        with open(scr_path, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception:
        return None
    if not isinstance(doc, dict) or not doc.get("ok"):
        return doc
    if _RUNTIME_REGION_CACHE:
        for reg, patch in _RUNTIME_REGION_CACHE.items():
            if not isinstance(patch, dict) or not patch.get("ok"):
                continue
            if patch.get("generated_at"):
                doc["generated_at"] = patch["generated_at"]
            if reg == "TW" and isinstance(patch.get("tw_patch"), dict):
                doc.update(patch["tw_patch"])
            elif reg in ("US", "JP") and isinstance(patch.get("intl_data"), dict):
                doc.setdefault("intl", {})[reg] = patch["intl_data"]
            if isinstance(patch.get("by_code"), dict):
                doc.setdefault("by_code", {}).update(patch["by_code"])
    return doc


def _load_top10_snapshot() -> Dict[str, Any]:
    """永遠優先從 daily_screener.json 即時衍生 Top 10，確保四個頁面 100% 單一真相來源零落差。"""
    try:
        from screener_engine import build_top10_from_screener
        scr_doc = _load_merged_screener()
        if scr_doc and scr_doc.get("ok"):
            return build_top10_from_screener(scr_doc)
    except Exception:
        pass
    snap_path = os.path.join(ROOT_DIR, "top10_snapshot.json")
    if os.path.isfile(snap_path):
        with open(snap_path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def app(environ, start_response):
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    path = environ.get("PATH_INFO") or "/"
    qs = urllib.parse.parse_qs(environ.get("QUERY_STRING") or "")

    cors = [
        ("Access-Control-Allow-Origin", "*"),
        ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
        ("Access-Control-Allow-Headers", "Content-Type, X-Owner-Pin"),
    ]

    if method == "OPTIONS":
        start_response("204 No Content", cors)
        return [b""]

    if path == "/api/health":
        return _json_response(start_response, {"ok": True, "runtime": "vercel-python", "version": "v3.1"}, cors=cors)

    # 0. Shared Owner PIN Auth API (/api/owner/status, /api/owner/setup, /api/owner/verify)
    if path in ("/api/owner/status", "/api/owner/status/"):
        if _should_use_remote_vault():
            st, res = _proxy_remote_vault("GET", "/api/owner/status", environ)
            return _json_response(start_response, res, status=st, cors=cors)
        return _json_response(start_response, get_owner_status(environ), cors=cors)

    if path in ("/api/owner/setup", "/api/owner/setup/") and method == "POST":
        body_json = _read_wsgi_json(environ)
        if _should_use_remote_vault():
            st, res = _proxy_remote_vault("POST", "/api/owner/setup", environ, body_json)
            return _json_response(start_response, res, status=st, cors=cors)
        res = setup_or_change_pin(str(body_json.get("new_pin") or body_json.get("pin") or ""), str(body_json.get("current_pin") or ""))
        return _json_response(start_response, res, status="200 OK" if res.get("ok") else "400 Bad Request", cors=cors)

    if path in ("/api/owner/verify", "/api/owner/verify/") and method == "POST":
        body_json = _read_wsgi_json(environ)
        if _should_use_remote_vault():
            st, res = _proxy_remote_vault("POST", "/api/owner/verify", environ, body_json)
            return _json_response(start_response, res, status=st, cors=cors)
        pin = str(body_json.get("pin") or environ.get("HTTP_X_OWNER_PIN") or "").strip()
        if verify_pin(pin):
            return _json_response(start_response, {"ok": True, "unlocked": True}, cors=cors)
        return _json_response(start_response, {"ok": False, "unlocked": False, "error": "通行碼不正確，請重新輸入"}, status="401 Unauthorized", cors=cors)

    # 0b. Strictly Private Investment Portfolio & Trade Journal API (/api/portfolio — PIN Required!)
    if path in ("/api/portfolio", "/api/portfolio/"):
        body_json = _read_wsgi_json(environ, max_bytes=400_000) if method == "POST" else None
        if _should_use_remote_vault():
            st, res = _proxy_remote_vault(method, "/api/portfolio", environ, body_json if method == "POST" else None)
            return _json_response(start_response, res, status=st, cors=cors)
        allowed, err_obj = check_write_permission(environ, body_json, strict_private=True)
        if not allowed:
            return _json_response(start_response, err_obj, status="401 Unauthorized", cors=cors)
        try:
            if method == "POST":
                raw_p = body_json.get("portfolio") if isinstance(body_json, dict) and isinstance(body_json.get("portfolio"), dict) else (body_json or {})
                res = save_private_portfolio(raw_p)
            else:
                res = {"ok": True, "portfolio": load_private_portfolio()}
            return _json_response(start_response, res, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    # 1. Cross-Device Cloud Watchlist Prefs (Upstash Redis / Shared Cloud Sync — Protected when Owner PIN is set)
    if path in ("/api/prefs", "/api/prefs/"):
        try:
            if method == "POST":
                body_json = _read_wsgi_json(environ)
                owner_pin = (environ.get("HTTP_X_OWNER_PIN") or "").strip()
                if not _should_use_remote_vault():
                    allowed, err_obj = check_write_permission(environ, body_json, strict_private=False)
                    if not allowed:
                        return _json_response(start_response, err_obj, status="403 Forbidden", cors=cors)
                raw_prefs = body_json.get("prefs") if isinstance(body_json.get("prefs"), dict) else body_json
                res = save_cloud_prefs(raw_prefs, owner_pin=owner_pin)
                if isinstance(res, dict) and res.get("_http_status") == 403:
                    return _json_response(start_response, res, status="403 Forbidden", cors=cors)
            else:
                res = load_cloud_prefs()
            return _json_response(start_response, res, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    # 2. Universal 4-Market Stock Search API (TW / US / JP / KR)
    if path in ("/api/search", "/api/search/"):
        q = (qs.get("q", [""])[0] or "").strip()
        mkt = (qs.get("market", ["ALL"])[0] or "ALL").strip().upper()
        try:
            results = search_stocks(q, market=mkt, limit=18)
            return _json_response(start_response, {"ok": True, "query": q, "market": mkt, "results": results}, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    # 3. Live Watchlist Quotes + TW Institutional + Margin Maintenance API (No News -> Ultra-Fast)
    if path in ("/api/live", "/api/live/"):
        force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
        extra_stocks: List[Dict[str, Any]] = []
        if method == "POST":
            body_json = _read_wsgi_json(environ)
            if body_json.get("force"):
                force = True
            if isinstance(body_json.get("extra_stocks"), list):
                extra_stocks = body_json["extra_stocks"]
        elif qs.get("extra"):
            try:
                parsed = json.loads(qs["extra"][0])
                if isinstance(parsed, list):
                    extra_stocks = parsed
            except Exception:
                pass
        try:
            payload = build_live_payload(force=force, extra_stocks=extra_stocks)
            return _json_response(start_response, payload, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    # 4. Full MSBK Tri-Strategy Single-Stock Deep Analysis API (/api/stock?code=...)
    if path in ("/api/stock", "/api/stock/"):
        code = (qs.get("code", [""])[0] or qs.get("q", [""])[0] or "").strip()
        mkt = (qs.get("market", [""])[0] or "").strip().upper()
        force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
        try:
            res = analyze_tw_stock(code, force=force, market_hint=mkt)
            return _json_response(start_response, res, status="200 OK" if res.get("ok") else "400 Bad Request", cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    # 5. Lightweight Tri-Strategy Analyze API (/api/analyze?code=... backwards compatible)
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

    # 6. Top 10 Snapshot & Rescan
    if path in ("/api/core5", "/api/core5/"):
        force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
        try:
            from core5_engine import get_core5_radar
            res = get_core5_radar(force=force)
            return _json_response(start_response, res, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": f"核心五雄載入失敗：{e}"}, status="500 Internal Server Error", cors=cors)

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
            tz = datetime.timezone(datetime.timedelta(hours=8))
            now_str = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
            fresh = te.scan_market_top10(region, max_stocks=260 if os.environ.get("VERCEL") else 0)
            fresh["updated_at"] = now_str
            _RUNTIME_TOP10[region] = fresh
            cur = _load_top10_snapshot()
            cur["updated_at"] = now_str
            cur["source"] = "cloud-manual-rescan"
            try:
                snap_path = os.path.join(ROOT_DIR, "top10_snapshot.json")
                with open(snap_path, "w", encoding="utf-8") as f:
                    json.dump(cur, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            return _json_response(start_response, {"ok": True, "data": cur}, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": str(e)}, status="500 Internal Server Error", cors=cors)

    if path in ("/api/rescan-region", "/api/rescan-region/") and method == "POST":
        region = (qs.get("region", ["TW"])[0] or "TW").strip().upper()
        if region not in ("TW", "US", "JP"):
            region = "TW"
        try:
            from screener_engine import run_single_region_scan
            res = run_single_region_scan(region=region, max_workers=22)
            if res and res.get("ok"):
                _RUNTIME_REGION_CACHE[region] = res
            return _json_response(start_response, res, cors=cors)
        except Exception as e:
            return _json_response(start_response, {"ok": False, "error": f"雲端即時重掃失敗：{e}"}, status="500 Internal Server Error", cors=cors)

    if path in ("/api/trigger-screener", "/api/trigger-screener/"):
        source = (qs.get("source", [""])[0] or ("web" if method == "POST" else "cron")).strip()
        res = _trigger_github_screener(source=source)
        status_str = "200 OK" if res.get("ok") else ("503 Service Unavailable" if res.get("need_token") else "500 Internal Server Error")
        return _json_response(start_response, res, status=status_str, cors=cors)

    if path == "/daily_screener.json" and _RUNTIME_REGION_CACHE:
        merged = _load_merged_screener()
        if merged:
            return _json_response(start_response, merged, cors=cors)

    # 7. Static Pages & Assets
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
