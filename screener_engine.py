#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK V8.1 台股全市場盤前掃描引擎 (Pre-Market Buy Green-Light Screener)
--------------------------------------------------------------------
1. 從證交所 (TWSE STOCK_DAY_ALL) 與櫃買中心 (TPEx Mainboard OpenAPI) 一次抓取全市場最新收盤與成交量值，
   自動過濾出流動性達標之上市（≥500張＆≥5,000萬）與上櫃（≥500張＆≥3,000萬）活躍個股（約 500+ 檔，涵蓋全市場 >92% 成交額）。
2. 共用 stock_signal_engine.py 完全相同的 MSBK V8.1 六大構面評分、A/B/C/D 矩陣、
   黃金四道濾網（大盤季線鎖 × ≤2ATR不追高 × A格≥70分 × 融資維持率排雷燈）與 3 秒買賣燈號邏輯。
3. 產出精簡版 daily_screener.json，供 /screener 頁面於每日開盤前（08:10）、尾盤前（13:00）與盤後（22:20）秒開瀏覽。
"""

import concurrent.futures
import datetime
import gzip
import json
import math
import os
import sys
import time
import urllib.request
import zlib
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from market_data_engine import (
    HEADERS,
    JP_AI_LIST,
    SSL_CONTEXT,
    TOP10_CONFIG,
    TW_WATCHLIST,
    TZ_TAIPEI,
    _http_get_json,
    _parse_roc_date,
    _safe_float,
)
from global_universe import JP_UNIVERSE, US_ETF_UNIVERSE, US_UNIVERSE
from fundamental_engine import fetch_company_profile, fetch_stock_fundamentals
from stock_signal_engine import (
    _fetch_benchmarks,
    _fetch_benchmarks_by_region,
    _fetch_margin_monitor,
    _summarize_index_metrics,
    analyze_tw_stock,
)

OUTPUT_FILE = os.path.join(BASE_DIR, "daily_screener.json")

CORE_ETFS = [
    ("0050", "元大台灣50"),
    ("006208", "富邦台50"),
    ("0052", "富邦科技"),
    ("0056", "元大高股息"),
    ("00878", "國泰永續高股息"),
    ("00919", "群益台灣精選高息"),
    ("00713", "元大台灣高息低波"),
    ("00757", "統一FANG+"),
    ("00881", "國泰台灣科技龍頭"),
    ("00631L", "元大台灣50正2"),
    ("00679B", "元大美債20年"),
    ("00687B", "國泰20年美債"),
    ("00937B", "群益ESG投等債20+"),
]


def _is_tw_etf(code: str, name: str = "") -> bool:
    """判斷是否為台股掛牌 ETF（自動排除反向型反1/反2與 ETN 02xxxx）。"""
    c = (code or "").strip().upper()
    nm = (name or "").strip()
    if not (c.startswith("00") and 4 <= len(c) <= 6):
        return False
    if c.endswith("R") or any(k in nm for k in ("反1", "反2", "反向")):
        return False
    return True


def _classify_tw_etf(code: str, name: str = "") -> str:
    """將台股 ETF 依波動與資產特性分為 5 大類，供 ETF 雷達專區一鍵篩選。"""
    c = (code or "").strip().upper()
    nm = (name or "").strip().upper()
    if c.endswith("L") or "正2" in nm:
        return "正向2倍"
    if c.endswith("B") or c.endswith("U") or any(
        k in nm for k in ("債", "公債", "公司債", "金融債", "投等", "美債", "黃金", "白銀", "原油", "布蘭特", "期元大", "期街口", "期富邦")
    ):
        return "債券/商品"
    if any(k in nm for k in ("高股息", "高息", "優息", "息收", "股利", "永續高", "高填息", "股息")):
        return "高股息"
    if c.endswith("A") or any(
        k in nm for k in ("科技", "半導體", "5G", "AI", "電動車", "晶片", "關鍵", "FANG", "費半", "那斯達克", "納斯達克", "NASDAQ", "通訊", "生技", "金融", "綠能", "太空", "機器人", "主動", "航運", "軍工", "資安", "網路", "數據", "電力", "雲端", "能源", "防衛", "軟體")
    ):
        return "科技/主題"
    return "市值/海外"


def _etf_sort_key(r: Dict[str, Any], region: str = "TW"):
    """
    ETF 雷達雙市場專屬定位排序：
    - 🇺🇸 美股 ETF（華爾街資金流向雷達）：不卡燈號分層，直接依「資金流向強度 flow_score」高→低排序
      （60% 20日相對 S&P500 RS ＋ 25% 5日短線加速 RS ＋ 15% 60日季趨勢），1 秒看出熱錢湧入哪個產業。
    - 🇹🇼 台股 ETF（報酬率最大化）：依 12 年官方還原回測三冠王，燈號優先（🟢綠燈→🟠過熱→⭐強勢→🔵試單）
      → 同燈號內按「雙動能（20日RS＋60日漲幅）」高→低排序（含正2年化 20.43%／CP 0.870）。
    """
    if region == "US":
        fl = r.get("flow_score") if r.get("flow_score") is not None else -999.0
        rs20 = r.get("rs20_twii") if r.get("rs20_twii") is not None else -999.0
        return (0, -fl, -rs20, -(r.get("score") or 0))

    lamp = r.get("lamp")
    is_strong = r.get("matrix_code") == "A" and (r.get("score") or 0) >= 70
    if lamp == "buy":
        tier = 0
    elif lamp == "hold_no_chase":
        tier = 1
    elif is_strong:
        tier = 2
    elif lamp == "trial":
        tier = 3
    elif lamp == "wait":
        tier = 4
    else:
        tier = 5

    dm = r.get("etf_dual_mom") if r.get("etf_dual_mom") is not None else -999.0
    return (tier, -dm, -(r.get("score") or 0), -(r.get("turnover_m") or 0))

CLOUD_PREFS_URL = os.environ.get("CLOUD_PREFS_URL", "https://ai-report-r46j.vercel.app/api/prefs")


def _fetch_user_custom_watchlist() -> Dict[str, List[Dict[str, Any]]]:
    """讀取使用者雲端自選股（TW / US / JP），確保所有新增自選股在每日掃描中皆有燈號。"""
    out: Dict[str, List[Dict[str, Any]]] = {"TW": [], "US": [], "JP": []}
    try:
        raw = _http_get_json(CLOUD_PREFS_URL, timeout=6, retries=0)
        custom = ((raw or {}).get("prefs") or {}).get("custom") or {}
        for m in ("TW", "US", "JP"):
            arr = custom.get(m) or []
            if isinstance(arr, list):
                out[m] = [x for x in arr if isinstance(x, dict) and (x.get("symbol") or x.get("code"))]
    except Exception:
        pass
    return out


def _fetch_open_api_json(url: str, label: str, timeout: int = 28, retries: int = 2) -> List[Dict[str, Any]]:
    """抓取證交所／櫃買中心大型 OpenAPI JSON（支援 gzip 壓縮、較長跨海逾時與自動重試，失敗回傳空陣列不中斷全流程）。"""
    req_headers = dict(HEADERS)
    req_headers["Accept-Encoding"] = "gzip, deflate"
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, context=SSL_CONTEXT, timeout=timeout) as resp:
                raw = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    raw = gzip.decompress(raw)
                elif "deflate" in enc:
                    raw = zlib.decompress(raw)
                data = json.loads(raw.decode("utf-8"))
                if isinstance(data, list) and data:
                    return data
                return []
        except Exception as e:
            last_err = e
            if attempt < retries:
                wait_sec = 1.5 * (attempt + 1)
                print(f"[Screener] {label} OpenAPI attempt {attempt + 1} failed ({e}), retrying in {wait_sec:.1f}s...")
                time.sleep(wait_sec)
    print(f"[Screener] Warning: {label} OpenAPI unavailable after {retries + 1} attempts ({last_err}); using cached universe fallback.")
    return []


def _load_cached_tw_fallback(
    target_market: str,
    exclude_codes: set,
    watch_codes: set,
    etf_codes: set,
) -> Dict[str, Dict[str, Any]]:
    """當證交所或櫃買中心 OpenAPI 暫時維護／跨海逾時時，從上次成功的 daily_screener.json 補回該市場標的清單（K 棒仍由 Yahoo 即時抓取）。"""
    fallback: Dict[str, Dict[str, Any]] = {}
    is_otc = target_market == "otc"
    suffix = ".TWO" if is_otc else ".TW"
    exch_label = "上櫃" if is_otc else "上市"

    prev_data: Dict[str, Any] = {}
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                prev_data = json.load(f) or {}
        except Exception:
            prev_data = {}

    # 1. 先從上次各榜單取得完整名稱、ETF 分類與參考成交額（同時記錄另一市場代碼避免雙斷線時誤歸類）
    other_market = "tse" if is_otc else "otc"
    known_other: set = {w["code"] for w in TW_WATCHLIST if w.get("market") == other_market}
    for bucket in ("green_buy", "strong_candidates", "overheat_hold", "trial_watch", "margin_alerts", "etf_radar"):
        for r in (prev_data.get(bucket) or []):
            if not isinstance(r, dict):
                continue
            code = str(r.get("code") or "").strip()
            if not code:
                continue
            if r.get("tw_market") == other_market:
                known_other.add(code)
                continue
            if code in exclude_codes or code in fallback:
                continue
            if r.get("tw_market") != target_market:
                continue
            name = str(r.get("name") or code).strip()
            is_etf = bool(r.get("is_etf")) or _is_tw_etf(code, name)
            fallback[code] = {
                "info": {
                    "code": code,
                    "symbol": f"{code}{suffix}",
                    "name": name,
                    "tw_market": target_market,
                    "exchange": exch_label,
                },
                "is_etf": is_etf,
                "etf_cat": str(r.get("etf_cat") or (_classify_tw_etf(code, name) if is_etf else "")),
                "turnover_m": float(r.get("turnover_m") or 0.0),
                "official_bar": None,
            }

    # 2. 補齊上次 by_code 中其餘屬於該市場的台股標的（排除另一市場全體代碼與美/日股代碼）
    prev_by_code = prev_data.get("by_code") or {}
    intl_codes: set = set()
    for reg in ("US", "JP"):
        reg_obj = (prev_data.get("intl") or {}).get(reg) or {}
        for bk in ("green_buy", "strong_candidates", "overheat_hold", "trial_watch", "etf_radar"):
            for r in (reg_obj.get(bk) or []):
                if isinstance(r, dict) and r.get("code"):
                    intl_codes.add(str(r["code"]).strip())
    for raw_code in prev_by_code.keys():
        code = str(raw_code).strip()
        if not code or code in exclude_codes or code in known_other or code in fallback or code in intl_codes:
            continue
        is_tw_num = (len(code) == 4 and code.isdigit()) or _is_tw_etf(code)
        if not is_tw_num:
            continue
        is_etf = _is_tw_etf(code)
        fallback[code] = {
            "info": {
                "code": code,
                "symbol": f"{code}{suffix}",
                "name": code,
                "tw_market": target_market,
                "exchange": exch_label,
            },
            "is_etf": is_etf,
            "etf_cat": _classify_tw_etf(code, "") if is_etf else "",
            "turnover_m": 0.0,
            "official_bar": None,
        }

    # 3. 確保自選股與核心 ETF 必在清單中
    wl_by_code = {w["code"]: w for w in TW_WATCHLIST if w.get("market") == target_market}
    for code, w in wl_by_code.items():
        if code not in exclude_codes and code not in fallback:
            fallback[code] = {
                "info": {
                    "code": code,
                    "symbol": f"{code}{suffix}",
                    "name": w.get("name") or code,
                    "tw_market": target_market,
                    "exchange": exch_label,
                },
                "is_etf": False,
                "etf_cat": "",
                "turnover_m": 0.0,
                "official_bar": None,
            }
    if not is_otc:
        for code, nm in CORE_ETFS:
            if code not in exclude_codes and code not in fallback:
                fallback[code] = {
                    "info": {
                        "code": code,
                        "symbol": f"{code}.TW",
                        "name": nm,
                        "tw_market": "tse",
                        "exchange": "上市",
                    },
                    "is_etf": True,
                    "etf_cat": _classify_tw_etf(code, nm),
                    "turnover_m": 0.0,
                    "official_bar": None,
                }
    for code in watch_codes:
        if code and code not in exclude_codes and code not in fallback and code not in etf_codes:
            # 未知歸屬的雲端自選股：僅當對應市場缺少時由 fallback 補上
            if (is_otc and code not in wl_by_code) or (not is_otc):
                fallback[code] = {
                    "info": {
                        "code": code,
                        "symbol": f"{code}{suffix}",
                        "name": code,
                        "tw_market": target_market,
                        "exchange": exch_label,
                    },
                    "is_etf": _is_tw_etf(code),
                    "etf_cat": _classify_tw_etf(code, "") if _is_tw_etf(code) else "",
                    "turnover_m": 0.0,
                    "official_bar": None,
                }
    return fallback


def _fetch_twse_mi_index_backup(timeout: int = 22) -> List[Dict[str, Any]]:
    """
    證交所主站備援通道（MI_INDEX ALLBUT0999）：
    當海外雲端機房連 openapi.twse.com.tw 逾時或空回應時，自動改抓證交所主站每日收盤行情，
    並轉成與 STOCK_DAY_ALL 完全一致的 dict 格式，確保 390+ 檔上市股皆有官方當日收盤補棒。
    """
    url = "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?type=ALLBUT0999&response=json"
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
                "Accept": "application/json, text/plain, */*",
            },
        )
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8", errors="ignore"))
        if not isinstance(raw, dict) or raw.get("stat") != "OK":
            return []
        d_raw = str(raw.get("date") or "").strip()
        roc_date = ""
        if len(d_raw) == 8 and d_raw.isdigit():
            roc_y = int(d_raw[:4]) - 1911
            roc_date = f"{roc_y:03d}{d_raw[4:8]}"
        tbl = None
        for tb in (raw.get("tables") or []):
            if "每日收盤行情" in str(tb.get("title") or "") and tb.get("data"):
                tbl = tb
                break
        if not tbl:
            return []
        out: List[Dict[str, Any]] = []
        for row in tbl["data"]:
            if not isinstance(row, list) or len(row) < 9:
                continue
            code = str(row[0] or "").strip()
            if not code:
                continue
            out.append({
                "Code": code,
                "Name": str(row[1] or "").strip(),
                "TradeVolume": str(row[2] or "").replace(",", "").strip(),
                "TradeValue": str(row[4] or "").replace(",", "").strip(),
                "OpeningPrice": str(row[5] or "").replace(",", "").strip(),
                "HighestPrice": str(row[6] or "").replace(",", "").strip(),
                "LowestPrice": str(row[7] or "").replace(",", "").strip(),
                "ClosingPrice": str(row[8] or "").replace(",", "").strip(),
                "Date": roc_date,
            })
        if out:
            print(f"[Screener] TWSE MI_INDEX backup succeeded: {len(out)} rows (date={d_raw})")
        return out
    except Exception as e:
        print(f"[Screener] TWSE MI_INDEX backup failed: {e}")
        return []


def _discover_liquid_universe(extra_tw_codes: Optional[set] = None) -> List[Dict[str, Any]]:
    """從 TWSE / TPEx 官方 OpenAPI 取得全市場活躍上市櫃普通股清單與當日官方收盤 K 棒（具跨海重試與證交所主站備援）。"""
    twse_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    tpex_url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f_tw = ex.submit(_fetch_open_api_json, twse_url, "TWSE", 28, 2)
        f_otc = ex.submit(_fetch_open_api_json, tpex_url, "TPEx", 28, 2)
        tw_rows = f_tw.result() or []
        otc_rows = f_otc.result() or []

    if len(tw_rows) < 500:
        print(f"[Screener] TWSE OpenAPI returned {len(tw_rows)} rows; trying TWSE MI_INDEX main-site backup...")
        bak_tw = _fetch_twse_mi_index_backup(timeout=24)
        if len(bak_tw) > len(tw_rows):
            tw_rows = bak_tw

    all_twse_codes = {str(r.get("Code") or "").strip() for r in tw_rows if r.get("Code")}
    all_otc_codes = {str(r.get("SecuritiesCompanyCode") or "").strip() for r in otc_rows if r.get("SecuritiesCompanyCode")}

    watch_codes = {w["code"] for w in TW_WATCHLIST if w.get("market") in ("tse", "otc")}
    if extra_tw_codes:
        watch_codes.update(extra_tw_codes)
    etf_codes = {c for c, _ in CORE_ETFS}

    universe: Dict[str, Dict[str, Any]] = {}

    # 1. 上市 TWSE
    for r in tw_rows:
        code = str(r.get("Code") or "").strip()
        name = str(r.get("Name") or "").strip()
        if not code:
            continue
        is_common = len(code) == 4 and code.isdigit() and not code.startswith("00")
        is_etf = _is_tw_etf(code, name)
        is_force = code in watch_codes or code in etf_codes
        if not (is_common or is_etf or is_force):
            continue

        vol_shares = _safe_float(r.get("TradeVolume")) or 0.0
        val_ntd = _safe_float(r.get("TradeValue")) or 0.0
        c = _safe_float(r.get("ClosingPrice"))
        if not c or c <= 0:
            continue
        # 流動性門檻：普通股 ≥ 500 張＆≥ 5,000 萬；ETF ≥ 1,000 張＆≥ 3,000 萬（自選清單與核心 ETF 例外納入）
        if not is_force:
            if is_etf:
                if vol_shares < 1_000_000 or val_ntd < 30_000_000:
                    continue
            elif vol_shares < 500_000 or val_ntd < 50_000_000:
                continue

        d_iso = _parse_roc_date(str(r.get("Date") or ""))
        o = _safe_float(r.get("OpeningPrice")) or c
        h = _safe_float(r.get("HighestPrice")) or max(o, c)
        l = _safe_float(r.get("LowestPrice")) or min(o, c)
        universe[code] = {
            "info": {
                "code": code,
                "symbol": f"{code}.TW",
                "name": name or code,
                "tw_market": "tse",
                "exchange": "上市",
            },
            "is_etf": is_etf,
            "etf_cat": _classify_tw_etf(code, name) if is_etf else "",
            "turnover_m": round(val_ntd / 1_000_000.0, 1),
            "official_bar": {
                "date": d_iso,
                "open": o,
                "high": max(h, o, c),
                "low": min(l, o, c),
                "close": c,
                "volume_shares": vol_shares,
            } if d_iso else None,
        }

    # 2. 上櫃 TPEx
    for r in otc_rows:
        code = str(r.get("SecuritiesCompanyCode") or "").strip()
        name = str(r.get("CompanyName") or "").strip()
        if not code or code in universe:
            continue
        is_common = len(code) == 4 and code.isdigit() and not code.startswith("00")
        is_etf = _is_tw_etf(code, name)
        is_force = code in watch_codes or code in etf_codes
        if not (is_common or is_etf or is_force):
            continue

        vol_shares = _safe_float(r.get("TradingShares")) or 0.0
        val_ntd = _safe_float(r.get("TransactionAmount")) or 0.0
        c = _safe_float(r.get("Close"))
        if not c or c <= 0:
            continue
        # 流動性門檻：上櫃普通股 ≥ 500 張＆≥ 3,000 萬；上櫃 ETF（多為債券 ETF）≥ 1,000 張＆≥ 3,000 萬
        if not is_force:
            if is_etf:
                if vol_shares < 1_000_000 or val_ntd < 30_000_000:
                    continue
            elif vol_shares < 500_000 or val_ntd < 30_000_000:
                continue

        d_iso = _parse_roc_date(str(r.get("Date") or ""))
        o = _safe_float(r.get("Open")) or c
        h = _safe_float(r.get("High")) or max(o, c)
        l = _safe_float(r.get("Low")) or min(o, c)
        universe[code] = {
            "info": {
                "code": code,
                "symbol": f"{code}.TWO",
                "name": name or code,
                "tw_market": "otc",
                "exchange": "上櫃",
            },
            "is_etf": is_etf,
            "etf_cat": _classify_tw_etf(code, name) if is_etf else "",
            "turnover_m": round(val_ntd / 1_000_000.0, 1),
            "official_bar": {
                "date": d_iso,
                "open": o,
                "high": max(h, o, c),
                "low": min(l, o, c),
                "close": c,
                "volume_shares": vol_shares,
            } if d_iso else None,
        }

    # 備援：若單一交易所 OpenAPI 暫時維護／逾時，自動從上次掃描清單補齊，避免整包工作流失敗
    if not tw_rows:
        fb_tw = _load_cached_tw_fallback("tse", all_otc_codes | set(universe.keys()), watch_codes, etf_codes)
        universe.update(fb_tw)
        print(f"[Screener] Restored {len(fb_tw)} TWSE stocks from cached universe fallback.")
    if not otc_rows:
        fb_otc = _load_cached_tw_fallback("otc", all_twse_codes | set(universe.keys()), watch_codes, etf_codes)
        universe.update(fb_otc)
        print(f"[Screener] Restored {len(fb_otc)} TPEx stocks from cached universe fallback.")

    # 按成交金額由大到小排序（優先掃描市場最熱門焦點股）
    items = list(universe.values())
    items.sort(key=lambda x: x["turnover_m"], reverse=True)
    return items


def _compact_row(
    res: Dict[str, Any],
    turnover_m: float,
    is_custom: bool = False,
    is_etf: bool = False,
    etf_cat: str = "",
) -> Dict[str, Any]:
    st = res["stock"]
    sc = res["score"]
    mx = res["matrix"]
    ts = res["trade_signal"]
    ind = res["indicators"]
    mt = res["market_table"]
    mc = res["margin_chip"]
    rk = res["risk"]
    gf = res["golden_filters"]
    sa = res.get("signal_age") or {}
    gates = {g["key"]: g["passed"] for g in gf["gates"]}
    region = st.get("region", "TW")

    # 若為美/日股未傳入 turnover_m，依最新收盤價與成交量估算日成交額（百萬原幣）
    if turnover_m <= 0:
        vol_div = 10000.0 if region == "US" else 1000.0
        est_shares = float(st.get("volume_lots") or 0.0) * vol_div
        turnover_m = round(est_shares * float(st.get("close") or 0.0) / 1e6, 1)

    # 明確標註為何在強勢候選但非正式綠燈
    if ts["lamp"] == "buy":
        status_note = "🟢 濾網全過・正式買進綠燈" if region != "TW" else "🟢 四關全過・正式買進綠燈"
    elif mx["code"] == "A" and sc["total"] >= 70 and gates.get("margin_chip", True):
        missing = []
        if not gates.get("market_ma60", True):
            b1_nm = mt.get("bench1_name") or "大盤"
            missing.append(f"{b1_nm}在 MA60 季線下")
        if not gates.get("overheat_atr", True):
            missing.append(f"短線過熱 +{ind['dist_ma20_atr']} ATR")
        status_note = "⏳ 個股已達標，僅因：" + "、".join(missing) if missing else ts["label"]
    else:
        status_note = ts["label"]

    # 1,340 檔全市場 26 年實證挑股因子：
    # - 🇹🇼 台股 574 檔冠軍：距月線最近 (dist_ma20_atr 低→高，年化 23.35%、Calmar 0.614)
    # - 🇺🇸 美股 537 檔冠軍：強勢剛起漲 rs_fresh_score (20日 RS 50% × 剛起漲 50%，年化 25.05%、PF 2.43)
    # - 🇯🇵 日股 229 檔冠軍：20日 RS 高→低 (波段 8.18% / 中短線 9.94% 雙冠)
    rs_v = mt["rs"]["vs_twii_20d"] if mt["rs"]["vs_twii_20d"] is not None else 0.0
    rs5_v = mt["rs"].get("vs_twii_5d")
    ret_60d = mt["stock"].get("ret_60d")
    etf_dual_mom = round(0.5 * float(rs_v) + 0.5 * (float(ret_60d) / 2.5), 2) if ret_60d is not None else round(float(rs_v), 2)
    # 華爾街資金流向強度：20日相對大盤RS(60%) ＋ 5日短線加速RS×2(25%) ＋ 60日趨勢÷2.5(15%)
    flow_score = round(
        0.60 * float(rs_v)
        + 0.25 * (float(rs5_v) * 2.0 if rs5_v is not None else float(rs_v))
        + 0.15 * (float(ret_60d) / 2.5 if ret_60d is not None else float(rs_v)),
        2,
    )
    atr_d = ind["dist_ma20_atr"] if ind["dist_ma20_atr"] is not None else 2.5
    ed_v = sa.get("elapsed_days") if (sa.get("active") and sa.get("elapsed_days") is not None) else 20
    rs_norm = max(0.0, min(1.0, float(rs_v) / 25.0))
    atr_norm = max(0.0, min(1.0, 1.0 - max(0.0, float(atr_d)) / 2.0))
    fresh_norm = max(0.0, min(1.0, 1.0 - min(max(0, int(ed_v)), 20) / 20.0))
    rs_atr_score = round((0.5 * rs_norm + 0.5 * atr_norm) * 100.0, 1)
    rs_fresh_score = round((0.5 * rs_norm + 0.5 * fresh_norm) * 100.0, 1)

    # 輔助綜合分數（距月線近 45% × 訊號剛起漲 35% × 主流成交額 20%）
    atr_pts = max(0.0, 45.0 * (1.0 - max(0.0, float(atr_d)) / 2.5))
    fresh_pts = max(0.0, 35.0 * (1.0 - min(max(0, int(ed_v)), 20) / 20.0))
    liq_pts = min(20.0, max(0.0, (math.log10(max(float(turnover_m or 30.0), 30.0)) - 1.48) / 2.22 * 20.0))
    pick_score = round(atr_pts + fresh_pts + liq_pts, 1)

    ma47_val = ind["ma47"]
    above_ma47 = bool(ma47_val is not None and st["close"] is not None and float(st["close"]) >= float(ma47_val))
    dist_ma47_pct = (
        round((float(st["close"]) - float(ma47_val)) / float(ma47_val) * 100.0, 2)
        if (ma47_val and float(ma47_val) > 0 and st["close"] is not None)
        else None
    )
    cs = res.get("chase_signal") or {}
    kc = res.get("kc_signal") or {}
    tri = res.get("tri") or {}
    s2_obj = tri.get("strategy2") or {}
    s3_obj = tri.get("strategy3") or {}

    return {
        "region": region,
        "currency": st.get("currency", "TWD"),
        "is_custom": is_custom,
        "is_etf": is_etf,
        "etf_cat": etf_cat,
        "code": st["code"],
        "name": st["name"],
        "exchange": st["exchange"],
        "tw_market": st["tw_market"],
        "date": st["date"],
        "close": st["close"],
        "change_pct": st["change_pct"],
        "volume_lots": st["volume_lots"],
        "turnover_m": turnover_m,
        "score": sc["total"],
        "rs_atr_score": rs_atr_score,
        "rs_fresh_score": rs_fresh_score,
        "pick_score": pick_score,
        "grade": sc["grade"]["label"],
        "matrix_code": mx["code"],
        "matrix_title": mx["title"],
        "lamp": ts["lamp"],
        "lamp_emoji": ts["emoji"],
        "lamp_label": ts["label"],
        "status_note": status_note,
        "k_name": res["k_candle"]["name"],
        "k_tag": res["k_candle"]["tag"],
        "rs20_twii": mt["rs"]["vs_twii_20d"],
        "rs5_twii": rs5_v,
        "rs20_twoii": mt["rs"]["vs_twoii_20d"],
        "ret_20d": mt["stock"]["ret_20d"],
        "ret_60d": ret_60d,
        "etf_dual_mom": etf_dual_mom,
        "flow_score": flow_score,
        "dist_ma20_atr": ind["dist_ma20_atr"],
        "rvol20": ind["rvol20"],
        "obv_label": ind["obv"]["label"],
        "vp_side": ind["vp120"].get("side_label") if ind["vp120"].get("available") else "--",
        "ma20": ind["ma20"],
        "ma47": ind["ma47"],
        "above_ma47": above_ma47,
        "dist_ma47_pct": dist_ma47_pct,
        "chase_status": cs.get("status", "na"),
        "chase_badge": cs.get("badge", ""),
        "chase_trigger": cs.get("trigger", ""),
        "chase_detail": cs.get("detail", ""),
        "overheat_streak": cs.get("overheat_streak", 0),
        "breakout_120": bool(cs.get("breakout_120")),
        "kc_ignited": bool(kc.get("ignited")),
        "kc_status": kc.get("status", "na"),
        "kc_badge": kc.get("badge", ""),
        "kc_upper_15": kc.get("upper_15"),
        "kc_lower_15": kc.get("lower_15"),
        "kc_dist_atr": kc.get("dist_atr"),
        "kc_gap_pct": kc.get("gap_to_15_pct"),
        "stop_label": rk["stop_label"],
        "stop_price": rk["stop_price"],
        "margin_mr": mc.get("mr") if mc.get("available") else None,
        "margin_mc": mc.get("mc") if mc.get("available") else None,
        "margin_ssr": mc.get("ssr") if mc.get("available") else None,
        "margin_badge": mc.get("badge", "--"),
        "gates_passed": sum(1 for v in gates.values() if v),
        "gates": gates,
        "signal_active": bool(sa.get("active")),
        "elapsed_days": sa.get("elapsed_days"),
        "s2_score": s2_obj.get("score"),
        "s2_lamp": s2_obj.get("lamp_code"),
        "s2_lamp_label": s2_obj.get("lamp"),
        "s2_k": s2_obj.get("v81_k"),
        "s2_sc_code": s2_obj.get("signal_candle_code"),
        "s2_sc_label": s2_obj.get("signal_candle"),
        "s2_obv_state": s2_obj.get("obv_state"),
        "s2_obv_val": s2_obj.get("obv_value"),
        "s2_vol_label": s2_obj.get("vol_label"),
        "s3_score": s3_obj.get("score"),
        "s3_base": s3_obj.get("base_blend"),
        "s3_lamp": s3_obj.get("lamp_code"),
        "s3_lamp_label": s3_obj.get("lamp"),
        "s3_emoji": s3_obj.get("short_emoji"),
        "s3_label": s3_obj.get("short_label"),
        "s3_core_ok": bool(s3_obj.get("core_ok")),
        "s3_entry_ready": bool(s3_obj.get("entry_ready")),
        "signal_days": sa.get("signal_days"),
        "signal_start_date": sa.get("start_date"),
        "since_signal_pct": sa.get("since_signal_pct"),
        "age_label": sa.get("label", "--"),
        "age_badge": sa.get("short_badge", "--"),
        "age_tone": sa.get("tone", "muted"),
    }


def _score_final_interview(item: Dict[str, Any], market_gate_open: bool = True):
    """
    跨市場（台／美／日通用）基本面＋價量「終面推薦綜合評分」：
    1. 基本面體質燈號（毛利＋獲利＋業績全升最高分；本業虧損／雙衰直接大扣分踢到最後）
    2. 獲利季增／年增趨勢與連續向上（連 N 季毛利／營益升、連 N 月營收增；月營收急墜扣分）
    3. 成長估值（PEG < 0.8／< 1.2 加分、PEG > 2.0 扣分；Forward PE 合理加分、>120× 扣分）
    4. 原本價量技術底子 ＋ 大盤情境自適應 MA47 權重：
       - 大盤在季線下（黃燈期）：站穩 MA47 +10 / 尚在 MA47 下 -15（避開空頭反彈陷阱）
       - 大盤在季線上（綠燈期）：自動解除 MA47 重罰（僅 +2 微加分），不錯過熊轉牛第一棒起漲龍頭
    """
    f = item.get("fundamental") or {}
    if not f.get("available"):
        sc = 10.0 + max(0.0, (float(item.get("score") or 70) - 70.0) * 0.4)
        return round(sc, 1), "📋 待人工檢核", "info"

    tone = f.get("tone") or "info"
    badge = f.get("badge") or ""
    pts = 0.0
    if tone == "danger":
        pts -= 45.0
    elif tone == "ok":
        pts += 42.0 if "全升" in badge else 34.0
    elif tone == "warn":
        pts += 18.0
    else:
        pts += 12.0

    # 獲利品質與季／年趨勢
    om_yoy, om_qoq = f.get("om_yoy_diff"), f.get("om_qoq_diff")
    gm_yoy, gm_qoq = f.get("gm_yoy_diff"), f.get("gm_qoq_diff")
    if om_yoy is not None:
        if om_yoy > 0:
            pts += 8.0
        elif om_yoy < -1.0:
            pts -= 4.0
    if om_qoq is not None:
        if om_qoq > 0 and (om_yoy is None or om_yoy >= 0):
            pts += 5.0
        elif om_qoq < 0 and (om_yoy is not None and om_yoy < 0):
            pts -= 5.0
    if gm_yoy is not None and gm_yoy >= 0:
        pts += 6.0
        if gm_qoq is not None and gm_qoq > 0:
            pts += 4.0

    # 連續改善與營收動能（台股優先看月營收，美日看季營收）
    if (f.get("gm_up_streak") or 0) >= 2 or (f.get("om_up_streak") or 0) >= 2:
        pts += 5.0
    if (f.get("month_mom_streak") or 0) >= 3:
        pts += 6.0
    elif (f.get("month_yoy_streak") or 0) >= 3:
        pts += 4.0

    m_mom, m_yoy = f.get("month_rev_mom"), f.get("month_rev_yoy")
    q_qoq, q_yoy = f.get("rev_qoq"), f.get("rev_yoy")
    short_chg = m_mom if m_mom is not None else q_qoq
    yoy_chg = m_yoy if m_yoy is not None else q_yoy
    if short_chg is not None:
        if short_chg >= 15.0:
            pts += 4.0
        elif short_chg <= -15.0:
            pts -= 8.0
    if yoy_chg is not None:
        if yoy_chg >= 80.0:
            pts += 10.0
        elif yoy_chg >= 30.0:
            pts += 6.0
        elif yoy_chg >= 10.0:
            pts += 3.0
        elif yoy_chg < 0:
            pts -= 5.0

    # Forward PE ＋ PEG 成長估值
    peg = f.get("peg_ratio")
    fpe = f.get("forward_pe")
    if peg is not None:
        if 0 < peg < 0.8:
            pts += 14.0
        elif 0.8 <= peg < 1.2:
            pts += 9.0
        elif 1.2 <= peg <= 1.8:
            pts += 2.0
        elif peg > 2.0:
            pts -= 6.0
        elif peg < 0:
            pts -= 8.0
    if fpe is not None:
        if 0 < fpe <= 20.0:
            pts += 5.0
        elif fpe > 120.0 or fpe <= 0:
            pts -= 5.0

    # 原本價量技術底子 ＋ MA47 波段線位階（26年實證：站穩 MA47 之上單筆期望高出 77%～6 倍）
    pts += max(0.0, (float(item.get("score") or 70) - 70.0) * 0.35)
    atr = item.get("dist_ma20_atr")
    if atr is not None:
        if atr <= 1.0:
            pts += 5.0
        elif atr <= 1.5:
            pts += 2.0
    if not market_gate_open:
        if item.get("above_ma47") is True:
            pts += 10.0
        elif item.get("above_ma47") is False:
            pts -= 15.0
    elif item.get("above_ma47") is True:
        pts += 2.0

    # 23.5 年跨市場實證：肯特納通道 KC(20, 1.5) 上軌點火確認（台美日勝率 +5%~+7%、單筆期望幾乎翻倍）
    if item.get("kc_ignited") is True:
        pts += 12.0

    # 23.5 年台股＋17.5 年美股全市場（大中小型）實證：營利模式 3 大過關動態因子
    # （生產力 GP/SGA 年增、資源報酬率 RoRes 年增、現金存活 Cash/SGA 排雷；不把靜態 OCF/EVPS 當硬門檻）
    bm = f.get("biz_model") or {}
    bsum = bm.get("summary") or {} if bm.get("available") else {}
    if bsum:
        if bsum.get("prod_up") is True:
            pts += 6.0
        if bsum.get("rores_up") is True:
            pts += 6.0
        sf = bsum.get("safety")
        if sf is not None:
            if sf < 0.25:
                pts -= 12.0
            elif sf >= 0.50:
                pts += 3.0

    if tone == "danger" or pts < 0:
        verdict, vtone = "❌ 淘汰觀察", "danger"
    elif pts >= 70.0:
        verdict, vtone = "🏆 終面首選", "ok"
    elif pts >= 45.0:
        verdict, vtone = "✅ 終面優選", "ok"
    else:
        verdict, vtone = "⏳ 終面候補", "warn"
    return round(pts, 1), verdict, vtone


_FUND_SCAN_CACHE: Dict[str, Any] = {}
_PROF_SCAN_CACHE: Dict[str, Any] = {}


def _cached_fundamentals(region: str, code: str, close_px: Any, tw_market: str = "") -> Dict[str, Any]:
    k = f"{region}:{code}:{tw_market}"
    if k not in _FUND_SCAN_CACHE:
        f_raw = fetch_stock_fundamentals(region, code, close_px, tw_market=tw_market)
        f = dict(f_raw) if isinstance(f_raw, dict) else {}
        bm_raw = f.get("biz_model")
        if isinstance(bm_raw, dict) and bm_raw.get("available"):
            f["biz_model"] = {
                "available": True,
                "unit": bm_raw.get("unit"),
                "currency": bm_raw.get("currency"),
                "latest_label": bm_raw.get("latest_label"),
                "summary": bm_raw.get("summary") or {},
            }
        _FUND_SCAN_CACHE[k] = f
    return _FUND_SCAN_CACHE[k]


def _cached_profile(region: str, code: str, tw_market: str = "") -> Dict[str, Any]:
    k = f"{region}:{code}:{tw_market}"
    if k not in _PROF_SCAN_CACHE:
        _PROF_SCAN_CACHE[k] = fetch_company_profile(region, code, tw_market=tw_market)
    return _PROF_SCAN_CACHE[k]


def _enrich_top5_fundamentals(
    region: str,
    green_list: List[Dict[str, Any]],
    strong_list: List[Dict[str, Any]],
    trial_list: Optional[List[Dict[str, Any]]] = None,
    market_gate_open: bool = True,
    target_n: int = 5,
    max_pool: int = 15,
    strategy: str = "S1",
):
    """
    嚴格紀律版終面推薦（方案 A — 沒訊號絕不硬湊）：
    - 候選池**僅限「🟢 今日買進綠燈」與「⭐ 黃燈／強勢候選」**（絕不往下借用 🔵 蓄勢觀察或 🟠 過熱股湊數）；
      若當日兩者皆為 0（無合格強勢候選），直接回傳空清單提醒空手觀望、防手癢誤追。
    - 凡評定為 `❌ 淘汰觀察`（本業虧損／負毛利／負營益／終面分數 < 0）者，自動踢出頂部 5 張推薦卡，
      並依價量順位往後遞補（最多檢查至前 15 名），直到補滿 5 檔真正基本面合格的強勢股！
    - 通過的 5 檔再依「終面綜合評分」重排 #1～#5；被剔除的淘汰股仍回寫 `audit_tone='danger'` 至主清單。
    """
    pool: List[Dict[str, Any]] = []
    seen = set()
    for src in (green_list, strong_list):
        for r in src:
            c = r.get("code")
            if c and c not in seen:
                seen.add(c)
                pool.append(r)
            if len(pool) >= max_pool:
                break
        if len(pool) >= max_pool:
            break

    if not pool:
        return [], []

    def _one(idx_row):
        pv_rank, r = idx_row
        f = _cached_fundamentals(region, r["code"], r.get("close"), tw_market=r.get("tw_market", ""))
        prof = _cached_profile(region, r["code"], tw_market=r.get("tw_market", ""))
        if strategy == "S3":
            disp_score = r.get("s3_score") if r.get("s3_score") is not None else r["score"]
            disp_emoji = r.get("s3_emoji") or r["lamp_emoji"]
            disp_note = r.get("s3_lamp_label") or r["status_note"]
        elif strategy == "S2":
            disp_score = r.get("s2_score") if r.get("s2_score") is not None else r["score"]
            disp_emoji = "🟡" if r.get("s2_k") == "黃K 多方" else r["lamp_emoji"]
            disp_note = r.get("s2_lamp_label") or r.get("s2_k") or r["status_note"]
        else:
            disp_score = r["score"]
            disp_emoji = r["lamp_emoji"]
            disp_note = r["status_note"]
        item = {
            "rank": pv_rank,
            "pv_rank": pv_rank,
            "strategy": strategy,
            "code": r["code"],
            "name": r["name"],
            "exchange": r["exchange"],
            "industry": prof.get("industry", ""),
            "business": prof.get("business", ""),
            "close": r["close"],
            "change_pct": r["change_pct"],
            "score": disp_score,
            "s1_score": r["score"],
            "s2_score": r.get("s2_score"),
            "s3_score": r.get("s3_score"),
            "s2_k": r.get("s2_k"),
            "matrix_code": r["matrix_code"],
            "dist_ma20_atr": r["dist_ma20_atr"],
            "ma47": r.get("ma47"),
            "above_ma47": r.get("above_ma47"),
            "dist_ma47_pct": r.get("dist_ma47_pct"),
            "kc_ignited": bool(r.get("kc_ignited")),
            "kc_status": r.get("kc_status", "na"),
            "kc_badge": r.get("kc_badge", ""),
            "kc_upper_15": r.get("kc_upper_15"),
            "kc_gap_pct": r.get("kc_gap_pct"),
            "rs20_twii": r["rs20_twii"],
            "elapsed_days": r.get("elapsed_days"),
            "signal_active": r.get("signal_active"),
            "lamp_emoji": disp_emoji,
            "status_note": disp_note,
            "fundamental": f,
        }
        a_score, a_verdict, a_tone = _score_final_interview(item, market_gate_open=market_gate_open)
        item["audit_score"] = a_score
        item["audit_verdict"] = a_verdict
        item["audit_tone"] = a_tone
        return item

    passed: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    cursor = 0
    # 分批平行查詢：若前 5 檔全數合格只需 1 批（零多餘延遲）；遇虧損淘汰才自動往後補查
    while len(passed) < target_n and cursor < len(pool):
        need = target_n - len(passed)
        batch_size = target_n if cursor == 0 else min(max(need + 2, 3), len(pool) - cursor)
        batch = [(cursor + i + 1, pool[cursor + i]) for i in range(min(batch_size, len(pool) - cursor))]
        cursor += len(batch)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(batch))) as ex:
            batch_res = list(ex.map(_one, batch))
        for item in batch_res:
            if item["audit_tone"] == "danger":
                rejected.append(item)
            else:
                if len(passed) < target_n:
                    passed.append(item)
                else:
                    # 本批已湊滿目標檔數，後續較遠價量名次不覆蓋前段名額
                    break

    # 若整個候選池完全沒有合格股，才退回保留原前 target_n 檔避免區塊空白
    out = passed if passed else rejected[:target_n]
    out.sort(key=lambda x: (-x["audit_score"], x["pv_rank"]))

    audit_lookup = {}
    for new_rank, item in enumerate(out, 1):
        item["rank"] = new_rank
        audit_lookup[item["code"]] = {
            "audit_rank": new_rank,
            "audit_score": item["audit_score"],
            "audit_verdict": item["audit_verdict"],
            "audit_tone": item["audit_tone"],
        }

    rejected_summary: List[Dict[str, Any]] = []
    out_codes = {x["code"] for x in out}
    for rej in rejected:
        if rej["code"] in out_codes:
            continue
        audit_lookup[rej["code"]] = {
            "audit_rank": None,
            "audit_score": rej["audit_score"],
            "audit_verdict": rej["audit_verdict"],
            "audit_tone": "danger",
        }
        rejected_summary.append({
            "code": rej["code"],
            "name": rej["name"],
            "pv_rank": rej["pv_rank"],
            "audit_score": rej["audit_score"],
            "reason": (rej.get("fundamental") or {}).get("badge") or rej["audit_verdict"],
        })

    # 將終面順位與淘汰排雷標記回寫到主清單列，方便前端依「終面推薦優先」排序與顯示徽章
    for lst in (green_list, strong_list, trial_list or []):
        for r in lst:
            meta = audit_lookup.get(r.get("code"))
            if meta:
                r.update(meta)
    return out, rejected_summary


def _load_existing_screener() -> Dict[str, Any]:
    """讀取本機既有的 daily_screener.json，作為「較前一日 Top-5 名單變動理由」比對基準。"""
    try:
        if os.path.exists(OUTPUT_FILE):
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _extract_prev_snapshot(
    existing_doc: Dict[str, Any],
    region: str,
    cur_data_date: str,
    strategy: str = "S1",
) -> Optional[Dict[str, Any]]:
    """
    取得「前一個交易日」的 Top-5 快照（支援 S1 / S3 / S2 各自獨立追蹤前一日名單）：
    - 若既有檔案的 data_date != 今日 data_date（跨交易日）：將既有檔案的 top5_fundamentals 升格為前一日快照；
    - 若為同一交易日重掃（例如 08:00 / 13:00 / 18:00 / 22:00 或手動重掃）：沿用既有檔案中保存的 prev_top5_snapshot，
      確保同一天重跑仍能準確比對「昨天 vs 今天」的變動理由！
    """
    if not existing_doc:
        return None
    reg_bucket = existing_doc if region == "TW" else (existing_doc.get("intl") or {}).get(region)
    if not isinstance(reg_bucket, dict):
        return None

    old_date = str(reg_bucket.get("data_date") or "").strip()
    strat_key = (strategy or "S1").upper()
    if strat_key in ("S3", "S2"):
        bucket = ((reg_bucket.get("strategies") or {}).get(strat_key)) or {}
        if not isinstance(bucket, dict):
            return None
    else:
        bucket = reg_bucket

    if old_date and cur_data_date and old_date == cur_data_date:
        saved = bucket.get("prev_top5_snapshot")
        return saved if isinstance(saved, dict) else None

    old_top5 = bucket.get("top5_fundamentals") or []
    old_by_code = existing_doc.get("by_code") or {}
    items = []
    for idx, x in enumerate(old_top5, 1):
        c = x.get("code")
        if not c:
            continue
        sc_val = x.get("s3_score") if strat_key == "S3" else (x.get("s2_score") if strat_key == "S2" else x.get("score"))
        items.append({
            "code": c,
            "name": x.get("name", c),
            "rank": x.get("rank") or idx,
            "pv_rank": x.get("pv_rank") or idx,
            "score": sc_val if sc_val is not None else x.get("score"),
            "dist_ma20_atr": x.get("dist_ma20_atr"),
            "above_ma47": x.get("above_ma47"),
            "audit_score": x.get("audit_score"),
            "streak_days": int(x.get("streak_days") or 1),
        })
    keep_codes = {it["code"] for it in items}
    for lk in ("green_buy", "strong_candidates", "overheat_hold", "trial_watch"):
        for r in (bucket.get(lk) or [])[:30]:
            if r.get("code"):
                keep_codes.add(r["code"])
    compact_bc = {}
    for c in keep_codes:
        info = old_by_code.get(c)
        if isinstance(info, dict):
            sc_bc = info.get("s3") if strat_key == "S3" else (info.get("s2") if strat_key == "S2" else info.get("s"))
            compact_bc[c] = {
                "score": sc_bc if sc_bc is not None else info.get("score"),
                "lamp": info.get("l3") if strat_key == "S3" else (info.get("l2") if strat_key == "S2" else (info.get("l") or info.get("lamp"))),
                "matrix": info.get("mx") or info.get("matrix"),
                "dist_ma20_atr": info.get("atr") if info.get("atr") is not None else info.get("dist_ma20_atr"),
                "above_ma47": info.get("above_ma47"),
            }
    return {
        "date": old_date or "前一日",
        "items": items,
        "by_code": compact_bc,
    }


def _annotate_top5_changes(
    region: str,
    top5_list: List[Dict[str, Any]],
    rejected_list: List[Dict[str, Any]],
    prev_snapshot: Optional[Dict[str, Any]],
    green_list: List[Dict[str, Any]],
    strong_list: List[Dict[str, Any]],
    overheat_list: List[Dict[str, Any]],
    trial_list: List[Dict[str, Any]],
    margin_alerts: Optional[List[Dict[str, Any]]],
    cur_by_code: Dict[str, Any],
    market_gate_open: bool,
) -> Dict[str, Any]:
    """
    比對「前一日 Top-5」與「今日 Top-5」，自動為每檔入榜股寫入白話進榜／留榜理由，
    同時針對每一檔掉出前 5 名的股票找出精確原因（過熱、破線轉弱、被更貼月線新股擠出、虧損淘汰等）。
    """
    prev_date = (prev_snapshot or {}).get("date") or ""
    prev_items = (prev_snapshot or {}).get("items") or []
    prev_bc = (prev_snapshot or {}).get("by_code") or {}
    prev_map = {it["code"]: it for it in prev_items if it.get("code")}
    rej_map = {r["code"]: r for r in (rejected_list or []) if r.get("code")}
    rej_names = "、".join(f"{r['code']} {r['name']}" for r in (rejected_list or [])[:2])

    added_summary: List[Dict[str, Any]] = []
    kept_count = 0

    for item in top5_list:
        code = item["code"]
        rank = item.get("rank") or 1
        pv_rank = item.get("pv_rank") or rank
        sc = item.get("score")
        atr = item.get("dist_ma20_atr")
        atr_s = f"{atr:+.2f} ATR" if atr is not None else ""
        a_sc = item.get("audit_score")
        f_badge = (item.get("fundamental") or {}).get("badge") or ""
        p_item = prev_map.get(code)
        p_bc = prev_bc.get(code) or {}

        if p_item:
            kept_count += 1
            prev_rank = int(p_item.get("rank") or rank)
            streak = int(p_item.get("streak_days") or 1) + 1
            item["change_status"] = "kept"
            item["streak_days"] = streak
            item["prev_rank"] = prev_rank

            delta_r = prev_rank - rank
            if delta_r > 0:
                mv = f"排名 #{prev_rank}→#{rank}（升{delta_r}名）"
            elif delta_r < 0:
                mv = f"排名 #{prev_rank}→#{rank}（降{-delta_r}名）"
            else:
                mv = f"穩居 #{rank}"

            p_sc = p_item.get("score")
            sc_diff = f"評分 {p_sc}→{sc}分" if (p_sc is not None and sc is not None and p_sc != sc) else f"評分 {sc}分"
            extras = [sc_diff]
            if atr_s:
                extras.append(f"距月線 {atr_s}")
            if "全升" in f_badge:
                extras.append("基本面全升撐腰")
            item["change_reason"] = f"連 {streak} 日留榜｜{mv}，{'、'.join(extras)}"
        else:
            item["change_status"] = "new"
            item["streak_days"] = 1
            item["prev_rank"] = None

            reasons = []
            if pv_rank > 5 and rej_names:
                reasons.append(f"原價量 #{pv_rank}，因 {rej_names} 虧損淘汰遞補入榜")
            elif item.get("lamp_emoji") == "🟢" and p_bc.get("lamp") != "buy":
                reasons.append("今日新亮綠燈買進訊號")
            elif p_bc:
                p_sc = p_bc.get("score")
                p_mx = p_bc.get("matrix")
                p_atr = p_bc.get("dist_ma20_atr")
                if p_mx and p_mx != "A":
                    reasons.append(f"由 {p_mx} 格轉強升級 A 格（{p_sc}→{sc}分）")
                elif p_sc is not None and sc is not None and sc - p_sc >= 3:
                    reasons.append(f"評分跳升 {p_sc}→{sc}分轉強")
                if p_atr is not None and atr is not None and atr < p_atr - 0.15:
                    reasons.append(f"回測更貼月線（{p_atr:+.2f}→{atr:+.2f} ATR）")
                elif atr is not None and region == "TW":
                    reasons.append(f"距月線僅 {atr_s} 擠進前段（原#{pv_rank}）")
            if not reasons:
                if region == "TW":
                    reasons.append(f"今日價量強勢且貼近月線（{sc}分、{atr_s}，原#{pv_rank}）")
                elif region == "US":
                    reasons.append(f"今日強勢剛起漲擠進原 #{pv_rank}（{sc}分、RS +{item.get('rs20_twii') or 0:.1f}%）")
                else:
                    reasons.append(f"今日動能 RS 擠進原 #{pv_rank}（{sc}分）")
            if "全升" in f_badge and a_sc is not None:
                reasons.append(f"基本面全升（終面 {round(a_sc)}分）")
            elif a_sc is not None and a_sc >= 70:
                reasons.append(f"終面首選 {round(a_sc)}分")
            reason_txt = "，".join(reasons[:2])
            item["change_reason"] = reason_txt
            added_summary.append({
                "code": code,
                "name": item["name"],
                "rank": rank,
                "reason": reason_txt,
            })

    # 診斷「昨日在 Top-5、今日掉出」的每一檔精確去向（明確區分 🟠 過熱區 / 🔵 藍區 / ⭐ 仍留黃燈 / 🔴 警戒區）
    cur_top5_codes = {x["code"] for x in top5_list}
    green_pos = {r["code"]: i + 1 for i, r in enumerate(green_list)}
    strong_pos = {r["code"]: i + 1 for i, r in enumerate(strong_list)}
    overheat_map = {r["code"]: r for r in overheat_list}
    trial_map = {r["code"]: r for r in (trial_list or [])}
    margin_map = {r["code"]: r for r in (margin_alerts or [])}

    dropped_summary: List[Dict[str, Any]] = []
    for pit in prev_items:
        c = pit["code"]
        if c in cur_top5_codes:
            continue
        bc = cur_by_code.get(c) or {}
        cur_sc = bc.get("s") if bc.get("s") is not None else bc.get("score")
        cur_mx = bc.get("mx") or bc.get("matrix")
        cur_atr = bc.get("atr") if bc.get("atr") is not None else bc.get("dist_ma20_atr")
        cur_lamp = bc.get("l") or bc.get("lamp")
        cur_abv47 = bc.get("above_ma47")
        if cur_abv47 is None:
            for r_src in (green_list, strong_list):
                for rr in r_src:
                    if rr.get("code") == c:
                        cur_abv47 = rr.get("above_ma47")
                        break

        dest_zone = "out"
        dest_badge = "⚪ 移出觀望"
        left_yellow = True

        if c in rej_map:
            dest_zone = "rejected"
            dest_badge = "❌ 基本面淘汰"
            r_reason = f"❌ 終面體檢虧損淘汰（{round(rej_map[c].get('audit_score') or 0)}分）"
        elif c in margin_map:
            dest_zone = "red"
            dest_badge = "🔴 移至警戒區"
            mr = margin_map[c].get("margin_mr")
            r_reason = f"💣 融資維持率降至 {mr:.1f}%（<140% 觸發排雷），移出黃燈區" if mr is not None else "💣 觸發融資維持率排雷，移出黃燈區"
        elif c in overheat_map or (cur_atr is not None and cur_atr > 2.0 and (cur_sc or 0) >= 70):
            dest_zone = "overheat"
            dest_badge = "🟠 移至過熱區"
            ov_atr = overheat_map[c].get("dist_ma20_atr") if c in overheat_map else cur_atr
            r_reason = (
                f"🔥 漲多轉過熱（距月線 {ov_atr:+.2f} ATR > 2.0），已移出黃燈區 → 🟠 過熱續抱區（續抱勿追高）"
                if ov_atr is not None
                else "🔥 漲多轉過熱，已移出黃燈區 → 🟠 過熱續抱區（續抱勿追高）"
            )
        elif c in trial_map:
            dest_zone = "blue"
            dest_badge = "🔵 移至藍區"
            tr_row = trial_map[c]
            t_sc = tr_row.get("score") if tr_row.get("score") is not None else cur_sc
            t_mx = tr_row.get("matrix_code") or cur_mx
            mx_part = f"・{t_mx}格" if t_mx else ""
            sc_part = f"{t_sc}分" if t_sc is not None else ""
            detail = f"（{sc_part}{mx_part}）" if (sc_part or mx_part) else ""
            r_reason = f"🔵 動能降溫{detail}，已移出黃燈區 → 🔵 藍區（蓄勢／試單觀察）"
        elif c in green_pos or c in strong_pos:
            pos = green_pos.get(c) or strong_pos.get(c)
            is_g = c in green_pos
            tag = "綠燈" if is_g else "黃燈"
            dest_zone = "green" if is_g else "yellow"
            dest_badge = f"{'🟢' if is_g else '⭐'} 仍留{tag} #{pos}"
            left_yellow = False
            atr_part = f"（距月線 {cur_atr:+.2f} ATR）" if cur_atr is not None else ""
            if not market_gate_open and cur_abv47 is False:
                r_reason = f"⏳ 跌回 MA47 下方（仍留{tag} #{pos}），依黃燈紀律後移"
            else:
                r_reason = f"🔄 仍留{tag} #{pos}{atr_part}，遭更貼月線／更強新股擠出前 5"
        elif cur_lamp in ("sell", "sell_alert"):
            dest_zone = "red"
            dest_badge = "🔴 移至警戒區"
            r_reason = f"🔴 破線轉弱亮賣出警戒（評分降至 {cur_sc}分），已移出黃燈區" if cur_sc is not None else "🔴 破線轉弱亮賣出警戒，已移出黃燈區"
        elif cur_sc is not None:
            mx_s = f"轉為 {cur_mx} 格（量價確認暫失）" if cur_mx and cur_mx != "A" else ""
            r_reason = f"📉 評分 {cur_sc}分{('、' + mx_s) if mx_s else ''}，已移出黃燈區（退出候選）"
        else:
            r_reason = "📉 量能縮減或轉弱，已移出黃燈區（退出候選）"

        dropped_summary.append({
            "code": c,
            "name": pit.get("name") or c,
            "prev_rank": pit.get("rank"),
            "dest_zone": dest_zone,
            "dest_badge": dest_badge,
            "left_yellow": left_yellow,
            "reason": r_reason,
        })

    return {
        "prev_date": prev_date,
        "has_prev": bool(prev_items),
        "added": added_summary,
        "dropped": dropped_summary,
        "kept_count": kept_count,
    }


def _build_tri_strategy_views(
    region: str,
    stock_rows: List[Dict[str, Any]],
    mkt_open: bool,
    existing_doc: Optional[Dict[str, Any]] = None,
    data_date: str = "",
    by_code: Optional[Dict[str, Any]] = None,
    margin_alerts: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    為同一批全市場個股同步建置 S3（26.5 年雙強冠軍 H1_Blend50）與 S2（TV 原版 V8.1＋Signal Candles）之
    各燈號分類與「該策略 × 該市場最大化報酬率」排序清單（S1 沿用頂層既有結果，零重複資料）。
    """
    is_tw = region == "TW"
    is_us = region == "US"

    def _margin_ok(r: Dict[str, Any]) -> bool:
        if not is_tw:
            return True
        mr = r.get("margin_mr")
        return mr is None or float(mr) >= 140.0

    def _s3_max_ret_key(r: Dict[str, Any]):
        kc = 1 if r.get("kc_ignited") else 0
        s3 = float(r.get("s3_base") if r.get("s3_base") is not None else (r.get("s3_score") or 0))
        atr = float(r.get("dist_ma20_atr")) if r.get("dist_ma20_atr") is not None else 99.0
        rs20 = float(r.get("rs20_twii")) if r.get("rs20_twii") is not None else -999.0
        rsf = float(r.get("rs_fresh_score")) if r.get("rs_fresh_score") is not None else -999.0
        if is_tw:
            # 台股 26.5 年冠軍排序：KC1.5 點火優先 → 距 MA20 月線最近 (ATR 低→高) → S3 融合分 → 20日 RS
            return (kc, -atr, s3, rs20)
        if is_us:
            # 美股 26~27 年冠軍排序：KC1.5 點火優先 → 強勢剛起漲因子 rs_fresh_score → S3 融合分 → -ATR
            return (kc, rsf, s3, -atr)
        # 日股 23.5 年冠軍排序：KC1.5 點火優先 → 20日相對大盤 RS 高→低 → S3 融合分
        return (kc, rs20, s3, -atr)

    def _s2_max_ret_key(r: Dict[str, Any]):
        obv_bull = 1 if r.get("s2_obv_state") == "持續多頭" else 0
        s2 = float(r.get("s2_score") or 0)
        rvol = float(r.get("rvol20") or 0)
        rs20 = float(r.get("rs20_twii")) if r.get("rs20_twii") is not None else -999.0
        rsf = float(r.get("rs_fresh_score")) if r.get("rs_fresh_score") is not None else -999.0
        atr = float(r.get("dist_ma20_atr")) if r.get("dist_ma20_atr") is not None else 99.0
        if is_tw:
            return (obv_bull, s2, rvol, -atr, rs20)
        if is_us:
            return (obv_bull, s2, rs20, rsf)
        return (obv_bull, s2, rs20, rvol)

    # ---------- S3: 26.5-Year Champion H1_Blend50 ----------
    s3_green = [
        r for r in stock_rows
        if mkt_open and r.get("s3_core_ok") and _margin_ok(r)
    ]
    s3_green.sort(key=_s3_max_ret_key, reverse=True)

    s3_strong = [
        r for r in stock_rows
        if r.get("s3_core_ok") and _margin_ok(r)
    ]
    s3_strong.sort(
        key=lambda r: (1 if (mkt_open and r.get("s3_entry_ready")) else 0, *_s3_max_ret_key(r)),
        reverse=True,
    )

    s3_overheat = [
        r for r in stock_rows
        if r.get("s2_k") == "黃K 多方"
        and (r.get("s3_base") or 0) >= 65
        and r.get("dist_ma20_atr") is not None
        and float(r["dist_ma20_atr"]) > 2.0
    ]
    s3_overheat.sort(
        key=lambda r: (
            2 if r.get("chase_status") == "allow_half" else (1 if r.get("kc_ignited") else 0),
            float(r.get("s3_base") or 0),
            float(r.get("rs20_twii") if r.get("rs20_twii") is not None else -999.0),
        ),
        reverse=True,
    )

    s3_used = {r["code"] for r in s3_strong} | {r["code"] for r in s3_overheat}
    s3_trial = [
        r for r in stock_rows
        if r["code"] not in s3_used
        and (r.get("s3_base") or 0) >= 55
        and (r.get("s2_k") == "黃K 多方" or r.get("s2_sc_code") in ("purple", "blue"))
        and (r.get("dist_ma20_atr") is None or float(r["dist_ma20_atr"]) <= 2.0)
    ]
    s3_trial.sort(
        key=lambda r: (
            1 if r.get("s2_k") == "黃K 多方" else 0,
            *_s3_max_ret_key(r),
        ),
        reverse=True,
    )

    # ---------- S2: Cracked TV V8.1 + Signal Candles ----------
    s2_green = [
        r for r in stock_rows
        if r.get("s2_k") == "黃K 多方"
        and (r.get("s2_score") or 0) >= 65
        and (r.get("dist_ma20_atr") is None or float(r["dist_ma20_atr"]) <= 2.5)
    ]
    s2_green.sort(key=_s2_max_ret_key, reverse=True)

    s2_strong = [
        r for r in stock_rows
        if r.get("s2_k") == "黃K 多方"
        and (r.get("s2_score") or 0) >= 50
    ]
    s2_strong.sort(key=_s2_max_ret_key, reverse=True)

    s2_overheat = [
        r for r in stock_rows
        if r.get("s2_k") == "黃K 多方"
        and (r.get("s2_score") or 0) >= 65
        and r.get("dist_ma20_atr") is not None
        and float(r["dist_ma20_atr"]) > 2.5
    ]
    s2_overheat.sort(key=_s2_max_ret_key, reverse=True)

    s2_used = {r["code"] for r in s2_strong} | {r["code"] for r in s2_overheat}
    s2_trial = [
        r for r in stock_rows
        if r["code"] not in s2_used
        and (r.get("s2_sc_code") in ("purple", "blue") or (r.get("s2_score") or 0) >= 50)
    ]
    s2_trial.sort(
        key=lambda r: (
            1 if r.get("s2_sc_code") in ("purple", "blue") else 0,
            *_s2_max_ret_key(r),
        ),
        reverse=True,
    )

    # 為 S3 與 S2 建立獨立淺拷貝列（絕不汙染 S1 的 audit_rank），並各自執行基本面排雷與終面 Top-5 重排
    def _clean_copy(lst):
        out_l = []
        for r in lst:
            cp = dict(r)
            for ak in ("audit_rank", "audit_score", "audit_verdict", "audit_tone"):
                cp.pop(ak, None)
            out_l.append(cp)
        return out_l

    s3_g_cp = _clean_copy(s3_green[:80])
    s3_s_cp = _clean_copy(s3_strong[:80])
    s3_o_cp = _clean_copy(s3_overheat[:60])
    s3_t_cp = _clean_copy(s3_trial[:60])
    s3_top5, s3_rej = _enrich_top5_fundamentals(
        region, s3_g_cp, s3_s_cp, s3_t_cp, market_gate_open=mkt_open, strategy="S3"
    )

    s2_g_cp = _clean_copy(s2_green[:80])
    s2_s_cp = _clean_copy(s2_strong[:80])
    s2_o_cp = _clean_copy(s2_overheat[:60])
    s2_t_cp = _clean_copy(s2_trial[:60])
    s2_top5, s2_rej = _enrich_top5_fundamentals(
        region, s2_g_cp, s2_s_cp, s2_t_cp, market_gate_open=True, strategy="S2"
    )

    s3_prev_snap = _extract_prev_snapshot(existing_doc or {}, region, data_date, strategy="S3")
    s3_top5_changes = _annotate_top5_changes(
        region, s3_top5, s3_rej, s3_prev_snap,
        s3_g_cp, s3_s_cp, s3_o_cp, s3_t_cp, margin_alerts, by_code or {}, mkt_open,
    )
    s2_prev_snap = _extract_prev_snapshot(existing_doc or {}, region, data_date, strategy="S2")
    s2_top5_changes = _annotate_top5_changes(
        region, s2_top5, s2_rej, s2_prev_snap,
        s2_g_cp, s2_s_cp, s2_o_cp, s2_t_cp, margin_alerts, by_code or {}, True,
    )

    return {
        "S3": {
            "counts": {
                "green_buy": len(s3_green),
                "strong_candidates": len(s3_strong),
                "overheat_hold": len(s3_overheat),
                "trial_watch": len(s3_trial),
            },
            "top5_fundamentals": s3_top5,
            "top5_rejected": s3_rej,
            "top5_changes": s3_top5_changes,
            "prev_top5_snapshot": s3_prev_snap,
            "green_buy": s3_g_cp,
            "strong_candidates": s3_s_cp,
            "overheat_hold": s3_o_cp,
            "trial_watch": s3_t_cp,
        },
        "S2": {
            "counts": {
                "green_buy": len(s2_green),
                "strong_candidates": len(s2_strong),
                "overheat_hold": len(s2_overheat),
                "trial_watch": len(s2_trial),
            },
            "top5_fundamentals": s2_top5,
            "top5_rejected": s2_rej,
            "top5_changes": s2_top5_changes,
            "prev_top5_snapshot": s2_prev_snap,
            "green_buy": s2_g_cp,
            "strong_candidates": s2_s_cp,
            "overheat_hold": s2_o_cp,
            "trial_watch": s2_t_cp,
        },
    }


