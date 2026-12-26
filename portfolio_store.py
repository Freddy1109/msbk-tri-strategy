#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略 — 私人投資組合與交易日誌存取模組 (Private Portfolio & Trade Journal Store)
嚴格儲存在獨立 Upstash Redis Key (`msbk_private_portfolio_v1`)，
必須通過 `owner_auth.check_write_permission(..., strict_private=True)` 驗證主人通行碼後才可讀寫。
"""

import datetime
import json
import os
import time
from typing import Any, Dict, List

from prefs_store import load_cloud_json, save_cloud_json

PORTFOLIO_REDIS_KEY = "msbk_private_portfolio_v1"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_PORTFOLIO_PATH = os.path.join(BASE_DIR, ".private_portfolio.json")
TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))

VALID_TRACKS = ("策略一", "策略二", "策略三", "三軌共識", "基本面波段", "其他")


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def sanitize_portfolio(raw: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "holdings": [],
        "journal": [],
        "updated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if not isinstance(raw, dict):
        return out

    # 1. 現股持股清單（最多 80 筆）
    for h in (raw.get("holdings") or [])[:80]:
        if not isinstance(h, dict):
            continue
        code = str(h.get("code") or "").strip().upper()
        if not code:
            continue
        mkt = str(h.get("market") or "TW").strip().upper()
        if mkt not in ("TW", "US", "JP"):
            mkt = "TW"
        sym = str(h.get("symbol") or code).strip()
        if mkt == "TW" and "." not in sym:
            sym = f"{code}.TW"
        elif mkt == "JP" and "." not in sym:
            sym = f"{code}.T"
        shares = max(0.0, _safe_float(h.get("shares"), 0.0))
        cost = max(0.0, _safe_float(h.get("cost"), 0.0))
        if shares <= 0 or cost <= 0:
            continue
        track = str(h.get("track") or "三軌共識").strip()
        if track not in VALID_TRACKS:
            track = "其他"
        stop_custom = _safe_float(h.get("stop_price"), 0.0)
        out["holdings"].append({
            "id": str(h.get("id") or f"h_{int(time.time()*1000)}_{code}")[:48],
            "code": code,
            "symbol": sym,
            "market": mkt,
            "name": str(h.get("name") or code).strip()[:40],
            "shares": round(shares, 4),
            "cost": round(cost, 4),
            "buy_date": str(h.get("buy_date") or "")[:16],
            "track": track,
            "stop_price": round(stop_custom, 4) if stop_custom > 0 else None,
            "note": str(h.get("note") or "").strip()[:200],
        })

    # 2. 已實現交易日誌（最多 300 筆）
    for j in (raw.get("journal") or [])[:300]:
        if not isinstance(j, dict):
            continue
        code = str(j.get("code") or "").strip().upper()
        if not code:
            continue
        mkt = str(j.get("market") or "TW").strip().upper()
        if mkt not in ("TW", "US", "JP"):
            mkt = "TW"
        buy_px = max(0.0, _safe_float(j.get("buy_price"), 0.0))
        sell_px = max(0.0, _safe_float(j.get("sell_price"), 0.0))
        shares = max(0.0, _safe_float(j.get("shares"), 0.0))
        if buy_px <= 0 or sell_px <= 0:
            continue
        ret_pct = round((sell_px - buy_px) / buy_px * 100.0, 2)
        pnl = round((sell_px - buy_px) * shares, 2) if shares > 0 else 0.0
        track = str(j.get("track") or "三軌共識").strip()
        if track not in VALID_TRACKS:
            track = "其他"
        out["journal"].append({
            "id": str(j.get("id") or f"j_{int(time.time()*1000)}_{code}")[:48],
            "code": code,
            "market": mkt,
            "name": str(j.get("name") or code).strip()[:40],
            "track": track,
            "buy_date": str(j.get("buy_date") or "")[:16],
            "sell_date": str(j.get("sell_date") or datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d"))[:16],
            "buy_price": round(buy_px, 4),
            "sell_price": round(sell_px, 4),
            "shares": round(shares, 4),
            "ret_pct": ret_pct,
            "pnl": pnl,
            "tag": str(j.get("tag") or "").strip()[:30],
            "note": str(j.get("note") or "").strip()[:260],
        })

    out["journal"].sort(key=lambda x: str(x.get("sell_date") or ""), reverse=True)
    return out


def load_private_portfolio() -> Dict[str, Any]:
    cloud = load_cloud_json(PORTFOLIO_REDIS_KEY)
    if isinstance(cloud, dict):
        data = sanitize_portfolio(cloud)
        data["backend"] = "upstash-redis"
        return data
    if not os.environ.get("VERCEL") and os.path.isfile(LOCAL_PORTFOLIO_PATH):
        try:
            with open(LOCAL_PORTFOLIO_PATH, "r", encoding="utf-8") as f:
                data = sanitize_portfolio(json.load(f))
                data["backend"] = "local-file"
                return data
        except Exception:
            pass
    empty = sanitize_portfolio({})
    empty["backend"] = "empty"
    return empty


def save_private_portfolio(raw: Any) -> Dict[str, Any]:
    cleaned = sanitize_portfolio(raw)
    cloud_ok = save_cloud_json(PORTFOLIO_REDIS_KEY, cleaned)
    if not os.environ.get("VERCEL"):
        try:
            with open(LOCAL_PORTFOLIO_PATH, "w", encoding="utf-8") as f:
                json.dump(cleaned, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return {
        "ok": True,
        "cloud_saved": cloud_ok,
        "portfolio": cleaned,
    }
