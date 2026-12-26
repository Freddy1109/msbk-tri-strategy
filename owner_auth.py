#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 跨站共用「主人通行碼（Owner PIN）」權限隔離模組
用途：
1. 讓分享給好友瀏覽的網站維持 100% 唯讀公開，防止訪客誤改雲端自選／財報／研究名單。
2. 嚴格鎖住私密個人資料（投資組合持股防守監控、現股交易日誌、私人 PWA 推播訂閱），未驗證通行碼絕不回傳任何私密資料。
3. 優先順序：Vercel 環境變數 `OWNER_PIN` > Upstash Redis 加密雜湊 (`msbk_owner_pin_cfg_v1`) > 本機 `.owner_pin.json`。
"""

import datetime
import hashlib
import hmac
import json
import os
import secrets
from typing import Any, Dict, Optional, Tuple

from prefs_store import load_cloud_json, save_cloud_json

PIN_REDIS_KEY = "msbk_owner_pin_cfg_v1"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_PIN_PATH = os.path.join(BASE_DIR, ".owner_pin.json")
TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))


def _hash_pin(pin: str, salt: str) -> str:
    raw = f"{salt}:{pin.strip()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _load_pin_record() -> Optional[Dict[str, Any]]:
    env_pin = (os.environ.get("OWNER_PIN") or "").strip()
    if env_pin:
        return {"source": "env", "env_pin": env_pin}
    cloud = load_cloud_json(PIN_REDIS_KEY)
    if isinstance(cloud, dict) and cloud.get("salt") and cloud.get("hash"):
        rec = dict(cloud)
        rec["source"] = "redis"
        return rec
    if not os.environ.get("VERCEL") and os.path.isfile(LOCAL_PIN_PATH):
        try:
            with open(LOCAL_PIN_PATH, "r", encoding="utf-8") as f:
                loc = json.load(f)
            if isinstance(loc, dict) and loc.get("salt") and loc.get("hash"):
                loc["source"] = "local"
                return loc
        except Exception:
            pass
    return None


def is_pin_configured() -> bool:
    return _load_pin_record() is not None


def verify_pin(candidate: str) -> bool:
    cand = str(candidate or "").strip()
    if not cand:
        return False
    rec = _load_pin_record()
    if not rec:
        return False
    if rec.get("source") == "env":
        return hmac.compare_digest(cand, str(rec["env_pin"]))
    expected = str(rec.get("hash") or "")
    actual = _hash_pin(cand, str(rec.get("salt") or ""))
    return hmac.compare_digest(actual, expected)


def extract_pin_from_wsgi(environ: Dict[str, Any], body_json: Optional[Dict[str, Any]] = None) -> str:
    pin = (environ.get("HTTP_X_OWNER_PIN") or "").strip()
    if not pin and isinstance(body_json, dict):
        pin = str(body_json.get("owner_pin") or body_json.get("pin") or "").strip()
    return pin


def get_owner_status(environ: Dict[str, Any]) -> Dict[str, Any]:
    rec = _load_pin_record()
    configured = rec is not None
    pin = extract_pin_from_wsgi(environ)
    unlocked = verify_pin(pin) if configured else False
    return {
        "ok": True,
        "pin_configured": configured,
        "unlocked": unlocked,
        "source": (rec or {}).get("source", "none"),
    }


def setup_or_change_pin(new_pin: str, current_pin: str = "") -> Dict[str, Any]:
    np = str(new_pin or "").strip()
    if len(np) < 4 or len(np) > 24:
        return {"ok": False, "error": "主人通行碼請設定 4～24 碼（數字或英數皆可）"}

    rec = _load_pin_record()
    if rec is not None:
        if rec.get("source") == "env":
            return {"ok": False, "error": "目前已由 Vercel 環境變數 OWNER_PIN 鎖定，請直接至 Vercel 修改"}
        if not verify_pin(current_pin):
            return {"ok": False, "error": "原通行碼不正確，無法變更"}

    salt = secrets.token_hex(16)
    payload = {
        "salt": salt,
        "hash": _hash_pin(np, salt),
        "updated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
    }
    cloud_ok = save_cloud_json(PIN_REDIS_KEY, payload)
    if os.environ.get("VERCEL") and not cloud_ok:
        return {
            "ok": False,
            "pin_configured": False,
            "unlocked": False,
            "cloud_saved": False,
            "error": "雲端資料庫（Upstash Redis）寫入失敗，請確認儲存庫連線狀態後再試。",
        }
    if not os.environ.get("VERCEL"):
        try:
            with open(LOCAL_PIN_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return {
        "ok": True,
        "pin_configured": True,
        "unlocked": True,
        "cloud_saved": cloud_ok,
        "message": "主人通行碼已設定完成並同步至三站共用雲端！訪客將自動進入唯讀保護模式。",
    }


def check_write_permission(
    environ: Dict[str, Any],
    body_json: Optional[Dict[str, Any]] = None,
    strict_private: bool = False,
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    權限檢查：
    - strict_private=True（私密投資組合、私人推播訂閱）：即使尚未設定 PIN 也拒絕存取，要求先設 PIN 確保零外洩。
    - strict_private=False（共用清單防誤改）：尚未設定 PIN 前允許相容舊行為；一旦設定 PIN 後必須帶正確 X-Owner-Pin。
    """
    configured = is_pin_configured()
    if not configured:
        if strict_private:
            return False, {
                "ok": False,
                "need_setup": True,
                "locked": True,
                "error": "為確保您的投資組合完全隱私，請先設定一組 4～12 碼「主人通行碼」再啟用雲端同步。",
            }
        return True, None

    pin = extract_pin_from_wsgi(environ, body_json)
    if verify_pin(pin):
        return True, None

    return False, {
        "ok": False,
        "locked": True,
        "error": "🔒 目前為分享唯讀模式（如需修改名單、送出研究或檢視私人投資組合，請先點「🔑 主人鎖」輸入通行碼）。",
    }
