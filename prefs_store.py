#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
跨裝置雲端自選設定存取模組 (Cross-Device Cloud Preferences Store)
支援：
1. Vercel Upstash Redis / Vercel KV (透過環境變數自動偵測，毫秒級雙向同步 iPhone <-> Mac)
2. 本機檔案備援 user_prefs.json (使用 live_server.py 本機啟動時自動跨視窗同步)
零外部套件依賴，完全使用 Python 標準函式庫 urllib.request。
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional, Tuple

PREFS_REDIS_KEY = "ai_supply_chain_user_prefs_v1"
REMOTE_PREFS_API = (os.environ.get("REMOTE_PREFS_API") or "https://ai-report-r46j.vercel.app/api/prefs").strip()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_PREFS_PATH = os.path.join(BASE_DIR, "user_prefs.json")

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE


def _get_redis_credentials() -> Tuple[str, str]:
    """自動相容 Vercel Marketplace Upstash Redis 與 Vercel KV 常見環境變數名稱"""
    url_candidates = (
        "KV_REST_API_URL",
        "UPSTASH_REDIS_REST_URL",
        "REDIS_REST_API_URL",
        "REDIS_REST_URL",
    )
    token_candidates = (
        "KV_REST_API_TOKEN",
        "UPSTASH_REDIS_REST_TOKEN",
        "REDIS_REST_API_TOKEN",
        "REDIS_REST_TOKEN",
    )
    url = ""
    token = ""
    for k in url_candidates:
        v = (os.environ.get(k) or "").strip().rstrip("/")
        if v:
            url = v
            break
    for k in token_candidates:
        v = (os.environ.get(k) or "").strip()
        if v:
            token = v
            break
    if url and token:
        return url, token

    # 動態偵測任何 Vercel Storage 自訂前綴 (例如 XXX_KV_REST_API_URL / XXX_UPSTASH_REDIS_REST_URL)
    for k, v in os.environ.items():
        val = (v or "").strip().rstrip("/")
        if not val.startswith("http"):
            continue
        if k.endswith("_REST_API_URL"):
            tok_key = k[:-4] + "_TOKEN"
            tok = (os.environ.get(tok_key) or "").strip()
            if tok:
                return val, tok
        elif k.endswith("_REDIS_REST_URL"):
            tok_key = k[:-4] + "_TOKEN"
            tok = (os.environ.get(tok_key) or "").strip()
            if tok:
                return val, tok
    return "", ""