def _scan_intl_market(
    region: str,
    base_universe: List[Any],
    custom_list: List[Dict[str, Any]],
    bench: Dict[str, Any],
    lamp_short_map: Dict[str, str],
    max_workers: int = 14,
    etf_universe: Optional[List[Any]] = None,
    existing_doc: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """掃描美股（S&P 500 + Nasdaq100/SOX + 主流 ETF）或日股（日經 225 + AI 材料）全主流成分股並依分數排序。"""
    t_s = time.time()
    tasks = []
    seen = set()
    custom_syms = set()
    etf_cat_map: Dict[str, str] = {}
    for e_item in (etf_universe or []):
        etf_cat_map[str(e_item[0]).strip().upper()] = str(e_item[2]) if len(e_item) >= 3 else "ETF"

    for c_item in custom_list:
        sym = str(c_item.get("symbol") or c_item.get("code") or "").strip().upper()
        if region == "JP" and sym and not sym.endswith(".T") and sym.isdigit():
            sym = f"{sym}.T"
        if sym:
            custom_syms.add(sym)

    def _add(sym: str, nm: str, alias_code: str = ""):
        s = sym.strip().upper()
        if region == "JP" and s and not s.endswith(".T") and s.isdigit():
            s = f"{s}.T"
        if not s or s in seen:
            return
        seen.add(s)
        tasks.append((s, nm, alias_code or s, s in custom_syms, s in etf_cat_map, etf_cat_map.get(s, "")))

    # 1. 優先加入使用者雲端自選股與內建焦點清單（保留親切名稱與別名）
    for c_item in custom_list:
        sym = str(c_item.get("symbol") or c_item.get("code") or "").strip().upper()
        if sym:
            _add(sym, str(c_item.get("name") or sym), str(c_item.get("code") or sym))
    if region == "US":
        for u in TOP10_CONFIG.get("US", []):
            _add(u["symbol"], u["name"], u["code"])
    else:
        for j in JP_AI_LIST:
            _add(j["ticker"], j["name"], j["code"])
        for j in TOP10_CONFIG.get("JP", []):
            _add(j["symbol"], j["name"], j["code"])

    # 2. 加入全主流成分股池（S&P 500 / 日經 225）
    for sym, nm in base_universe:
        _add(sym, nm, sym)

    # 3. 加入主流 ETF 池（獨立呈現在 ETF 雷達分頁，不干擾個股 Top-5 基本面體檢）
    for e_item in (etf_universe or []):
        _add(str(e_item[0]), str(e_item[1]), str(e_item[0]))

    def _run_one(item):
        sym, nm, alias_code, is_cust, is_etf, etf_cat = item
        try:
            info_i = {
                "region": region,
                "code": sym,
                "symbol": sym,
                "name": nm,
                "tw_market": region.lower(),
                "exchange": "美股 ETF" if (region == "US" and is_etf) else ("美股" if region == "US" else "日股 東證"),
                "currency": "USD" if region == "US" else "JPY",
                "unit_shares": 1 if region == "US" else 100,
                "unit_label": "股" if region == "US" else "手(100股)",
                "vol_unit": "萬股" if region == "US" else "千股",
                "vol_div": 10000.0 if region == "US" else 1000.0,
            }
            res = analyze_tw_stock(
                sym,
                force=True,
                prefetched_info=info_i,
                prefetched_bench=bench,
                prefetched_margin=None,
                skip_mis=True,
                market_hint=region,
            )
            if not res.get("ok"):
                return None
            row = _compact_row(res, 0.0, is_custom=is_cust, is_etf=is_etf, etf_cat=etf_cat)
            is_sc = (row["matrix_code"] == "A" and row["score"] >= 70)
            by_entry = {
                "s": row["score"],
                "l": row["lamp"],
                "e": row["lamp_emoji"],
                "lbl": lamp_short_map.get(row["lamp"], "觀望"),
                "sc": 1 if is_sc else 0,
                "mx": row["matrix_code"],
                "ed": row["elapsed_days"] if row["signal_active"] else None,
                "sp": row["since_signal_pct"] if row["signal_active"] else None,
                "atr": row["dist_ma20_atr"],
                "kc": 1 if row.get("kc_ignited") else 0,
                "mr": None,
                "st": row["stop_price"],
                "s2": row.get("s2_score"),
                "l2": row.get("s2_lamp"),
                "k2": row.get("s2_k"),
                "s3": row.get("s3_score"),
                "l3": row.get("s3_lamp"),
                "e3": row.get("s3_emoji"),
                "lbl3": row.get("s3_label"),
            }
            return (row, sym, alias_code, by_entry)
        except Exception:
            return None

    rows: List[Dict[str, Any]] = []
    by_code_part: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for res_item in ex.map(_run_one, tasks):
            if res_item:
                row, sym, alias_code, by_entry = res_item
                rows.append(row)
                by_code_part[sym] = by_entry
                if alias_code and alias_code != sym:
                    by_code_part[alias_code] = by_entry

    b1_m = _summarize_index_metrics(bench["twii"]["bars"])
    b2_m = _summarize_index_metrics(bench["twoii"]["bars"])
    b1_name = bench.get("b1_name") or ("S&P 500" if region == "US" else "日經 225")
    b2_name = bench.get("b2_name") or ("Nasdaq 100" if region == "US" else "TOPIX")

    stock_rows = [r for r in rows if not r.get("is_etf")]
    etf_radar = [r for r in rows if r.get("is_etf")]
    etf_radar.sort(key=lambda r: _etf_sort_key(r, region))
    etf_green_cnt = sum(1 for r in etf_radar if r["lamp"] == "buy")

    mkt_open = bool(b1_m.get("above_ma60"))

    # 1. 🟢 買進綠燈（23.5 年 KC 1.5 跨市場實證冠軍排序：KC1.5 點火優先 → 美股 強勢剛起漲 S2(+7.89%)/日股 20日RS S3(14.27%破0050)）
    green_buy = [r for r in stock_rows if r["lamp"] == "buy"]
    if region == "US":
        green_buy.sort(
            key=lambda r: (
                bool(r.get("kc_ignited")),
                r["rs_fresh_score"],
                r["rs20_twii"] if r["rs20_twii"] is not None else -999,
                r["score"],
            ),
            reverse=True,
        )
    else:
        green_buy.sort(
            key=lambda r: (
                bool(r.get("kc_ignited")),
                r["rs20_twii"] if r["rs20_twii"] is not None else -999,
                r["score"],
            ),
            reverse=True,
        )

    # 2. ⭐ 黃燈／強勢候選（A 格＋≥70 分，純個股；KC 1.5 點火甜點區 ≤2.6 ATR 優先於非點火股，大盤季線下兼守 MA47 優先）
    strong_candidates = [r for r in stock_rows if r["matrix_code"] == "A" and r["score"] >= 70]
    if region == "US":
        strong_candidates.sort(
            key=lambda r: (
                r["lamp"] == "buy",
                True if mkt_open else bool(r.get("above_ma47")),
                bool(r.get("kc_ignited")),
                r["gates"].get("overheat_atr", False),
                r["rs_fresh_score"],
                r["score"],
            ),
            reverse=True,
        )
    else:
        strong_candidates.sort(
            key=lambda r: (
                r["lamp"] == "buy",
                True if mkt_open else bool(r.get("above_ma47")),
                bool(r.get("kc_ignited")),
                r["gates"].get("overheat_atr", False),
                r["rs20_twii"] if r["rs20_twii"] is not None else -999,
                r["score"],
            ),
            reverse=True,
        )

    # 3. 🟠 過熱續抱燈（強勢但 >2.0 ATR，純個股；🚀 可輕倉追高 → 🔥 KC1.5 點火甜點區(2.0~2.6 ATR) → 🔒 追高型態）
    def _ov_tier(r):
        if r.get("chase_status") == "allow_half":
            return 3
        if r.get("kc_ignited"):
            return 2
        if r.get("chase_status") == "locked_bear":
            return 1
        return 0
    overheat_hold = [r for r in stock_rows if r["lamp"] == "hold_no_chase"]
    overheat_hold.sort(
        key=lambda r: (
            _ov_tier(r),
            r["score"],
            r["rs20_twii"] if r["rs20_twii"] is not None else -999,
        ),
        reverse=True,
    )

    # 4. 🔵 蓄勢／試單觀察（純個股，排除已進黃燈清單與 🟠 過熱續抱股，避免 >2 ATR 過熱股混入蓄勢清單）
    strong_codes = {r["code"] for r in strong_candidates}
    trial_watch = [
        r for r in stock_rows
        if r["code"] not in strong_codes
        and r["lamp"] != "hold_no_chase"
        and (
            (r["score"] >= 58 and r["matrix_code"] in ("A", "B", "C", "DIV-OK"))
            or r["score"] >= 68
        )
    ]
    trial_watch.sort(
        key=lambda r: (r["score"], r["rs20_twii"] if r["rs20_twii"] is not None else -999, r["turnover_m"]),
        reverse=True,
    )

    date_counts: Dict[str, int] = {}
    for r in rows:
        d = r["date"]
        date_counts[d] = date_counts.get(d, 0) + 1
    data_date = max(date_counts.items(), key=lambda x: x[1])[0] if date_counts else (b1_m.get("date") or "")

    dur = round(time.time() - t_s, 1)
    print(
        f"[Screener-{region}] Scanned {len(rows)}/{len(tasks)} (stocks={len(stock_rows)}, etfs={len(etf_radar)}) in {dur}s | "
        f"green_buy={len(green_buy)} | strong_candidates={len(strong_candidates)} | "
        f"overheat_hold={len(overheat_hold)} | trial_watch={len(trial_watch)} | etf_green={etf_green_cnt}"
    )

    top5_fund, top5_rej = _enrich_top5_fundamentals(region, green_buy, strong_candidates, trial_watch, market_gate_open=mkt_open)
    prev_snap = _extract_prev_snapshot(existing_doc or {}, region, data_date)
    top5_changes = _annotate_top5_changes(
        region,
        top5_fund,
        top5_rej,
        prev_snap,
        green_buy,
        strong_candidates,
        overheat_hold,
        trial_watch,
        None,
        by_code_part,
        mkt_open,
    )

    tri_views = _build_tri_strategy_views(
        region, stock_rows, mkt_open,
        existing_doc=existing_doc, data_date=data_date, by_code=by_code_part, margin_alerts=None,
    )

    return {
        "region": region,
        "data_date": data_date,
        "scan_duration_sec": dur,
        "scanned_count": len(rows),
        "stock_scanned": len(stock_rows),
        "etf_scanned": len(etf_radar),
        "liquidity_rule": (
            "S&P 500 全成分股 ＋ Nasdaq 100／費半 SOX／AI 主流 ＋ 32 檔美股主流 ETF（大盤／半導體／產業／高息／債券黃金）＋ 你的自選股"
            if region == "US"
            else "日經 225 全成分股 ＋ 日本 AI 5 大材料／半導體主流 ＋ 你的日股自選股"
        ),
        "market": {
            "b1_name": b1_name,
            "b2_name": b2_name,
            "b1": b1_m,
            "b2": b2_m,
            "market_gate_open": bool(b1_m.get("above_ma60")),
        },
        "counts": {
            "green_buy": len(green_buy),
            "strong_candidates": len(strong_candidates),
            "overheat_hold": len(overheat_hold),
            "trial_watch": len(trial_watch),
            "etf_radar": len(etf_radar),
            "etf_green": etf_green_cnt,
        },
        "top5_fundamentals": top5_fund,
        "top5_rejected": top5_rej,
        "top5_changes": top5_changes,
        "prev_top5_snapshot": prev_snap,
        "green_buy": green_buy[:120],
        "strong_candidates": strong_candidates[:100],
        "overheat_hold": overheat_hold[:80],
        "trial_watch": trial_watch[:60],
        "etf_radar": etf_radar,
        "strategies": tri_views,
        "_by_code": by_code_part,
    }


def run_full_market_scan(max_workers: int = 12, save: bool = True) -> Dict[str, Any]:
    t0 = time.time()
    print("[Screener] Fetching benchmarks, margin monitor & TWSE/TPEx full-market universe...")

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        f_bench = ex.submit(_fetch_benchmarks, True)
        f_margin = ex.submit(_fetch_margin_monitor, True)
        f_custom = ex.submit(_fetch_user_custom_watchlist)
        custom_wl = f_custom.result()
        extra_tw = {str(x.get("code", "")).strip() for x in custom_wl.get("TW", []) if x.get("code")}
        f_univ = ex.submit(_discover_liquid_universe, extra_tw)
        bench = f_bench.result()
        margin_meta = f_margin.result()
        universe = f_univ.result()

    twse_total = sum(1 for u in universe if u["info"]["tw_market"] == "tse")
    tpex_total = sum(1 for u in universe if u["info"]["tw_market"] == "otc")
    print(f"[Screener] Universe ready: {len(universe)} liquid stocks (TWSE {twse_total} + TPEx {tpex_total}) in {time.time() - t0:.1f}s")

    def _scan_one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            res = analyze_tw_stock(
                item["info"]["code"],
                force=True,
                prefetched_info=item["info"],
                prefetched_bench=bench,
                prefetched_margin=margin_meta,
                skip_mis=True,
                official_bar=item.get("official_bar"),
            )
            if not res.get("ok"):
                return None
            return _compact_row(
                res,
                item["turnover_m"],
                is_etf=bool(item.get("is_etf")),
                etf_cat=str(item.get("etf_cat") or ""),
            )
        except Exception:
            return None

    rows: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for row in ex.map(_scan_one, universe):
            if row is not None:
                rows.append(row)

    twii_m = _summarize_index_metrics(bench["twii"]["bars"])
    twoii_m = _summarize_index_metrics(bench["twoii"]["bars"])

    stock_rows = [r for r in rows if not r.get("is_etf")]
    etf_radar = [r for r in rows if r.get("is_etf")]
    etf_radar.sort(key=lambda r: _etf_sort_key(r, "TW"))
    etf_green_cnt = sum(1 for r in etf_radar if r["lamp"] == "buy")

    tw_mkt_open = bool(twii_m.get("above_ma60"))

    # 1. 🟢 今日買進綠燈（23.5 年實證台股雙冠 S1/S6：KC 1.5 點火優先 → 距月線最近 ATR，年化 38.6%、勝率 40.8%、CP 值 1.11）
    green_buy = [r for r in stock_rows if r["lamp"] == "buy"]
    green_buy.sort(
        key=lambda r: (
            0 if r.get("kc_ignited") else 1,
            r["dist_ma20_atr"] if r["dist_ma20_atr"] is not None else 99.0,
            -r["score"],
        ),
    )

    # 2. ⭐ 強勢候選清單（純個股已達 A 格 + ≥70 分 + 融資健康；黃燈期 MA47 優先 ＋ KC 1.5 點火甜點區 ≤2.6 ATR 優先 → 距月線最近 ATR）
    strong_candidates = [
        r for r in stock_rows
        if r["matrix_code"] == "A" and r["score"] >= 70 and r["gates"].get("margin_chip", True)
    ]
    strong_candidates.sort(
        key=lambda r: (
            0 if r["lamp"] == "buy" else 1,
            0 if (tw_mkt_open or r.get("above_ma47")) else 1,
            0 if r.get("kc_ignited") else 1,
            0 if r["gates"].get("overheat_atr", False) else 1,
            r["dist_ma20_atr"] if r["dist_ma20_atr"] is not None else 99.0,
            -r["score"],
        ),
    )

    # 3. 🟠 過熱續抱燈（純個股強勢但 >2.0 ATR；🚀 可輕倉追高 → 🔥 KC1.5 點火甜點區(2.0~2.6 ATR) → 🔒 追高型態）
    def _ov_tier_tw(r):
        if r.get("chase_status") == "allow_half":
            return 3
        if r.get("kc_ignited"):
            return 2
        if r.get("chase_status") == "locked_bear":
            return 1
        return 0
    overheat_hold = [r for r in stock_rows if r["lamp"] == "hold_no_chase"]
    overheat_hold.sort(
        key=lambda r: (
            _ov_tier_tw(r),
            r["score"],
            r["rs20_twii"] if r["rs20_twii"] is not None else -999,
            r["turnover_m"],
        ),
        reverse=True,
    )

    # 4. 🔵 蓄勢／輕倉觀察（純個股，排除已進黃燈清單與 🟠 過熱續抱股，避免 >2 ATR 過熱股混入蓄勢清單）
    strong_codes = {r["code"] for r in strong_candidates}
    trial_watch = [
        r for r in stock_rows
        if r["code"] not in strong_codes
        and r["lamp"] != "hold_no_chase"
        and r["gates"].get("margin_chip", True)
        and (
            (r["score"] >= 58 and r["matrix_code"] in ("A", "B", "C", "DIV-OK"))
            or r["score"] >= 68
        )
    ]
    trial_watch.sort(key=lambda r: (r["score"], r["rs20_twii"] or -999, r["turnover_m"]), reverse=True)
    trial_watch = trial_watch[:60]

    # 5. 💣 融資籌碼警戒名單（純個股維持率 < 140%）
    margin_alerts = [
        r for r in stock_rows
        if r["margin_mr"] is not None and r["margin_mr"] < 140.0
    ]
    margin_alerts.sort(key=lambda r: (r["margin_mr"], r["margin_mc"] or 0))
    margin_alerts = margin_alerts[:80]

    # 5. 全掃描個股精簡對照表 by_code（供首頁 AI 供應鏈自選股即時顯示燈號、分數與訊號天數）
    lamp_short_map = {
        "buy": "買進",
        "trial": "試單",
        "hold_no_chase": "續抱勿追",
        "sell_alert": "警戒",
        "wait": "觀望",
    }
    by_code: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        is_sc = (r["code"] in strong_codes) or (bool(r.get("is_etf")) and r["matrix_code"] == "A" and r["score"] >= 70)
        by_code[r["code"]] = {
            "s": r["score"],
            "l": r["lamp"],
            "e": r["lamp_emoji"],
            "lbl": lamp_short_map.get(r["lamp"], "觀望"),
            "sc": 1 if is_sc else 0,
            "mx": r["matrix_code"],
            "ed": r["elapsed_days"] if r["signal_active"] else None,
            "sp": r["since_signal_pct"] if r["signal_active"] else None,
            "atr": r["dist_ma20_atr"],
            "kc": 1 if r.get("kc_ignited") else 0,
            "mr": r["margin_mr"],
            "st": r["stop_price"],
            "s2": r.get("s2_score"),
            "l2": r.get("s2_lamp"),
            "k2": r.get("s2_k"),
            "s3": r.get("s3_score"),
            "l3": r.get("s3_lamp"),
            "e3": r.get("s3_emoji"),
            "lbl3": r.get("s3_label"),
        }

    # 5b. 同步掃描美股（S&P 500 + Nasdaq100/SOX + 自選）與日股（日經 225 + AI 材料 + 自選）
    existing_doc = _load_existing_screener()
    intl_payload: Dict[str, Any] = {}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex_b:
            f_us_b = ex_b.submit(_fetch_benchmarks_by_region, "US", True)
            f_jp_b = ex_b.submit(_fetch_benchmarks_by_region, "JP", True)
            us_bench = f_us_b.result()
            jp_bench = f_jp_b.result()

        us_res = _scan_intl_market(
            "US",
            US_UNIVERSE,
            custom_wl.get("US", []),
            us_bench,
            lamp_short_map,
            max_workers=14,
            etf_universe=US_ETF_UNIVERSE,
            existing_doc=existing_doc,
        )
        jp_res = _scan_intl_market(
            "JP",
            JP_UNIVERSE,
            custom_wl.get("JP", []),
            jp_bench,
            lamp_short_map,
            max_workers=14,
            existing_doc=existing_doc,
        )

        by_code.update(us_res.pop("_by_code", {}))
        by_code.update(jp_res.pop("_by_code", {}))
        # 美／日股日期防倒退鎖：若新掃描基準日比現有檔案更舊，保留現有較新市場資料
        old_intl = existing_doc.get("intl") if isinstance(existing_doc, dict) else {}
        for r_k, r_new in (("US", us_res), ("JP", jp_res)):
            r_old = old_intl.get(r_k) if isinstance(old_intl, dict) else None
            old_d = str((r_old or {}).get("data_date") or "").strip()
            new_d = str((r_new or {}).get("data_date") or "").strip()
            if old_d and new_d and new_d < old_d:
                print(f"[Screener][GUARD] Refusing {r_k} date regression: new={new_d} < existing={old_d}; keeping existing {r_k} bucket.")
                intl_payload[r_k] = r_old
            else:
                intl_payload[r_k] = r_new
    except Exception as e:
        print(f"[Screener] Intl US/JP scan warning: {e}")

    # 計算主要資料基準日（取多數掃描個股之最新日期）
    date_counts: Dict[str, int] = {}
    for r in rows:
        d = r["date"]
        date_counts[d] = date_counts.get(d, 0) + 1
    data_date = max(date_counts.items(), key=lambda x: x[1])[0] if date_counts else (twii_m.get("date") or "")

    tw_top5_fund, tw_top5_rej = _enrich_top5_fundamentals("TW", green_buy, strong_candidates, trial_watch, market_gate_open=tw_mkt_open)
    tw_prev_snap = _extract_prev_snapshot(existing_doc, "TW", data_date)
    tw_top5_changes = _annotate_top5_changes(
        "TW",
        tw_top5_fund,
        tw_top5_rej,
        tw_prev_snap,
        green_buy,
        strong_candidates,
        overheat_hold,
        trial_watch,
        margin_alerts,
        by_code,
        tw_mkt_open,
    )

    tw_tri_views = _build_tri_strategy_views(
        "TW", stock_rows, tw_mkt_open,
        existing_doc=existing_doc, data_date=data_date, by_code=by_code, margin_alerts=margin_alerts,
    )

    duration = round(time.time() - t0, 1)
    payload = {
        "ok": True,
        "generated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
        "data_date": data_date,
        "scan_duration_sec": duration,
        "scanned_count": len(rows),
        "stock_scanned": len(stock_rows),
        "etf_scanned": len(etf_radar),
        "twse_scanned": sum(1 for r in rows if r["tw_market"] == "tse"),
        "tpex_scanned": sum(1 for r in rows if r["tw_market"] == "otc"),
        "liquidity_rule": "普通股：上市≥500張＆5千萬、上櫃≥500張＆3千萬｜ETF 雷達：≥1,000張＆3千萬（含股票／正2／債券商品，排除反1）",
        "market": {
            "twii": twii_m,
            "twoii": twoii_m,
            "market_gate_open": bool(twii_m.get("above_ma60")),
            "margin_date": (margin_meta or {}).get("date", ""),
            "margin_markets": (margin_meta or {}).get("markets") or {},
        },
        "counts": {
            "green_buy": len(green_buy),
            "strong_candidates": len(strong_candidates),
            "overheat_hold": len(overheat_hold),
            "trial_watch": len(trial_watch),
            "margin_alerts": len(margin_alerts),
            "etf_radar": len(etf_radar),
            "etf_green": etf_green_cnt,
        },
        "top5_fundamentals": tw_top5_fund,
        "top5_rejected": tw_top5_rej,
        "top5_changes": tw_top5_changes,
        "prev_top5_snapshot": tw_prev_snap,
        "green_buy": green_buy,
        "strong_candidates": strong_candidates[:80],
        "overheat_hold": overheat_hold[:100],
        "trial_watch": trial_watch,
        "margin_alerts": margin_alerts,
        "etf_radar": etf_radar,
        "strategies": tw_tri_views,
        "intl": intl_payload,
        "by_code": by_code,
    }

    if save:
        if len(rows) < 50:
            print(f"[Screener] Guard triggered: only {len(rows)} TW rows scanned; keeping existing {OUTPUT_FILE}")
            return payload

        # 台股日期防倒退硬鎖：若海外雲端排程偶發漏日線導致新 data_date 倒退（如 12/29 < 12/30），
        # 自動保留現有較新台股快照（同時仍保留較新的美／日 intl 資料），絕不覆蓋倒退！
        old_tw_date = str((existing_doc or {}).get("data_date") or "").strip() if isinstance(existing_doc, dict) else ""
        if old_tw_date and data_date and data_date < old_tw_date and (existing_doc.get("scanned_count") or 0) >= 50:
            print(
                f"[Screener][GUARD] Refusing TW date regression: new={data_date} < existing={old_tw_date}; "
                f"preserving existing TW snapshot (keeping updated US/JP intl)."
            )
            preserved = dict(existing_doc)
            preserved["intl"] = intl_payload
            # 合併美日新 by_code，但保留原有較新的台股數字代號 by_code
            merged_bc = dict(existing_doc.get("by_code") or {})
            for k_c, v_c in by_code.items():
                if not str(k_c).isdigit():
                    merged_bc[k_c] = v_c
            preserved["by_code"] = merged_bc
            preserved["generated_at"] = payload["generated_at"]
            payload = preserved

        tmp_out = OUTPUT_FILE + ".tmp"
        with open(tmp_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_out, OUTPUT_FILE)
        print(
            f"[Screener] Saved {OUTPUT_FILE} in {duration}s | scanned={len(rows)} (stocks={len(stock_rows)}, etfs={len(etf_radar)}) | "
            f"green_buy={len(green_buy)} | strong_candidates={len(strong_candidates)} | "
            f"trial_watch={len(trial_watch)} | etf_green={etf_green_cnt} | margin_alerts={len(margin_alerts)}"
        )
    return payload


def run_single_region_scan(region: str = "TW", max_workers: int = 22) -> Dict[str, Any]:
    """
    雲端單一市場即時重掃（供 Vercel Serverless 免 GH_DISPATCH_TOKEN 直接執行，耗時約 6~30 秒）：
    - region == "US"：重掃美股 S&P500 + Nasdaq100/SOX + 32 檔 ETF + 雲端自選
    - region == "JP"：重掃日股日經 225 + AI 半導體材料 + 雲端自選
    - region == "TW"：重掃台股上市櫃活躍池 + ETF 雷達 + 雲端自選
    """
    reg = (region or "TW").strip().upper()
    if reg not in ("TW", "US", "JP"):
        reg = "TW"
    t0 = time.time()
    existing_doc = _load_existing_screener()
    custom_wl = _fetch_user_custom_watchlist()
    lamp_short_map = {
        "buy": "買進",
        "trial": "試單",
        "hold_no_chase": "續抱勿追",
        "sell_alert": "警戒",
        "wait": "觀望",
    }
    now_str = datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S")

    if reg in ("US", "JP"):
        bench = _fetch_benchmarks_by_region(reg, force=True)
        univ = US_UNIVERSE if reg == "US" else JP_UNIVERSE
        etf_u = US_ETF_UNIVERSE if reg == "US" else None
        res_intl = _scan_intl_market(
            reg,
            univ,
            custom_wl.get(reg, []),
            bench,
            lamp_short_map,
            max_workers=max_workers,
            etf_universe=etf_u,
            existing_doc=existing_doc,
        )
        by_code_delta = res_intl.pop("_by_code", {})
        return {
            "ok": True,
            "region": reg,
            "generated_at": now_str,
            "elapsed_sec": round(time.time() - t0, 1),
            "scanned_count": res_intl.get("scanned_count", 0),
            "intl_data": res_intl,
            "by_code": by_code_delta,
        }

    # region == "TW"
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_bench = ex.submit(_fetch_benchmarks, True)
        f_margin = ex.submit(_fetch_margin_monitor, True)
        extra_tw = {str(x.get("code", "")).strip() for x in custom_wl.get("TW", []) if x.get("code")}
        f_univ = ex.submit(_discover_liquid_universe, extra_tw)
        bench = f_bench.result()
        margin_meta = f_margin.result()
        universe = f_univ.result()

    def _scan_one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            res = analyze_tw_stock(
                item["info"]["code"],
                force=True,
                prefetched_info=item["info"],
                prefetched_bench=bench,
                prefetched_margin=margin_meta,
                skip_mis=True,
                official_bar=item.get("official_bar"),
            )
            if not res.get("ok"):
                return None
            return _compact_row(
                res,
                item["turnover_m"],
                is_etf=bool(item.get("is_etf")),
                etf_cat=str(item.get("etf_cat") or ""),
            )
        except Exception:
            return None

    rows: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for row in ex.map(_scan_one, universe):
            if row is not None:
                rows.append(row)

    twii_m = _summarize_index_metrics(bench["twii"]["bars"])
    twoii_m = _summarize_index_metrics(bench["twoii"]["bars"])
    stock_rows = [r for r in rows if not r.get("is_etf")]
    etf_radar = [r for r in rows if r.get("is_etf")]
    etf_radar.sort(key=lambda r: _etf_sort_key(r, "TW"))
    etf_green_cnt = sum(1 for r in etf_radar if r["lamp"] == "buy")
    tw_mkt_open = bool(twii_m.get("above_ma60"))

    green_buy = [r for r in stock_rows if r["lamp"] == "buy"]
    green_buy.sort(
        key=lambda r: (
            0 if r.get("kc_ignited") else 1,
            r["dist_ma20_atr"] if r["dist_ma20_atr"] is not None else 99.0,
            -r["score"],
        ),
    )
    strong_candidates = [
        r for r in stock_rows
        if r["matrix_code"] == "A" and r["score"] >= 70 and r["gates"].get("margin_chip", True)
    ]
    strong_candidates.sort(
        key=lambda r: (
            0 if r["lamp"] == "buy" else 1,
            0 if (tw_mkt_open or r.get("above_ma47")) else 1,
            0 if r.get("kc_ignited") else 1,
            0 if r["gates"].get("overheat_atr", False) else 1,
            r["dist_ma20_atr"] if r["dist_ma20_atr"] is not None else 99.0,
            -r["score"],
        ),
    )

    def _ov_tier_tw(r):
        if r.get("chase_status") == "allow_half":
            return 3
        if r.get("kc_ignited"):
            return 2
        if r.get("chase_status") == "locked_bear":
            return 1
        return 0

    overheat_hold = [r for r in stock_rows if r["lamp"] == "hold_no_chase"]
    overheat_hold.sort(
        key=lambda r: (
            _ov_tier_tw(r),
            r["score"],
            r["rs20_twii"] if r["rs20_twii"] is not None else -999,
            r["turnover_m"],
        ),
        reverse=True,
    )
    strong_codes = {r["code"] for r in strong_candidates}
    trial_watch = [
        r for r in stock_rows
        if r["code"] not in strong_codes
        and r["lamp"] != "hold_no_chase"
        and r["gates"].get("margin_chip", True)
        and (
            (r["score"] >= 58 and r["matrix_code"] in ("A", "B", "C", "DIV-OK"))
            or r["score"] >= 68
        )
    ]
    trial_watch.sort(key=lambda r: (r["score"], r["rs20_twii"] or -999, r["turnover_m"]), reverse=True)
    trial_watch = trial_watch[:60]

    margin_alerts = [r for r in stock_rows if r["margin_mr"] is not None and r["margin_mr"] < 140.0]
    margin_alerts.sort(key=lambda r: (r["margin_mr"], r["margin_mc"] or 0))
    margin_alerts = margin_alerts[:80]

    by_code_delta: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        is_sc = (r["code"] in strong_codes) or (bool(r.get("is_etf")) and r["matrix_code"] == "A" and r["score"] >= 70)
        by_code_delta[r["code"]] = {
            "s": r["score"], "l": r["lamp"], "e": r["lamp_emoji"],
            "lbl": lamp_short_map.get(r["lamp"], "觀望"),
            "sc": 1 if is_sc else 0, "mx": r["matrix_code"],
            "ed": r["elapsed_days"] if r["signal_active"] else None,
            "sp": r["since_signal_pct"] if r["signal_active"] else None,
            "atr": r["dist_ma20_atr"], "kc": 1 if r.get("kc_ignited") else 0,
            "mr": r["margin_mr"], "st": r["stop_price"],
            "s2": r.get("s2_score"), "l2": r.get("s2_lamp"), "k2": r.get("s2_k"),
            "s3": r.get("s3_score"), "l3": r.get("s3_lamp"),
            "e3": r.get("s3_emoji"), "lbl3": r.get("s3_label"),
        }

    date_counts: Dict[str, int] = {}
    for r in rows:
        d = r["date"]
        date_counts[d] = date_counts.get(d, 0) + 1
    data_date = max(date_counts.items(), key=lambda x: x[1])[0] if date_counts else (twii_m.get("date") or "")

    tw_top5_fund, tw_top5_rej = _enrich_top5_fundamentals("TW", green_buy, strong_candidates, trial_watch, market_gate_open=tw_mkt_open)
    tw_prev_snap = _extract_prev_snapshot(existing_doc, "TW", data_date)
    tw_top5_changes = _annotate_top5_changes(
        "TW", tw_top5_fund, tw_top5_rej, tw_prev_snap,
        green_buy, strong_candidates, overheat_hold, trial_watch, margin_alerts, by_code_delta, tw_mkt_open,
    )
    tw_tri_views = _build_tri_strategy_views(
        "TW", stock_rows, tw_mkt_open,
        existing_doc=existing_doc, data_date=data_date, by_code=by_code_delta, margin_alerts=margin_alerts,
    )
    elapsed = round(time.time() - t0, 1)

    return {
        "ok": True,
        "region": "TW",
        "generated_at": now_str,
        "elapsed_sec": elapsed,
        "scanned_count": len(rows),
        "tw_patch": {
            "generated_at": now_str,
            "data_date": data_date,
            "scan_duration_sec": elapsed,
            "scanned_count": len(rows),
            "stock_scanned": len(stock_rows),
            "etf_scanned": len(etf_radar),
            "twse_scanned": sum(1 for r in rows if r["tw_market"] == "tse"),
            "tpex_scanned": sum(1 for r in rows if r["tw_market"] == "otc"),
            "market": {
                "twii": twii_m,
                "twoii": twoii_m,
                "market_gate_open": bool(twii_m.get("above_ma60")),
                "margin_date": (margin_meta or {}).get("date", ""),
                "margin_markets": (margin_meta or {}).get("markets") or {},
            },
            "counts": {
                "green_buy": len(green_buy),
                "strong_candidates": len(strong_candidates),
                "overheat_hold": len(overheat_hold),
                "trial_watch": len(trial_watch),
                "margin_alerts": len(margin_alerts),
                "etf_radar": len(etf_radar),
                "etf_green": etf_green_cnt,
            },
            "top5_fundamentals": tw_top5_fund,
            "top5_rejected": tw_top5_rej,
            "top5_changes": tw_top5_changes,
            "prev_top5_snapshot": tw_prev_snap,
            "green_buy": green_buy,
            "strong_candidates": strong_candidates[:80],
            "overheat_hold": overheat_hold[:100],
            "trial_watch": trial_watch,
            "margin_alerts": margin_alerts,
            "etf_radar": etf_radar,
            "strategies": tw_tri_views,
        },
        "by_code": by_code_delta,
    }


def build_top10_from_screener(doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    單一真相來源（Single Source of Truth）：
    直接由 daily_screener.json 衍生台股（TW）、美股（US）、日股（JP）之 S3／S1／S2 Top 10，
    保證「三軌自選」、「強勢股選股」、「個股體質評分」與「Top 10」四個頁面的分數、燈號與排序 100% 零落差。
    """
    gen_at = doc.get("generated_at") or datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S")
    watch_tw = {w["code"] for w in TW_WATCHLIST}
    watch_us = {u["code"] for u in TOP10_CONFIG.get("US", [])}
    watch_jp = {j["ticker"] for j in JP_AI_LIST} | {j["symbol"] for j in TOP10_CONFIG.get("JP", [])}
    try:
        pr = load_cloud_prefs().get("prefs") or {}
        for mkt, wset in (("TW", watch_tw), ("US", watch_us), ("JP", watch_jp)):
            for item in (pr.get("custom", {}).get(mkt) or []):
                if isinstance(item, dict):
                    c = str(item.get("code") or "").strip().upper()
                    s = str(item.get("symbol") or "").strip().upper()
                    if c:
                        wset.add(c)
                    if s:
                        wset.add(s)
    except Exception:
        pass

    def _pick_top10(sub: Dict[str, Any], strat: str, wset: set, region: str) -> List[Dict[str, Any]]:
        picked: List[Dict[str, Any]] = []
        seen = set()
        tiers = [
            ("green_buy", "🟢 綠燈", "green"),
            ("strong_candidates", "⭐ 候選", "yellow"),
            ("trial_watch", "🔵 蓄勢", "blue"),
        ]
        for key, tier_lbl, tier_cls in tiers:
            for r in (sub.get(key) or []):
                code = r.get("code")
                if not code or code in seen:
                    continue
                # S2 強制避免 >2.5 ATR 過熱股在綠燈/候選階段擠掉真正的 S2 綠燈股
                if strat == "S2" and key == "strong_candidates":
                    atr_v = r.get("dist_ma20_atr")
                    if atr_v is not None and float(atr_v) > 2.5:
                        continue
                seen.add(code)
                s1_v = r.get("score")
                s2_v = r.get("s2_score") if r.get("s2_score") is not None else s1_v
                s3_v = r.get("s3_score") if r.get("s3_score") is not None else s1_v
                picked.append({
                    "code": code,
                    "symbol": code if region != "TW" else f"{code}.{'TWO' if r.get('tw_market') == 'otc' else 'TW'}",
                    "name": r.get("name", code),
                    "region": region,
                    "exchange": r.get("exchange", region),
                    "close": r.get("close"),
                    "ret_1d": r.get("change_pct"),
                    "ret_20d": r.get("ret_20d"),
                    "rs20_b1": r.get("rs20_twii"),
                    "rs20_b2": r.get("rs20_twoii"),
                    "dist_ma20_atr": r.get("dist_ma20_atr"),
                    "rvol20": r.get("rvol20"),
                    "s1": s1_v,
                    "s1_lamp": r.get("lamp_label", ""),
                    "s1_matrix": r.get("matrix_code", ""),
                    "s2": s2_v,
                    "s2_lamp": r.get("s2_lamp_label") or r.get("s2_k") or "",
                    "v81_k": r.get("s2_k") or r.get("k_name") or "",
                    "v81_k_code": "yellow" if r.get("s2_k") == "黃K 多方" else ("black" if r.get("s2_k") == "黑K 出場" else "neutral"),
                    "obv_state": r.get("s2_obv_state") or r.get("obv_label") or "",
                    "s3": s3_v,
                    "s3_lamp": r.get("s3_lamp_label") or "",
                    "kc15": bool(r.get("kc_ignited")),
                    "above_ma47": bool(r.get("above_ma47")),
                    "is_watchlist": bool(r.get("is_custom") or (code in wset) or (code.replace(".T", "") in wset)),
                    "lamp_tier": tier_lbl,
                    "lamp_tier_cls": tier_cls,
                    "in_lists": [],
                })
                if len(picked) >= 10:
                    return picked
        return picked

    def _build_region(region: str, b: Dict[str, Any], wset: set) -> Dict[str, Any]:
        st_map = b.get("strategies") or {}
        s3_sub = st_map.get("S3") or b
        s2_sub = st_map.get("S2") or b
        t3 = _pick_top10(s3_sub, "S3", wset, region)
        t1 = _pick_top10(b, "S1", wset, region)
        t2 = _pick_top10(s2_sub, "S2", wset, region)

        c1 = {x["code"] for x in t1}
        c2 = {x["code"] for x in t2}
        c3 = {x["code"] for x in t3}
        for lst in (t3, t1, t2):
            for x in lst:
                tags = []
                if x["code"] in c1:
                    tags.append("S1")
                if x["code"] in c2:
                    tags.append("S2")
                if x["code"] in c3:
                    tags.append("S3")
                x["in_lists"] = tags

        mkt = b.get("market") or {}
        if region == "TW":
            b1_raw, b2_raw = mkt.get("twii") or {}, mkt.get("twoii") or {}
            b1_lbl, b2_lbl = "加權指數", "櫃買指數"
        else:
            b1_raw, b2_raw = mkt.get("b1") or {}, mkt.get("b2") or {}
            b1_lbl = mkt.get("b1_name") or ("S&P 500" if region == "US" else "日經 225")
            b2_lbl = mkt.get("b2_name") or ("Nasdaq 100" if region == "US" else "TOPIX")

        def _fmt_b(raw, lbl):
            return {
                "label": lbl,
                "ok": bool(raw.get("close")),
                "date": raw.get("date") or b.get("data_date") or "",
                "close": raw.get("close"),
                "ret_20d": raw.get("ret_20d"),
                "above_ma60": bool(raw.get("above_ma60")),
            }

        return {
            "region": region,
            "generated_at": gen_at,
            "updated_at": gen_at,
            "data_date": b.get("data_date") or "",
            "universe_mode": b.get("liquidity_rule") or "",
            "scanned": b.get("stock_scanned") or b.get("scanned_count") or 0,
            "elapsed_sec": b.get("scan_duration_sec") or doc.get("scan_duration_sec") or 0,
            "bench": {"region": region, "b1": _fmt_b(b1_raw, b1_lbl), "b2": _fmt_b(b2_raw, b2_lbl)},
            "counts": {
                "S3": (s3_sub.get("counts") or {}),
                "S1": (b.get("counts") or {}),
                "S2": (s2_sub.get("counts") or {}),
            },
            "top5_changes": {
                "S3": s3_sub.get("top5_changes") or None,
                "S1": b.get("top5_changes") or None,
                "S2": s2_sub.get("top5_changes") or None,
            },
            "top10_s3": t3,
            "top10_s1": t1,
            "top10_s2": t2,
        }

    out = {
        "updated_at": gen_at,
        "source": "unified-screener-ssot",
        "TW": _build_region("TW", doc, watch_tw),
    }
    intl = doc.get("intl") or {}
    if intl.get("US"):
        out["US"] = _build_region("US", intl["US"], watch_us)
    if intl.get("JP"):
        out["JP"] = _build_region("JP", intl["JP"], watch_jp)
    return out


if __name__ == "__main__":
    payload = run_full_market_scan(max_workers=12, save=True)
    if payload and payload.get("ok") and (payload.get("scanned_count") or 0) >= 50:
        t10 = build_top10_from_screener(payload)
        t10_path = os.path.join(BASE_DIR, "top10_snapshot.json")
        tmp_t10 = t10_path + ".tmp"
        with open(tmp_t10, "w", encoding="utf-8") as f:
            json.dump(t10, f, ensure_ascii=False, indent=2)
        os.replace(tmp_t10, t10_path)
        print(f"[Screener] Synced unified {t10_path} (TW/US/JP) from single source of truth!")