def _redis_cmd(url: str, token: str, command: list, timeout: int = 5) -> Any:
    payload = json.dumps(command, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(str(data["error"]))
        return data.get("result") if isinstance(data, dict) else data


VALID_STOCK_BLOCKS = (
    "hero",
    "signal",
    "tri",
    "golden",
    "pillars",
    "score_trend",
    "chart",
    "rs",
    "detail",
    "risk",
    "valuation",
    "matrix",
)


def _sanitize_stock_layout(raw_sl: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw_sl, dict):
        return None
    valid_set = set(VALID_STOCK_BLOCKS)
    order: list = []
    seen = set()
    for x in (raw_sl.get("order") or []):
        s = str(x).strip()
        if s in valid_set and s not in seen:
            seen.add(s)
            order.append(s)
    for b in VALID_STOCK_BLOCKS:
        if b not in seen:
            order.append(b)
    hidden: list = []
    seen_h = set()
    for x in (raw_sl.get("hidden") or []):
        s = str(x).strip()
        if s in valid_set and s not in seen_h:
            seen_h.add(s)
            hidden.append(s)
    try:
        ts = int(raw_sl.get("updated_at") or int(time.time() * 1000))
    except (ValueError, TypeError):
        ts = int(time.time() * 1000)
    return {"order": order, "hidden": hidden, "updated_at": ts}


def sanitize_prefs(raw: Any) -> Dict[str, Any]:
    """清理並標準化四市場自選設定與 /stock 區塊排版格式"""
    base: Dict[str, Any] = {
        "hidden": {"TW": [], "US": [], "JP": [], "KR": []},
        "deleted": {"TW": [], "US": [], "JP": [], "KR": []},
        "custom": {"TW": [], "US": [], "JP": [], "KR": []},
        "order": {"TW": [], "US": [], "JP": [], "KR": []},
        "tw_sort": "msbk-desc",
        "intl_sort": "msbk-desc",
        "sort_pref_v": 2,
        "stock_layout": None,
        "updated_at": int(time.time() * 1000),
    }
    if not isinstance(raw, dict):
        return base

    for m in ("TW", "US", "JP", "KR"):
        for list_field in ("hidden", "deleted", "order"):
            arr = raw.get(list_field, {}).get(m) if isinstance(raw.get(list_field), dict) else None
            if isinstance(arr, list):
                seen = set()
                cleaned = []
                for x in arr[:200]:
                    s = str(x).strip()
                    if s and s not in seen:
                        seen.add(s)
                        cleaned.append(s)
                base[list_field][m] = cleaned

        c_arr = raw.get("custom", {}).get(m) if isinstance(raw.get("custom"), dict) else None
        if isinstance(c_arr, list):
            seen_c = set()
            cleaned_c = []
            for item in c_arr[:60]:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code", "")).strip()
                if not code or code in seen_c:
                    continue
                seen_c.add(code)
                entry: Dict[str, Any] = {
                    "code": code,
                    "symbol": str(item.get("symbol", code)).strip() or code,
                    "name": str(item.get("name", code)).strip() or code,
                    "market": m,
                }
                if item.get("tw_market"):
                    entry["tw_market"] = str(item["tw_market"]).strip().lower()
                if item.get("exchange"):
                    entry["exchange"] = str(item["exchange"]).strip()
                cleaned_c.append(entry)
            base["custom"][m] = cleaned_c

    try:
        spv = int(raw.get("sort_pref_v") or 1)
    except (ValueError, TypeError):
        spv = 1
    base["sort_pref_v"] = spv

    tw_sort = str(raw.get("tw_sort", "msbk-desc")).strip()
    if spv >= 2 and tw_sort in ("tri-desc", "msbk-desc", "pct-desc", "pct-asc", "inst-desc", "custom", "default"):
        base["tw_sort"] = "custom" if tw_sort == "default" else tw_sort
    elif spv < 2:
        base["tw_sort"] = "msbk-desc"

    intl_sort = str(raw.get("intl_sort", "msbk-desc")).strip()
    if spv >= 2 and intl_sort in ("tri-desc", "msbk-desc", "pct-desc", "pct-asc", "custom"):
        base["intl_sort"] = intl_sort
    elif spv < 2:
        base["intl_sort"] = "msbk-desc"
        base["sort_pref_v"] = 2

    sl = _sanitize_stock_layout(raw.get("stock_layout"))
    if sl is not None:
        base["stock_layout"] = sl

    try:
        ts = int(raw.get("updated_at") or 0)
        if ts > 0:
            base["updated_at"] = ts
    except (ValueError, TypeError):
        pass

    return base


def _remote_prefs_request(
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 6,
    owner_pin: str = "",
) -> Optional[Dict[str, Any]]:
    if not REMOTE_PREFS_API:
        return None
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"User-Agent": "msbk-tri-strategy-prefs-sync/1.0"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if owner_pin:
            headers["X-Owner-Pin"] = owner_pin
        req = urllib.request.Request(REMOTE_PREFS_API, data=data, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
    except urllib.error.HTTPError as he:
        try:
            parsed = json.loads(he.read().decode("utf-8"))
            if isinstance(parsed, dict):
                parsed["_http_status"] = he.code
                return parsed
        except Exception:
            pass
        return {"ok": False, "_http_status": he.code, "error": str(he)}
    except Exception:
        return None


def load_cloud_prefs() -> Dict[str, Any]:
    """讀取雲端 (Upstash Redis / 跨站共享雲端儲存 / 本機備援) 自選設定"""
    url, token = _get_redis_credentials()
    if url and token:
        try:
            raw_val = _redis_cmd(url, token, ["GET", PREFS_REDIS_KEY])
            prefs = None
            if isinstance(raw_val, str) and raw_val.strip():
                prefs = sanitize_prefs(json.loads(raw_val))
            elif isinstance(raw_val, dict):
                prefs = sanitize_prefs(raw_val)
            return {
                "ok": True,
                "cloud_enabled": True,
                "backend": "upstash-redis",
                "prefs": prefs,
            }
        except Exception as e:
            return {
                "ok": False,
                "cloud_enabled": True,
                "backend": "upstash-redis",
                "error": str(e),
                "prefs": None,
            }

    # 共享雲端同步（自動連線既有 Upstash Redis 端點，零設定即保留全部既有自選股並與晨報研究共用）
    remote = _remote_prefs_request("GET")
    if isinstance(remote, dict) and remote.get("ok") and remote.get("cloud_enabled"):
        rprefs = sanitize_prefs(remote.get("prefs")) if isinstance(remote.get("prefs"), dict) else None
        return {
            "ok": True,
            "cloud_enabled": True,
            "backend": "shared-cloud-redis",
            "prefs": rprefs,
        }

    # 非 Vercel 環境 (本機 server.py)：使用本機檔案備援
    if not os.environ.get("VERCEL"):
        prefs = None
        if os.path.isfile(LOCAL_PREFS_PATH):
            try:
                with open(LOCAL_PREFS_PATH, "r", encoding="utf-8") as f:
                    prefs = sanitize_prefs(json.load(f))
            except Exception:
                prefs = None
        return {
            "ok": True,
            "cloud_enabled": True,
            "backend": "local-file",
            "prefs": prefs,
        }

    return {
        "ok": True,
        "cloud_enabled": False,
        "backend": "none",
        "prefs": None,
    }


def save_cloud_prefs(raw_prefs: Any, owner_pin: str = "") -> Dict[str, Any]:
    """寫入自選設定或 /stock 區塊排版至雲端（自動保留另一端設定不互蓋）"""
    merged = raw_prefs
    if isinstance(raw_prefs, dict):
        is_layout_only = ("stock_layout" in raw_prefs) and ("custom" not in raw_prefs)
        missing_layout = ("stock_layout" not in raw_prefs)
        if is_layout_only or missing_layout:
            existing = (load_cloud_prefs().get("prefs") or {})
            if is_layout_only:
                merged = dict(existing)
                merged["stock_layout"] = raw_prefs.get("stock_layout")
                if not merged.get("updated_at"):
                    merged["updated_at"] = int(time.time() * 1000)
            elif missing_layout and existing.get("stock_layout"):
                merged = dict(raw_prefs)
                merged["stock_layout"] = existing.get("stock_layout")

    cleaned = sanitize_prefs(merged)
    url, token = _get_redis_credentials()
    if url and token:
        try:
            _redis_cmd(url, token, ["SET", PREFS_REDIS_KEY, json.dumps(cleaned, ensure_ascii=False)])
            return {
                "ok": True,
                "cloud_enabled": True,
                "backend": "upstash-redis",
                "prefs": cleaned,
            }
        except Exception as e:
            return {
                "ok": False,
                "cloud_enabled": True,
                "backend": "upstash-redis",
                "error": str(e),
            }

    # 共享雲端同步寫入
    remote = _remote_prefs_request("POST", {"prefs": cleaned}, owner_pin=owner_pin)
    if isinstance(remote, dict) and remote.get("_http_status") == 403:
        return remote
    if isinstance(remote, dict) and remote.get("ok") and remote.get("cloud_enabled"):
        return {
            "ok": True,
            "cloud_enabled": True,
            "backend": "shared-cloud-redis",
            "prefs": cleaned,
        }

    if not os.environ.get("VERCEL"):
        try:
            with open(LOCAL_PREFS_PATH, "w", encoding="utf-8") as f:
                json.dump(cleaned, f, ensure_ascii=False, indent=2)
            return {
                "ok": True,
                "cloud_enabled": True,
                "backend": "local-file",
                "prefs": cleaned,
            }
        except Exception as e:
            return {
                "ok": False,
                "cloud_enabled": False,
                "backend": "local-file",
                "error": str(e),
            }

    return {
        "ok": True,
        "cloud_enabled": False,
        "backend": "none",
        "prefs": cleaned,
    }


def load_cloud_json(key: str) -> Optional[Dict[str, Any]]:
    """從 Upstash Redis 讀取任意 JSON 快取物件（無綁定或失敗時靜默回傳 None）"""
    url, token = _get_redis_credentials()
    if not (url and token):
        return None
    try:
        raw_val = _redis_cmd(url, token, ["GET", key], timeout=3)
        if isinstance(raw_val, str) and raw_val.strip():
            parsed = json.loads(raw_val)
            return parsed if isinstance(parsed, dict) else None
        if isinstance(raw_val, dict):
            return raw_val
    except Exception:
        pass
    return None


def save_cloud_json(key: str, payload: Dict[str, Any]) -> bool:
    """寫入 JSON 快取物件至 Upstash Redis（無綁定或失敗時靜默回傳 False）"""
    url, token = _get_redis_credentials()
    if not (url and token):
        return False
    try:
        _redis_cmd(url, token, ["SET", key, json.dumps(payload, ensure_ascii=False)], timeout=3)
        return True
    except Exception:
        return False

