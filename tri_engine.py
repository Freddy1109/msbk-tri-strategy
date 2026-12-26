#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略獨立研究引擎 (完全獨立專案 msbk-tri-strategy)
------------------------------------------------------------
支援任意台股（上市/上櫃/ETF）與美股即時分析，並同步給出三套分數與買賣訊號：
1. 策略一（原版策略｜MSBK 自研系統 V3.13）
2. 策略二（剛破解原則｜TradingView 原版 V8.1 ＋ Signal Candles）
3. 策略三（雙強融合最佳組合｜經 10 年台美股實證回測勝出）
"""

import concurrent.futures
import datetime
import gzip
import html as _html
import http.cookiejar
import json
import math
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
import zlib
from typing import Any, Dict, List, Optional, Tuple

from universe import TW_UNIVERSE, US_UNIVERSE

SSL_CTX = ssl._create_unverified_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))

TW_NAME_MAP = {c: (nm, mkt) for c, nm, mkt in TW_UNIVERSE}
US_NAME_MAP = {c: nm for c, nm in US_UNIVERSE}

_BENCH_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_STOCK_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_PROFILE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_YF_CRUMB_STATE: Dict[str, Any] = {"opener": None, "crumb": "", "ts": 0.0}
_BENCH_TTL = 180.0
_STOCK_TTL = 60.0
_PROFILE_TTL = 86400.0

_SECTOR_ZH = {
    "Technology": "科技",
    "Healthcare": "醫療保健",
    "Financial Services": "金融服務",
    "Consumer Cyclical": "非必需消費",
    "Consumer Defensive": "必需消費",
    "Communication Services": "通訊服務",
    "Industrials": "工業",
    "Energy": "能源",
    "Utilities": "公用事業",
    "Real Estate": "房地產",
    "Basic Materials": "原物料",
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _http_get_json(url: str, timeout: int = 10, retries: int = 2) -> Optional[Any]:
    req_headers = dict(HEADERS)
    req_headers["Accept-Encoding"] = "gzip, deflate"
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
                raw = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                if enc == "gzip":
                    raw = gzip.decompress(raw)
                elif enc == "deflate":
                    raw = zlib.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except Exception:
            if attempt < retries:
                time.sleep(0.45 * (attempt + 1))
    return None


def fetch_yahoo_daily(symbol: str, range_str: str = "1y", timeout: int = 10) -> Optional[Dict[str, Any]]:
    enc = urllib.parse.quote(symbol, safe="")
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = (
            f"https://{host}/v8/finance/chart/{enc}"
            f"?interval=1d&range={range_str}&includePrePost=false&events=div%2Csplits"
        )
        raw = _http_get_json(url, timeout=timeout, retries=1)
        if not raw:
            continue
        results = ((raw.get("chart") or {}).get("result") or [])
        if not results:
            continue
        res = results[0]
        meta = res.get("meta") or {}
        ts = res.get("timestamp") or []
        q_list = ((res.get("indicators") or {}).get("quote") or [])
        if not ts or not q_list:
            continue
        q = q_list[0]
        opens = q.get("open") or []
        highs = q.get("high") or []
        lows = q.get("low") or []
        closes = q.get("close") or []
        vols = q.get("volume") or []
        by_dt: Dict[str, Dict[str, Any]] = {}
        for i, t in enumerate(ts):
            if t is None:
                continue
            c = closes[i] if i < len(closes) else None
            if c is None or not math.isfinite(c) or c <= 0:
                continue
            o = opens[i] if (i < len(opens) and opens[i] is not None and math.isfinite(opens[i])) else c
            h = highs[i] if (i < len(highs) and highs[i] is not None and math.isfinite(highs[i])) else max(o, c)
            l = lows[i] if (i < len(lows) and lows[i] is not None and math.isfinite(lows[i])) else min(o, c)
            v = vols[i] if (i < len(vols) and vols[i] is not None and math.isfinite(vols[i])) else 0.0
            dt = datetime.datetime.fromtimestamp(t, tz=TZ_TAIPEI).strftime("%Y-%m-%d")
            by_dt[dt] = {
                "date": dt,
                "open": float(o),
                "high": float(max(h, o, c)),
                "low": float(min(l, o, c)),
                "close": float(c),
                "volume": max(0.0, float(v)),
            }
        bars = [by_dt[k] for k in sorted(by_dt.keys())]
        if len(bars) >= 25:
            return {"symbol": symbol, "meta": meta, "bars": bars}
    return None


def fetch_tpex_index_daily(months_back: int = 7) -> List[Dict[str, Any]]:
    now = datetime.datetime.now(TZ_TAIPEI)
    by_dt: Dict[str, Dict[str, Any]] = {}
    for m in range(months_back):
        y = now.year
        mo = now.month - m
        while mo <= 0:
            mo += 12
            y -= 1
        url = f"https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?date={y:04d}/{mo:02d}/01&response=json"
        raw = _http_get_json(url, timeout=6, retries=1)
        tables = (raw or {}).get("tables") or []
        rows = (tables[0].get("data") or []) if tables else []
        for row in rows:
            if not isinstance(row, list) or len(row) < 5:
                continue
            parts = str(row[0]).strip().split("/")
            if len(parts) != 3:
                continue
            try:
                gy = int(parts[0]) + 1911 if int(parts[0]) < 1900 else int(parts[0])
                dt = f"{gy:04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
                o = float(str(row[1]).replace(",", ""))
                h = float(str(row[2]).replace(",", ""))
                l = float(str(row[3]).replace(",", ""))
                c = float(str(row[4]).replace(",", ""))
                if c > 0:
                    by_dt[dt] = {"date": dt, "open": o, "high": h, "low": l, "close": c, "volume": 0.0}
            except Exception:
                continue
    return [by_dt[k] for k in sorted(by_dt.keys())]


# ---------- Math helpers ----------
def _sma(vals: List[float], k: int) -> Optional[float]:
    if len(vals) < k:
        return None
    return sum(vals[-k:]) / k


def _sma_series(vals: List[float], k: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(vals)
    s = 0.0
    for i, x in enumerate(vals):
        s += x
        if i >= k:
            s -= vals[i - k]
        if i >= k - 1:
            out[i] = s / k
    return out


def _ema_series(vals: List[float], k: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(vals)
    if len(vals) < k:
        return out
    a = 2.0 / (k + 1)
    out[k - 1] = sum(vals[:k]) / k
    for i in range(k, len(vals)):
        out[i] = vals[i] * a + out[i - 1] * (1.0 - a)
    return out


def _rma_series(vals: List[float], k: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(vals)
    if len(vals) < k:
        return out
    out[k - 1] = sum(vals[:k]) / k
    for i in range(k, len(vals)):
        out[i] = (out[i - 1] * (k - 1) + vals[i]) / k
    return out


def _calc_atr_adx(bars: List[Dict[str, Any]], period: int = 14) -> Dict[str, Optional[float]]:
    n = len(bars)
    if n < period + 2:
        return {"atr": None, "atr_pct": None, "adx": None, "plus_di": None, "minus_di": None}
    tr, pm, mm = [bars[0]["high"] - bars[0]["low"]], [0.0], [0.0]
    for i in range(1, n):
        b, p = bars[i], bars[i - 1]
        tr.append(max(b["high"] - b["low"], abs(b["high"] - p["close"]), abs(b["low"] - p["close"])))
        up, dn = b["high"] - p["high"], p["low"] - b["low"]
        pm.append(up if (up > dn and up > 0) else 0.0)
        mm.append(dn if (dn > up and dn > 0) else 0.0)
    atr_s = _rma_series(tr, period)
    pm_s = _rma_series(pm, period)
    mm_s = _rma_series(mm, period)
    pdi = [100.0 * x / a if (x is not None and a) else 0.0 for x, a in zip(pm_s, atr_s)]
    mdi = [100.0 * x / a if (x is not None and a) else 0.0 for x, a in zip(mm_s, atr_s)]
    dx = [100.0 * abs(p - m) / (p + m) if (p + m) > 0 else 0.0 for p, m in zip(pdi, mdi)]
    adx_s = _rma_series(dx, period)
    atr = atr_s[-1]
    c = bars[-1]["close"]
    return {
        "atr": round(atr, 4) if atr is not None else None,
        "atr_pct": round(atr / c * 100.0, 2) if (atr is not None and c > 0) else None,
        "adx": round(adx_s[-1], 1) if adx_s[-1] is not None else None,
        "plus_di": round(pdi[-1], 1),
        "minus_di": round(mdi[-1], 1),
    }


def _calc_vp120(bars: List[Dict[str, Any]], lookback: int = 120, bins: int = 40) -> Dict[str, Any]:
    sub = bars[-lookback:] if len(bars) >= lookback else bars
    if len(sub) < 20:
        return {"available": False, "val": None, "poc": None, "vah": None, "zone_code": "unknown", "zone_label": "資料不足", "dist_poc_pct": None}
    lo = min(b["low"] for b in sub)
    hi = max(b["high"] for b in sub)
    if hi <= lo:
        return {"available": False, "val": None, "poc": None, "vah": None, "zone_code": "unknown", "zone_label": "資料不足", "dist_poc_pct": None}
    step = (hi - lo) / bins
    prof = [0.0] * bins
    for b in sub:
        bl = max(0, min(bins - 1, int((b["low"] - lo) / step)))
        bh = max(0, min(bins - 1, int((b["high"] - lo) / step)))
        w = b["volume"] / (bh - bl + 1)
        for k in range(bl, bh + 1):
            prof[k] += w
    pi = max(range(bins), key=lambda k: prof[k])
    poc = lo + (pi + 0.5) * step
    target = sum(prof) * 0.70
    acc, li, ri = prof[pi], pi, pi
    while acc < target and (li > 0 or ri < bins - 1):
        lv = prof[li - 1] if li > 0 else -1
        rv = prof[ri + 1] if ri < bins - 1 else -1
        if rv >= lv:
            ri += 1
            acc += prof[ri]
        else:
            li -= 1
            acc += prof[li]
    val = lo + li * step
    vah = lo + (ri + 1) * step
    c = bars[-1]["close"]
    if c > vah:
        zc, zl = "above_vah", "價值區上方"
    elif c >= poc:
        zc, zl = "in_above_poc", "價值區內（POC上）"
    elif c >= val:
        zc, zl = "in_below_poc", "價值區內（POC下）"
    else:
        zc, zl = "below_val", "價值區下方"
    return {
        "available": True,
        "val": round(val, 2),
        "poc": round(poc, 2),
        "vah": round(vah, 2),
        "zone_code": zc,
        "zone_label": zl,
        "dist_poc_pct": round((c / poc - 1.0) * 100.0, 1) if poc > 0 else None,
    }


def _summarize_bench(bars: List[Dict[str, Any]], label: str) -> Dict[str, Any]:
    if not bars or len(bars) < 25:
        return {"label": label, "ok": False}
    cs = [b["close"] for b in bars]
    c = cs[-1]
    ma20 = _sma(cs, 20)
    ma60 = _sma(cs, 60)
    ma120 = _sma(cs, 120)
    r5 = round((c / cs[-6] - 1.0) * 100.0, 2) if len(cs) >= 6 else None
    r20 = round((c / cs[-21] - 1.0) * 100.0, 2) if len(cs) >= 21 else None
    d20 = round((c / ma20 - 1.0) * 100.0, 2) if ma20 else None
    d120 = round((c / ma120 - 1.0) * 100.0, 2) if ma120 else None
    above_ma20 = bool(ma20 and c >= ma20)
    above_ma60 = bool(ma60 and c >= ma60)
    bull = bool(r20 is not None and r20 > 0 and above_ma20)
    return {
        "label": label,
        "ok": True,
        "date": bars[-1]["date"],
        "close": round(c, 2),
        "ret_5d": r5,
        "ret_20d": r20,
        "dist_ma20": d20,
        "dist_ma120": d120,
        "above_ma20": above_ma20,
        "above_ma60": above_ma60,
        "bull": bull,
    }


def get_benchmarks(region: str = "TW", force: bool = False) -> Dict[str, Any]:
    region = region.upper()
    now = time.time()
    if not force and region in _BENCH_CACHE and (now - _BENCH_CACHE[region][0]) < _BENCH_TTL:
        return _BENCH_CACHE[region][1]

    if region == "US":
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            f1 = ex.submit(fetch_yahoo_daily, "^GSPC", "1y")
            f2 = ex.submit(fetch_yahoo_daily, "^NDX", "1y")
            r1, r2 = f1.result(), f2.result()
        b1 = _summarize_bench((r1 or {}).get("bars") or [], "S&P 500")
        b2 = _summarize_bench((r2 or {}).get("bars") or [], "Nasdaq 100")
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
            f1 = ex.submit(fetch_yahoo_daily, "^TWII", "1y")
            f2 = ex.submit(fetch_tpex_index_daily, 7)
            f3 = ex.submit(fetch_yahoo_daily, "^TWOII", "1y")
            r1, tpex_bars, r3 = f1.result(), f2.result(), f3.result()
        b1 = _summarize_bench((r1 or {}).get("bars") or [], "加權指數")
        otc_bars = tpex_bars if len(tpex_bars) >= 60 else ((r3 or {}).get("bars") or [])
        b2 = _summarize_bench(otc_bars, "櫃買指數")

    res = {"region": region, "b1": b1, "b2": b2}
    _BENCH_CACHE[region] = (now, res)
    return res


def resolve_symbol(raw_code: str) -> Dict[str, Any]:
    s = raw_code.strip().upper()
    if s.endswith(".TW"):
        code = s[:-3]
        nm = TW_NAME_MAP.get(code, (code, "TW"))[0]
        return {"code": code, "symbol": s, "region": "TW", "name": nm, "exchange": "TWSE"}
    if s.endswith(".TWO"):
        code = s[:-4]
        nm = TW_NAME_MAP.get(code, (code, "TWO"))[0]
        return {"code": code, "symbol": s, "region": "TW", "name": nm, "exchange": "TPEx"}
    # Taiwan numeric/ETF code (e.g., 2330, 00757, 00631L, 3491)
    if s and s[0].isdigit():
        if s in TW_NAME_MAP:
            nm, mkt = TW_NAME_MAP[s]
            return {"code": s, "symbol": f"{s}.{mkt}", "region": "TW", "name": nm, "exchange": "TPEx" if mkt == "TWO" else "TWSE"}
        return {"code": s, "symbol": f"{s}.TW", "alt_symbol": f"{s}.TWO", "region": "TW", "name": s, "exchange": "TWSE"}
    # US ticker
    nm = US_NAME_MAP.get(s, s)
    return {"code": s, "symbol": s, "region": "US", "name": nm, "exchange": "US"}


# Strategy 3 parameters (updated directly from 10-year empirical backtest results!)
STRATEGY3_CONFIG = {
    "id": "H6_S1A_YK_KC",
    "name": "雙強融合最佳組合（待回測寫入）",
    "w_s1": 0.50,
    "w_s2": 0.50,
    "entry_min_blend": 65,
    "max_dist_atr": 2.0,
    "require_yellow_k": True,
    "require_mkt_ma60": True,
}


def _load_strategy3_config():
    cfg_path = os.path.join(BASE_DIR, "backtest_evidence.json")
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, encoding="utf-8") as f:
                ev = json.load(f)
            if ev.get("winner_config"):
                STRATEGY3_CONFIG.update(ev["winner_config"])
        except Exception:
            pass


def evaluate_bars(info: Dict[str, Any], bars: List[Dict[str, Any]], bench: Dict[str, Any]) -> Dict[str, Any]:
    _load_strategy3_config()
    n = len(bars)
    C = [b["close"] for b in bars]
    O = [b["open"] for b in bars]
    H = [b["high"] for b in bars]
    L = [b["low"] for b in bars]
    V = [b["volume"] for b in bars]
    c, o, h, l, v = C[-1], O[-1], H[-1], L[-1], V[-1]
    prev_c = C[-2] if n >= 2 else c

    s20_s = _sma_series(C, 20)
    e20_s = _ema_series(C, 20)
    s47_s = _sma_series(C, 47)
    s60_s = _sma_series(C, 60)
    s80_s = _sma_series(C, 80)
    s100_s = _sma_series(C, 100)
    s120_s = _sma_series(C, 120)

    ma20, ma20_prev = s20_s[-1], s20_s[-2] if n >= 2 else None
    ema20, ema20_prev = e20_s[-1], e20_s[-2] if n >= 2 else None
    ma47 = s47_s[-1]
    ma60 = s60_s[-1]
    ma80 = s80_s[-1]
    ma100 = s100_s[-1]
    ma120 = s120_s[-1]

    # ATR(14), ATR(20), ATR(10) & ADX(14)
    atr_adx = _calc_atr_adx(bars, 14)
    atr14 = atr_adx["atr"]
    trs = [H[0] - L[0]] + [max(H[i] - L[i], abs(H[i] - C[i - 1]), abs(L[i] - C[i - 1])) for i in range(1, n)]
    atr20 = _rma_series(trs, 20)[-1]
    atr10 = _rma_series(trs, 10)[-1]

    # Keltner Channel (S1 uses 1.5x ATR20; TV chart uses 2.0x ATR10)
    kc15_up = round(ema20 + 1.5 * atr20, 2) if (ema20 and atr20) else None
    kc20_up = round(ema20 + 2.0 * atr10, 2) if (ema20 and atr10) else None
    kc20_dn = round(ema20 - 2.0 * atr10, 2) if (ema20 and atr10) else None
    dist_ma20_atr = round((c - ma20) / atr14, 2) if (ma20 and atr14 and atr14 > 0) else None
    kc15_ignited = bool(kc15_up and c > kc15_up and (dist_ma20_atr is None or dist_ma20_atr <= 2.6))

    # Returns & RS
    ret_1d = round((c / prev_c - 1.0) * 100.0, 2) if prev_c > 0 else 0.0
    ret_5d = round((c / C[-6] - 1.0) * 100.0, 2) if n >= 6 else None
    ret_20d = round((c / C[-21] - 1.0) * 100.0, 2) if n >= 21 else None
    dist_ma20_pct = round((c / ma20 - 1.0) * 100.0, 2) if ma20 else None
    dist_ma120_pct = round((c / ma120 - 1.0) * 100.0, 2) if ma120 else None
    gap_pct = round((o / prev_c - 1.0) * 100.0, 2) if prev_c > 0 else 0.0
    hi60 = max(H[-60:]) if n >= 60 else max(H)
    dist_60h_pct = round((c / hi60 - 1.0) * 100.0, 2) if hi60 > 0 else None

    b1, b2 = bench["b1"], bench["b2"]
    rs20_1 = round(ret_20d - b1["ret_20d"], 2) if (ret_20d is not None and b1.get("ret_20d") is not None) else None
    rs20_2 = round(ret_20d - b2["ret_20d"], 2) if (ret_20d is not None and b2.get("ret_20d") is not None) else None
    rs5_1 = round(ret_5d - b1["ret_5d"], 2) if (ret_5d is not None and b1.get("ret_5d") is not None) else None
    rs5_2 = round(ret_5d - b2["ret_5d"], 2) if (ret_5d is not None and b2.get("ret_5d") is not None) else None

    # RVOL
    v20_inc = _sma(V, 20)
    v47_inc = _sma(V, 47)
    v20_exc = _sma(V[:-1], 20) if n >= 21 else v20_inc
    v47_exc = _sma(V[:-1], 47) if n >= 48 else v47_inc
    rvol20_s1 = round(v / v20_exc, 2) if (v20_exc and v20_exc > 0) else None
    rvol47_s1 = round(v / v47_exc, 2) if (v47_exc and v47_exc > 0) else None
    rvol20_s2 = round(v / v20_inc, 2) if (v20_inc and v20_inc > 0) else None
    rvol47_s2 = round(v / v47_inc, 2) if (v47_inc and v47_inc > 0) else None

    # OBV (both S1 and Cracked S2 Z-Score!)
    obv = [0.0] * n
    for i in range(1, n):
        if C[i] > C[i - 1]:
            obv[i] = obv[i - 1] + V[i]
        elif C[i] < C[i - 1]:
            obv[i] = obv[i - 1] - V[i]
        else:
            obv[i] = obv[i - 1]

    obv_s20 = _sma_series(obv, 20)
    obv_s21 = _sma_series(obv, 21)
    obv_e20 = _ema_series(obv, 20)

    # S1 OBV
    v60_avg = sum(V[-60:]) / min(n, 60) if V else 1.0
    s1_obv_scale = max(v60_avg * 1.5, 1.0)
    s1_obv_cur = round((obv[-1] - obv_e20[-1]) / s1_obv_scale * 10.0, 1) if obv_e20[-1] is not None else 0.0
    s1_obv_prev = round((obv[-2] - obv_e20[-2]) / s1_obv_scale * 10.0, 1) if (n >= 2 and obv_e20[-2] is not None) else 0.0
    s1_obv_prev2 = round((obv[-3] - obv_e20[-3]) / s1_obv_scale * 10.0, 1) if (n >= 3 and obv_e20[-3] is not None) else s1_obv_prev
    s1_obv_impr = s1_obv_cur > s1_obv_prev
    s1_obv_sust = s1_obv_impr and (s1_obv_prev >= s1_obv_prev2)

    # S2 Cracked OBV Z-Score (35.6 * (OBV - SMA21) / STD60 vs EMA9)
    obv_z = [0.0] * n
    for i in range(59, n):
        if obv_s21[i] is not None:
            sub = obv[i - 59 : i + 1]
            mu = sum(sub) / 60.0
            sd = math.sqrt(max(0.0, sum((x - mu) ** 2 for x in sub) / 60.0))
            if sd > 0:
                obv_z[i] = 35.6 * (obv[i] - obv_s21[i]) / sd
    obv_z_sig = _ema_series(obv_z, 9)
    s2_obv_val = round(obv_z[-1], 1)
    s2_obv_sig_val = obv_z_sig[-1] if obv_z_sig[-1] is not None else 0.0
    if s2_obv_val > 0 and s2_obv_val > s2_obv_sig_val:
        s2_obv_state, s2_obv_pts = "持續多頭", 20
    elif s2_obv_val > 0:
        s2_obv_state, s2_obv_pts = "多頭轉弱", 12
    elif s2_obv_val > s2_obv_sig_val:
        s2_obv_state, s2_obv_pts = "空頭轉強", 8
    else:
        s2_obv_state, s2_obv_pts = "持續空頭", 0

    vp = _calc_vp120(bars, 120, 40)

    # =========================================================================
    # STRATEGY 1: Original Self-Built MSBK V3.13
    # =========================================================================
    s1_tr = 0
    if ma20 and c >= ma20: s1_tr += 8
    if ma20 and ma20_prev and ma20 >= ma20_prev: s1_tr += 3
    if ma120 and c >= ma120: s1_tr += 4
    elif ma47 and c >= ma47: s1_tr += 2
    hi10_now = max(H[-10:]) if n >= 10 else max(H)
    hi10_prv = max(H[-20:-10]) if n >= 20 else hi10_now
    lo10_now = min(L[-10:]) if n >= 10 else min(L)
    lo10_prv = min(L[-20:-10]) if n >= 20 else lo10_now
    if hi10_now > hi10_prv and lo10_now > lo10_prv: s1_tr += 5
    elif lo10_now >= lo10_prv * 0.98: s1_tr += 2
    retest_held = bool(ma20 and c >= ma20 and (min(L[-5:]) <= ma20 * 1.03 or c > hi10_prv))
    if retest_held: s1_tr += 5
    s1_tr = min(25, s1_tr)

    zc = vp["zone_code"]
    s1_vp = 15 if zc == "above_vah" else (12 if zc == "in_above_poc" else (4 if zc == "in_below_poc" else 0))

    s1_rs = 0
    if rs20_1 is not None and rs20_2 is not None:
        if rs20_1 > 0 and rs20_2 > 0:
            s1_rs += 12; rs20_state = "beat_both"
        elif rs20_1 < 0 and rs20_2 < 0:
            s1_rs += 0; rs20_state = "lag_both"
        else:
            s1_rs += 6; rs20_state = "divergent"
    else:
        rs20_state = "divergent"
    if rs5_1 is not None and rs5_2 is not None:
        if rs5_1 > 0 and rs5_2 > 0: s1_rs += 6
        elif rs5_1 > 0 or rs5_2 > 0: s1_rs += 3
    if ret_20d is not None and ret_20d > 0: s1_rs += 2
    s1_rs = min(20, s1_rs)

    s1_obv_pts = (15 if s1_obv_impr else 10) if s1_obv_cur >= 0 else (4 if s1_obv_sust else (3 if s1_obv_impr else 0))

    up = c >= prev_c
    if rvol20_s1 is not None:
        if up and rvol20_s1 >= 1.15: s1_vol = 12
        elif up and rvol20_s1 >= 0.85: s1_vol = 8
        elif (not up) and rvol20_s1 <= 0.85 and ma20 and c >= ma20: s1_vol = 8
        elif rvol20_s1 < 0.5: s1_vol = 3 if up else 1
        elif (not up) and rvol20_s1 >= 1.3: s1_vol = 0
        else: s1_vol = 5
        if rvol47_s1 is not None and up and rvol47_s1 >= 1.05: s1_vol = min(15, s1_vol + 3)
    else:
        s1_vol = 5

    s1_env = 6 if (b1.get("bull") and b2.get("bull")) else (3 if (b1.get("bull") or b2.get("bull")) else 0)
    adx_v = atr_adx["adx"]
    if adx_v is not None and atr_adx["plus_di"] is not None and atr_adx["minus_di"] is not None:
        if atr_adx["plus_di"] > atr_adx["minus_di"] and adx_v >= 20: s1_env += 4
        elif atr_adx["plus_di"] > atr_adx["minus_di"]: s1_env += 2
    s1_env = min(10, s1_env)

    s1_score = s1_tr + s1_vp + s1_rs + s1_obv_pts + s1_vol + s1_env
    s1_confirmed = bool(ma20 and c >= ma20 and retest_held and (s1_obv_cur >= 0 or s1_obv_impr) and (rvol20_s1 is None or rvol20_s1 >= 0.65))
    if rs20_state == "beat_both":
        s1_matrix = "A" if s1_confirmed else "B"
    elif rs20_state == "lag_both":
        s1_matrix = "C" if s1_confirmed else "D"
    else:
        s1_matrix = "分歧+" if s1_confirmed else "分歧"

    mkt_ma60_ok = bool(b1.get("above_ma60", True))
    overheat_ok = dist_ma20_atr is None or dist_ma20_atr <= 2.0
    below_ma20_2d = bool(ma20 and n >= 2 and c < ma20 and ma20_prev and C[-2] < ma20_prev)

    if s1_matrix == "A" and s1_score >= 70 and mkt_ma60_ok and overheat_ok:
        s1_lamp, s1_lamp_code = "🟢 買進綠燈", "green"
    elif (s1_matrix == "A" or s1_score >= 70) and not overheat_ok:
        s1_lamp, s1_lamp_code = "🟠 續抱勿追", "orange"
    elif s1_matrix == "A" and s1_score >= 70 and not mkt_ma60_ok:
        s1_lamp, s1_lamp_code = "⭐ 黃燈候選(大盤鎖)", "yellow"
    elif below_ma20_2d or (ma47 and c < ma47 and s1_score < 45):
        s1_lamp, s1_lamp_code = "🔴 賣出警戒", "red"
    elif s1_score >= 55 and s1_confirmed and overheat_ok:
        s1_lamp, s1_lamp_code = "🔵 輕倉試單", "blue"
    else:
        s1_lamp, s1_lamp_code = "⚪ 空手觀望", "gray"

    # =========================================================================
    # STRATEGY 2: Cracked TV V8.1 + Signal Candles (11/11 Zero-Error Formula!)
    # =========================================================================
    s2_price = (10 if (ema20 and c > ema20) else 0) + (10 if (ma47 and c > ma47) else 0)
    s2_rs = 20 if rs20_state == "beat_both" else (10 if rs20_state == "divergent" else 0)
    if rvol20_s2 is None:
        s2_vol_label, s2_vol = "正常", 0
    elif rvol20_s2 >= 2.0:
        s2_vol_label, s2_vol = "爆量", 15
    elif rvol20_s2 >= 1.5:
        s2_vol_label, s2_vol = "放量", 10
    elif rvol20_s2 < 0.70:
        s2_vol_label, s2_vol = "量縮", 0
    else:
        s2_vol_label, s2_vol = "正常", 0

    hi20_prev = max(H[-21:-1]) if n >= 21 else max(H)
    if rvol20_s2 and rvol20_s2 >= 2.0 and c < o:
        s2_abn = "爆量收黑"
    elif rvol20_s2 and rvol20_s2 < 0.70 and h >= hi20_prev:
        s2_abn = "量縮創高"
    else:
        s2_abn = "正常"

    s2_vp = 10 if zc == "above_vah" else (5 if zc == "in_above_poc" else 0)
    s2_env = 15 if (b1.get("bull") and b2.get("bull")) else (8 if (b1.get("bull") or b2.get("bull")) else 0)
    s2_score = s2_price + s2_obv_pts + s2_rs + s2_vol + s2_vp + s2_env

    obv_gt_s20 = bool(obv_s20[-1] is not None and obv[-1] > obv_s20[-1])
    obv_gt_e20 = bool(obv_e20[-1] is not None and obv[-1] > obv_e20[-1])
    s20_gt_s47 = bool(ma20 and ma47 and ma20 > ma47)
    c_gt_e20 = bool(ema20 and c > ema20)
    c_gt_s47 = bool(ma47 and c > ma47)
    prev_c_gt_e20 = bool(n >= 2 and ema20_prev and C[-2] > ema20_prev)

    # V8.1 table K棒 (11/11 exact)
    if c_gt_e20 and s20_gt_s47 and s2_obv_val > 0:
        v81_k, v81_k_code = "黃K 多方", "yellow"
    elif (not c_gt_e20) and s2_obv_val <= 0:
        v81_k, v81_k_code = "黑K 出場", "black"
    else:
        v81_k, v81_k_code = "觀察", "neutral"

    # Main chart Signal Candles color (11/11 exact)
    if c_gt_e20 and s20_gt_s47 and obv_gt_s20:
        sc_k, sc_k_code = "🟡 黃K（標準多方）", "yellow"
    elif c_gt_e20 and obv_gt_s20 and (not s20_gt_s47) and c_gt_s47:
        sc_k, sc_k_code = "🟣 紫紅K（多方預備／站上MA47）", "purple"
    elif c_gt_e20 and s20_gt_s47 and (not obv_gt_s20):
        sc_k, sc_k_code = "🟣 紫紅K（高檔量能分歧）", "purple"
    elif c_gt_e20 and obv_gt_s20 and (not s20_gt_s47) and (not c_gt_s47):
        sc_k, sc_k_code = "🔵 藍K（低位抄底觀察）", "blue"
    elif (not c_gt_e20) and prev_c_gt_e20 and (not obv_gt_s20) and c_gt_s47:
        sc_k, sc_k_code = "🟩 實心綠K（高檔破EMA20強警示）", "green_exit"
    elif (not c_gt_e20) and c < o and obv_gt_e20:
        sc_k, sc_k_code = "⬛ 黑K（破EMA20收黑警示）", "black"
    else:
        sc_k, sc_k_code = "⬜ 原色（觀望）", "raw"

    if v81_k_code == "yellow" and s2_score >= 65:
        s2_lamp, s2_lamp_code = "🟡 黃K強勢多方", "green"
    elif v81_k_code == "yellow":
        s2_lamp, s2_lamp_code = "🟡 黃K偏多（待加溫）", "yellow"
    elif v81_k_code == "black" or sc_k_code in ("green_exit", "black"):
        s2_lamp, s2_lamp_code = "⬛ 黑K出場警示", "red"
    elif sc_k_code in ("purple", "blue"):
        s2_lamp, s2_lamp_code = "🟣 紫/藍K起漲觀察", "blue"
    else:
        s2_lamp, s2_lamp_code = "⚪ 觀察等待", "gray"

    # =========================================================================
    # STRATEGY 3: 26.5-Year Cross-Generation Champion (H1_Blend50 v2.0)
    # =========================================================================
    cfg = STRATEGY3_CONFIG
    w1, w2 = float(cfg.get("w_s1", 0.50)), float(cfg.get("w_s2", 0.50))
    s3_base = w1 * s1_score + w2 * s2_score
    s3_score = int(round(max(0.0, min(100.0, s3_base))))
    max_atr = float(cfg.get("max_dist_atr", 2.0))
    min_blend = float(cfg.get("entry_min_blend", 65))
    s3_overheat_ok = dist_ma20_atr is None or dist_ma20_atr <= max_atr

    s3_reasons = [
        f"對稱融合評分：0.5×S1({s1_score}) + 0.5×S2({s2_score}) = {s3_base:.1f}（門檻 ≥ {int(min_blend)}）",
        f"S2 原版黃K多方：{'✅ 成立（C>EMA20 & SMA20>SMA47 & OBV>SMA20）' if v81_k_code == 'yellow' else '❌ 未成立（目前：' + v81_k + '）'}",
        f"不追高乖離鎖：{'✅ 健康（' + str(dist_ma20_atr) + ' ATR ≤ ' + str(max_atr) + '）' if s3_overheat_ok else '⚠️ 過熱（' + str(dist_ma20_atr) + ' ATR > ' + str(max_atr) + '）'}",
        f"大盤季線鎖：{'✅ 順風（≥ MA60）' if mkt_ma60_ok else '🔒 逆風（< MA60，暫緩積極買進）'}",
        f"挑股加分項：{'🔥 KC 1.5 已點火（第一優先順位）' if kc15_ignited else '未觸發 KC 1.5（依貼月線排序）'}｜OBV {s2_obv_state}",
    ]
    if s2_abn != "正常":
        s3_reasons.append(f"⚠️ 量價異常提醒：{s2_abn}")

    s3_core_ok = (v81_k_code == "yellow") and (s3_base >= min_blend) and s3_overheat_ok
    if s3_core_ok and mkt_ma60_ok and kc15_ignited:
        s3_lamp, s3_lamp_code = "🔥 26年冠軍點火買進", "green"
    elif s3_core_ok and mkt_ma60_ok:
        s3_lamp, s3_lamp_code = "🟢 最佳融合買進", "green"
    elif s3_core_ok and not mkt_ma60_ok:
        s3_lamp, s3_lamp_code = "⭐ 雙強達標(大盤季線鎖)", "yellow"
    elif v81_k_code == "yellow" and s3_base >= min_blend and not s3_overheat_ok:
        s3_lamp, s3_lamp_code = "🟠 強勢過熱・續抱勿追", "orange"
    elif v81_k_code == "black" or (ma47 and c < ma47):
        s3_lamp, s3_lamp_code = "🔴 破線退場警戒", "red"
    elif s3_base >= 55 and (v81_k_code == "yellow" or sc_k_code in ("purple", "blue")):
        s3_lamp, s3_lamp_code = "🔵 融合蓄勢觀察", "blue"
    else:
        s3_lamp, s3_lamp_code = "⚪ 空手觀望", "gray"
    s3_bonus = 0.0

    adx_label = "趨勢" if (adx_v is not None and adx_v >= 25) else ("醞釀" if (adx_v is not None and adx_v >= 20) else "盤整")

    return {
        "ok": True,
        "code": info["code"],
        "symbol": info["symbol"],
        "name": info["name"],
        "region": info["region"],
        "exchange": info["exchange"],
        "date": bars[-1]["date"],
        "price": {
            "open": round(o, 2), "high": round(h, 2), "low": round(l, 2), "close": round(c, 2),
            "ret_1d": ret_1d, "ret_5d": ret_5d, "ret_20d": ret_20d,
            "volume": int(v), "gap_pct": gap_pct, "dist_60h_pct": dist_60h_pct,
        },
        "mas": {
            "sma20": round(ma20, 2) if ma20 else None,
            "ema20": round(ema20, 2) if ema20 else None,
            "sma47": round(ma47, 2) if ma47 else None,
            "sma60": round(ma60, 2) if ma60 else None,
            "sma80": round(ma80, 2) if ma80 else None,
            "sma100": round(ma100, 2) if ma100 else None,
            "sma120": round(ma120, 2) if ma120 else None,
            "kc15_up": kc15_up, "kc20_up": kc20_up, "kc20_dn": kc20_dn,
        },
        "metrics": {
            "dist_ma20_pct": dist_ma20_pct, "dist_ma120_pct": dist_ma120_pct,
            "dist_ma20_atr": dist_ma20_atr, "atr14": round(atr14, 2) if atr14 else None,
            "atr_pct": atr_adx["atr_pct"], "adx": adx_v, "adx_label": adx_label,
            "rvol20": rvol20_s2, "rvol47": rvol47_s2,
            "rs20_b1": rs20_1, "rs20_b2": rs20_2, "rs5_b1": rs5_1, "rs5_b2": rs5_2,
            "rs20_state": rs20_state, "kc15_ignited": kc15_ignited,
            "vp": vp, "b1_label": b1.get("label"), "b2_label": b2.get("label"),
            "mkt_ma60_ok": mkt_ma60_ok, "b1_bull": b1.get("bull"), "b2_bull": b2.get("bull"),
        },
        "strategy1": {
            "name": "原本策略（MSBK 自研系統 V3.13）",
            "score": s1_score, "lamp": s1_lamp, "lamp_code": s1_lamp_code,
            "matrix": s1_matrix, "kc15": kc15_ignited,
            "pillars": [
                {"name": "價格趨勢與結構", "score": s1_tr, "max": 25},
                {"name": "分價量 120 籌碼", "score": s1_vp, "max": 15},
                {"name": "相對強弱 RS (5/20日)", "score": s1_rs, "max": 20},
                {"name": "OBV 能量潮", "score": s1_obv_pts, "max": 15},
                {"name": "成交量與量比", "score": s1_vol, "max": 15},
                {"name": "兩市環境與 ADX", "score": s1_env, "max": 10},
            ],
            "gates": {
                "mkt_ma60": mkt_ma60_ok,
                "not_overheat": overheat_ok,
                "a_matrix_70": bool(s1_matrix == "A" and s1_score >= 70),
            },
            "exits": {
                "hard_stop_8pct": round(c * 0.92, 2),
                "ratchet_trigger_15pct": round(c * 1.15, 2),
                "ma20": round(ma20, 2) if ma20 else None,
                "ma47": round(ma47, 2) if ma47 else None,
            },
        },
        "strategy2": {
            "name": "剛破解原則（TV 原版 V8.1 ＋ Signal Candles）",
            "score": s2_score, "lamp": s2_lamp, "lamp_code": s2_lamp_code,
            "v81_k": v81_k, "v81_k_code": v81_k_code,
            "signal_candle": sc_k, "signal_candle_code": sc_k_code,
            "obv_state": s2_obv_state, "obv_value": s2_obv_val,
            "vol_label": s2_vol_label, "anomaly": s2_abn,
            "pillars": [
                {"name": "價格站上 EMA20 / SMA47", "score": s2_price, "max": 20},
                {"name": "OBV Z-Score vs 訊號白線", "score": s2_obv_pts, "max": 20},
                {"name": "20日 RS 雙市相對強弱", "score": s2_rs, "max": 20},
                {"name": "成交量能（爆量/放量）", "score": s2_vol, "max": 15},
                {"name": "分價量 120 籌碼位置", "score": s2_vp, "max": 10},
                {"name": "兩市大盤環境", "score": s2_env, "max": 15},
            ],
        },
        "strategy3": {
            "name": cfg.get("name", "雙強融合最佳組合"),
            "config_id": cfg.get("id"),
            "score": s3_score, "base_blend": round(s3_base, 1), "bonus": round(s3_bonus, 1),
            "lamp": s3_lamp, "lamp_code": s3_lamp_code,
            "weights": {"s1": w1, "s2": w2},
            "reasons": s3_reasons if s3_reasons else ["各項指標呈中性，維持觀察"],
            "entry_rule": cfg.get("entry_desc", ""),
            "exit_rule": cfg.get("exit_desc", ""),
        },
    }


def compute_s2_s3_from_bars(
    bars: List[Dict[str, Any]],
    s1_score: int,
    b1_bull: bool,
    b2_bull: bool,
    mkt_ma60_ok: bool,
    rs20_state: str,
    vp_zone_code: str,
    dist_ma20_atr: Optional[float],
    kc15_ignited: bool,
) -> Dict[str, Any]:
    """
    重用 stock_signal_engine 已抓好的日線 bars 與策略一 S1 總分，零額外網路請求即時算出：
    - 策略二（剛破解 TradingView 原版 V8.1 ＋ Signal Candles）
    - 策略三（26.5 年雙市場實證冠軍 H1_Blend50）
    """
    _load_strategy3_config()
    n = len(bars)
    C = [b["close"] for b in bars]
    O = [b["open"] for b in bars]
    H = [b["high"] for b in bars]
    L = [b["low"] for b in bars]
    V = [b["volume"] for b in bars]
    c, o, h, v = C[-1], O[-1], H[-1], V[-1]

    s20_s = _sma_series(C, 20)
    e20_s = _ema_series(C, 20)
    s47_s = _sma_series(C, 47)
    s60_s = _sma_series(C, 60)
    s80_s = _sma_series(C, 80)
    s100_s = _sma_series(C, 100)
    s120_s = _sma_series(C, 120)

    ma20 = s20_s[-1]
    ema20, ema20_prev = e20_s[-1], (e20_s[-2] if n >= 2 else None)
    ma47 = s47_s[-1]
    ma60, ma80, ma100, ma120 = s60_s[-1], s80_s[-1], s100_s[-1], s120_s[-1]

    trs = [H[0] - L[0]] + [max(H[i] - L[i], abs(H[i] - C[i - 1]), abs(L[i] - C[i - 1])) for i in range(1, n)]
    atr10 = _rma_series(trs, 10)[-1]
    kc20_up = round(ema20 + 2.0 * atr10, 2) if (ema20 and atr10) else None
    kc20_dn = round(ema20 - 2.0 * atr10, 2) if (ema20 and atr10) else None

    v20_inc = _sma(V, 20)
    rvol20_s2 = round(v / v20_inc, 2) if (v20_inc and v20_inc > 0) else None

    # OBV & Cracked OBV Z-Score (35.6 * (OBV - SMA21) / STD60 vs EMA9)
    obv = [0.0] * n
    for i in range(1, n):
        if C[i] > C[i - 1]:
            obv[i] = obv[i - 1] + V[i]
        elif C[i] < C[i - 1]:
            obv[i] = obv[i - 1] - V[i]
        else:
            obv[i] = obv[i - 1]

    obv_s20 = _sma_series(obv, 20)
    obv_s21 = _sma_series(obv, 21)
    obv_e20 = _ema_series(obv, 20)
    obv_z = [0.0] * n
    for i in range(59, n):
        if obv_s21[i] is not None:
            sub = obv[i - 59 : i + 1]
            mu = sum(sub) / 60.0
            sd = math.sqrt(max(0.0, sum((x - mu) ** 2 for x in sub) / 60.0))
            if sd > 0:
                obv_z[i] = 35.6 * (obv[i] - obv_s21[i]) / sd
    obv_z_sig = _ema_series(obv_z, 9)
    s2_obv_val = round(obv_z[-1], 1)
    s2_obv_sig_val = obv_z_sig[-1] if obv_z_sig[-1] is not None else 0.0
    if s2_obv_val > 0 and s2_obv_val > s2_obv_sig_val:
        s2_obv_state, s2_obv_pts = "持續多頭", 20
    elif s2_obv_val > 0:
        s2_obv_state, s2_obv_pts = "多頭轉弱", 12
    elif s2_obv_val > s2_obv_sig_val:
        s2_obv_state, s2_obv_pts = "空頭轉強", 8
    else:
        s2_obv_state, s2_obv_pts = "持續空頭", 0

    # Strategy 2 Pillars
    s2_price = (10 if (ema20 and c > ema20) else 0) + (10 if (ma47 and c > ma47) else 0)
    s2_rs = 20 if rs20_state == "beat_both" else (0 if rs20_state == "lag_both" else 10)
    if rvol20_s2 is None:
        s2_vol_label, s2_vol = "正常", 0
    elif rvol20_s2 >= 2.0:
        s2_vol_label, s2_vol = "爆量", 15
    elif rvol20_s2 >= 1.5:
        s2_vol_label, s2_vol = "放量", 10
    elif rvol20_s2 < 0.70:
        s2_vol_label, s2_vol = "量縮", 0
    else:
        s2_vol_label, s2_vol = "正常", 0

    hi20_prev = max(H[-21:-1]) if n >= 21 else max(H)
    if rvol20_s2 and rvol20_s2 >= 2.0 and c < o:
        s2_abn = "爆量收黑"
    elif rvol20_s2 and rvol20_s2 < 0.70 and h >= hi20_prev:
        s2_abn = "量縮創高"
    else:
        s2_abn = "正常"

    zc_norm = vp_zone_code or ""
    if zc_norm == "above_vah":
        s2_vp = 10
    elif zc_norm in ("in_above_poc", "in_value_above_poc"):
        s2_vp = 5
    else:
        s2_vp = 0

    s2_env = 15 if (b1_bull and b2_bull) else (8 if (b1_bull or b2_bull) else 0)
    s2_score = int(s2_price + s2_obv_pts + s2_rs + s2_vol + s2_vp + s2_env)

    obv_gt_s20 = bool(obv_s20[-1] is not None and obv[-1] > obv_s20[-1])
    obv_gt_e20 = bool(obv_e20[-1] is not None and obv[-1] > obv_e20[-1])
    s20_gt_s47 = bool(ma20 and ma47 and ma20 > ma47)
    c_gt_e20 = bool(ema20 and c > ema20)
    c_gt_s47 = bool(ma47 and c > ma47)
    prev_c_gt_e20 = bool(n >= 2 and ema20_prev and C[-2] > ema20_prev)

    if c_gt_e20 and s20_gt_s47 and s2_obv_val > 0:
        v81_k, v81_k_code = "黃K 多方", "yellow"
    elif (not c_gt_e20) and s2_obv_val <= 0:
        v81_k, v81_k_code = "黑K 出場", "black"
    else:
        v81_k, v81_k_code = "觀察", "neutral"

    if c_gt_e20 and s20_gt_s47 and obv_gt_s20:
        sc_k, sc_k_code = "🟡 黃K（標準多方）", "yellow"
    elif c_gt_e20 and obv_gt_s20 and (not s20_gt_s47) and c_gt_s47:
        sc_k, sc_k_code = "🟣 紫紅K（多方預備／站上MA47）", "purple"
    elif c_gt_e20 and s20_gt_s47 and (not obv_gt_s20):
        sc_k, sc_k_code = "🟣 紫紅K（高檔量能分歧）", "purple"
    elif c_gt_e20 and obv_gt_s20 and (not s20_gt_s47) and (not c_gt_s47):
        sc_k, sc_k_code = "🔵 藍K（低位抄底觀察）", "blue"
    elif (not c_gt_e20) and prev_c_gt_e20 and (not obv_gt_s20) and c_gt_s47:
        sc_k, sc_k_code = "🟩 實心綠K（高檔破EMA20強警示）", "green_exit"
    elif (not c_gt_e20) and c < o and obv_gt_e20:
        sc_k, sc_k_code = "⬛ 黑K（破EMA20收黑警示）", "black"
    else:
        sc_k, sc_k_code = "⬜ 原色（觀望）", "raw"

    if v81_k_code == "yellow" and s2_score >= 65:
        s2_lamp, s2_lamp_code, s2_short = "🟡 黃K強勢多方", "green", "黃K強"
    elif v81_k_code == "yellow":
        s2_lamp, s2_lamp_code, s2_short = "🟡 黃K偏多（待加溫）", "yellow", "黃K偏多"
    elif v81_k_code == "black" or sc_k_code in ("green_exit", "black"):
        s2_lamp, s2_lamp_code, s2_short = "⬛ 黑K出場警示", "red", "黑K出"
    elif sc_k_code in ("purple", "blue"):
        s2_lamp, s2_lamp_code, s2_short = "🟣 紫/藍K起漲觀察", "blue", "起漲觀"
    else:
        s2_lamp, s2_lamp_code, s2_short = "⚪ 觀察等待", "gray", "觀察"

    # Strategy 3: H1_Blend50 (26.5-Year Champion)
    cfg = STRATEGY3_CONFIG
    w1, w2 = float(cfg.get("w_s1", 0.50)), float(cfg.get("w_s2", 0.50))
    s3_base = w1 * float(s1_score) + w2 * float(s2_score)
    s3_score = int(round(max(0.0, min(100.0, s3_base))))
    max_atr = float(cfg.get("max_dist_atr", 2.0))
    min_blend = float(cfg.get("entry_min_blend", 65))
    s3_overheat_ok = dist_ma20_atr is None or dist_ma20_atr <= max_atr
    s3_core_ok = (v81_k_code == "yellow") and (s3_base >= min_blend) and s3_overheat_ok
    s3_entry_ready = bool(s3_core_ok and mkt_ma60_ok)

    if s3_entry_ready and kc15_ignited:
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "🔥 冠軍點火買進", "green", "🔥", "點火買"
    elif s3_entry_ready:
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "🟢 最佳融合買進", "green", "🟢", "融合買"
    elif s3_core_ok and not mkt_ma60_ok:
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "⭐ 雙強達標(大盤鎖)", "yellow", "⭐", "候選"
    elif v81_k_code == "yellow" and s3_base >= min_blend and not s3_overheat_ok:
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "🟠 強勢過熱・續抱勿追", "orange", "🟠", "勿追"
    elif v81_k_code == "black" or (ma47 and c < ma47):
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "🔴 破線退場警戒", "red", "🔴", "警戒"
    elif s3_base >= 55 and (v81_k_code == "yellow" or sc_k_code in ("purple", "blue")):
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "🔵 融合蓄勢觀察", "blue", "🔵", "蓄勢"
    else:
        s3_lamp, s3_lamp_code, s3_e, s3_lbl = "⚪ 空手觀望", "gray", "⚪", "觀望"

    s3_checks = [
        {"key": "blend", "name": f"雙強對稱融合分 ≥ {int(min_blend)}", "passed": s3_base >= min_blend, "detail": f"0.5×S1({s1_score}) + 0.5×S2({s2_score}) = {s3_base:.1f}"},
        {"key": "yellow_k", "name": "S2 原版黃K多方成立", "passed": v81_k_code == "yellow", "detail": f"目前：{v81_k}（主圖：{sc_k}）"},
        {"key": "atr", "name": f"不追高乖離 ≤ +{max_atr} ATR", "passed": s3_overheat_ok, "detail": f"距 MA20：{dist_ma20_atr:+.2f} ATR" if dist_ma20_atr is not None else "無資料"},
        {"key": "mkt", "name": "大盤季線順風 (≥ MA60)", "passed": mkt_ma60_ok, "detail": "順風放行" if mkt_ma60_ok else "大盤在季線下（暫緩買進）"},
    ]
    s3_reasons = [
        f"對稱融合評分：0.5×S1({s1_score}) + 0.5×S2({s2_score}) = {s3_base:.1f}（門檻 ≥ {int(min_blend)}）",
        f"S2 原版黃K多方：{'✅ 成立（C>EMA20 & SMA20>SMA47 & OBV>SMA20）' if v81_k_code == 'yellow' else '❌ 未成立（目前：' + v81_k + '）'}",
        f"不追高乖離鎖：{'✅ 健康（' + str(dist_ma20_atr) + ' ATR ≤ ' + str(max_atr) + '）' if s3_overheat_ok else '⚠️ 過熱（' + str(dist_ma20_atr) + ' ATR > ' + str(max_atr) + '）'}",
        f"大盤季線鎖：{'✅ 順風（≥ MA60）' if mkt_ma60_ok else '🔒 逆風（< MA60，暫緩積極買進）'}",
        f"挑股加分項：{'🔥 KC 1.5 已點火（第一優先順位）' if kc15_ignited else '未觸發 KC 1.5（依貼月線排序）'}｜OBV {s2_obv_state}",
    ]
    if s2_abn != "正常":
        s3_reasons.append(f"⚠️ 量價異常提醒：{s2_abn}")

    return {
        "s1_score": int(s1_score),
        "strategy2": {
            "name": "策略二｜TV 原版 V8.1 ＋ Signal Candles",
            "score": s2_score,
            "lamp": s2_lamp,
            "lamp_code": s2_lamp_code,
            "short_label": s2_short,
            "v81_k": v81_k,
            "v81_k_code": v81_k_code,
            "signal_candle": sc_k,
            "signal_candle_code": sc_k_code,
            "obv_state": s2_obv_state,
            "obv_value": s2_obv_val,
            "vol_label": s2_vol_label,
            "rvol20_s2": rvol20_s2,
            "anomaly": s2_abn,
            "pillars": [
                {"name": "價格站上 EMA20 / SMA47", "score": s2_price, "max": 20},
                {"name": "OBV Z-Score vs 訊號白線", "score": s2_obv_pts, "max": 20},
                {"name": "20日 RS 雙市相對強弱", "score": s2_rs, "max": 20},
                {"name": "成交量能（爆量/放量）", "score": s2_vol, "max": 15},
                {"name": "分價量 120 籌碼位置", "score": s2_vp, "max": 10},
                {"name": "兩市大盤環境", "score": s2_env, "max": 15},
            ],
            "mas": {
                "sma20": round(ma20, 2) if ma20 else None,
                "ema20": round(ema20, 2) if ema20 else None,
                "sma47": round(ma47, 2) if ma47 else None,
                "sma60": round(ma60, 2) if ma60 else None,
                "sma80": round(ma80, 2) if ma80 else None,
                "sma100": round(ma100, 2) if ma100 else None,
                "sma120": round(ma120, 2) if ma120 else None,
                "kc20_up": kc20_up,
                "kc20_dn": kc20_dn,
            },
        },
        "strategy3": {
            "name": cfg.get("name", "雙強融合最佳組合 v2.0（H1_Blend50）"),
            "config_id": cfg.get("id", "H1_Blend50"),
            "score": s3_score,
            "base_blend": round(s3_base, 1),
            "lamp": s3_lamp,
            "lamp_code": s3_lamp_code,
            "short_emoji": s3_e,
            "short_label": s3_lbl,
            "core_ok": s3_core_ok,
            "entry_ready": s3_entry_ready,
            "kc15_ignited": kc15_ignited,
            "checks": s3_checks,
            "reasons": s3_reasons,
            "entry_rule": cfg.get("entry_desc", ""),
            "exit_rule": cfg.get("exit_desc", ""),
        },
    }


def _http_get_text(url: str, timeout: int = 8) -> Optional[str]:
    req_headers = dict(HEADERS)
    req_headers["Accept-Encoding"] = "gzip, deflate"
    try:
        req = urllib.request.Request(url, headers=req_headers)
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            raw = resp.read()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip":
                raw = gzip.decompress(raw)
            elif enc == "deflate":
                raw = zlib.decompress(raw)
            return raw.decode("utf-8", errors="ignore")
    except Exception:
        return None


def _shorten_sentences(text: str, max_chars: int = 340) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_chars:
        return clean
    parts = re.split(r"(?<=[.!?])\s+", clean)
    out = ""
    for p in parts:
        if out and len(out) + 1 + len(p) > max_chars:
            break
        out = f"{out} {p}".strip() if out else p
    if not out:
        out = clean[:max_chars].rsplit(" ", 1)[0] + "..."
    return out


def _translate_zh_tw(text: str, timeout: int = 4) -> Optional[str]:
    if not text or not text.strip():
        return None
    try:
        u = (
            "https://translate.googleapis.com/translate_a/single"
            "?client=gtx&sl=en&tl=zh-TW&dt=t&q=" + urllib.parse.quote(text)
        )
        raw = _http_get_json(u, timeout=timeout, retries=0)
        if isinstance(raw, list) and raw and isinstance(raw[0], list):
            zh = "".join(seg[0] for seg in raw[0] if isinstance(seg, list) and seg and seg[0])
            return zh.strip() or None
    except Exception:
        pass
    return None


def _get_yf_crumb_opener(force: bool = False):
    now = time.time()
    if (not force) and _YF_CRUMB_STATE["opener"] and _YF_CRUMB_STATE["crumb"] and (now - _YF_CRUMB_STATE["ts"] < 1800.0):
        return _YF_CRUMB_STATE["opener"], _YF_CRUMB_STATE["crumb"]
    try:
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=SSL_CTX),
        )
        opener.addheaders = [("User-Agent", HEADERS["User-Agent"])]
        try:
            opener.open("https://fc.yahoo.com", timeout=5)
        except Exception:
            pass
        crumb = opener.open("https://query2.finance.yahoo.com/v1/test/getcrumb", timeout=6).read().decode("utf-8").strip()
        if crumb:
            _YF_CRUMB_STATE.update({"opener": opener, "crumb": crumb, "ts": now})
            return opener, crumb
    except Exception:
        pass
    return None, ""


def _fetch_yf_asset_profile(symbol: str) -> Dict[str, Any]:
    enc = urllib.parse.quote(symbol, safe="")
    sector, industry, summary_en = "", "", ""
    for attempt in range(2):
        opener, crumb = _get_yf_crumb_opener(force=(attempt == 1))
        if not opener or not crumb:
            continue
        try:
            u = (
                f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{enc}"
                f"?modules=assetProfile,fundProfile&crumb={urllib.parse.quote(crumb)}"
            )
            raw = json.loads(opener.open(u, timeout=7).read().decode("utf-8"))
            res_list = ((raw.get("quoteSummary") or {}).get("result") or [])
            if res_list:
                ap = res_list[0].get("assetProfile") or {}
                fp = res_list[0].get("fundProfile") or {}
                sector = str(ap.get("sector") or "").strip()
                industry = str(ap.get("industry") or fp.get("categoryName") or "").strip()
                summary_en = str(ap.get("longBusinessSummary") or "").strip()
                if not summary_en and fp.get("family"):
                    summary_en = f"ETF / Fund managed by {fp.get('family')} ({fp.get('categoryName') or 'Fund'})."
                break
        except Exception:
            continue

    if not sector and not industry and not summary_en:
        sr = _http_get_json(f"https://query1.finance.yahoo.com/v1/finance/search?q={enc}&quotesCount=1&newsCount=0", timeout=5, retries=0)
        quotes = (sr or {}).get("quotes") or []
        if quotes:
            sector = str(quotes[0].get("sectorDisp") or quotes[0].get("sector") or "").strip()
            industry = str(quotes[0].get("industryDisp") or quotes[0].get("industry") or "").strip()

    short_en = _shorten_sentences(summary_en, 340) if summary_en else ""
    sec_zh = _SECTOR_ZH.get(sector, sector)
    ind_zh, biz_zh = industry, short_en

    # Single fast zh-TW translation for both industry & business summary
    to_tr = []
    if industry:
        to_tr.append(industry)
    if short_en:
        to_tr.append(short_en)
    if to_tr:
        tr = _translate_zh_tw("\n".join(to_tr), timeout=4)
        if tr:
            lines = [ln.strip() for ln in tr.split("\n") if ln.strip()]
            if industry and short_en and len(lines) >= 2:
                ind_zh = lines[0]
                biz_zh = " ".join(lines[1:])
            elif short_en and not industry:
                biz_zh = tr
            elif industry and not short_en:
                ind_zh = tr

    ind_parts = [p for p in (sec_zh, ind_zh) if p]
    ind_label = "・".join(dict.fromkeys(ind_parts))
    return {
        "industry": ind_label,
        "business": biz_zh,
        "company_name": "",
        "source": "Yahoo Finance" if (ind_label or biz_zh) else "",
    }


def fetch_company_profile(info: Dict[str, Any]) -> Dict[str, Any]:
    """抓取個股產業類別與主要營業項目（台股優先取 Yahoo奇摩股市繁中官方資料，美股取 Yahoo Finance 並轉繁中）。"""
    sym = info["symbol"]
    now = time.time()
    cached = _PROFILE_CACHE.get(sym)
    if cached and (now - cached[0]) < _PROFILE_TTL:
        return cached[1]

    out: Dict[str, Any] = {"industry": "", "business": "", "company_name": "", "source": ""}
    if info["region"] == "TW":
        html_txt = _http_get_text(f"https://tw.stock.yahoo.com/quote/{urllib.parse.quote(sym, safe='')}/profile", timeout=6)
        if html_txt:
            def _extract_lbl(lbl: str) -> str:
                idx = html_txt.find(lbl)
                if idx == -1:
                    return ""
                seg = re.sub(r"<[^>]+>", "|", html_txt[idx : idx + 650])
                parts = [_html.unescape(p).strip() for p in seg.split("|") if p.strip()]
                if len(parts) > 1 and parts[1] not in ("-", "－", "—", "--"):
                    return re.sub(r"\s+", " ", parts[1]).strip()
                return ""

            ind = _extract_lbl("產業類別")
            if ind.startswith("櫃") and len(ind) > 1:
                ind = ind[1:]
            biz = _extract_lbl("主要經營業務")
            cname = _extract_lbl("公司名稱")
            track_idx = _extract_lbl("追蹤指數")
            issuer = _extract_lbl("發行公司") or _extract_lbl("經理公司")

            if biz:
                out = {"industry": ind, "business": biz, "company_name": cname, "source": "Yahoo奇摩股市"}
            elif track_idx:
                etf_desc = f"指數股票型基金（ETF），追蹤標的指數：{track_idx}" + (f"（發行商：{issuer}）" if issuer else "")
                out = {"industry": "ETF 指數基金", "business": etf_desc, "company_name": cname, "source": "Yahoo奇摩股市"}
            elif ind:
                out = {"industry": ind, "business": "", "company_name": cname, "source": "Yahoo奇摩股市"}

        if not out["business"]:
            fb = _fetch_yf_asset_profile(sym)
            if fb.get("business"):
                out["business"] = fb["business"]
                if not out["industry"]:
                    out["industry"] = fb.get("industry", "")
                if not out["source"]:
                    out["source"] = fb.get("source", "")
    else:
        out = _fetch_yf_asset_profile(sym)

    if out.get("business") or out.get("industry"):
        _PROFILE_CACHE[sym] = (now, out)
    return out


def analyze_stock(raw_code: str, force: bool = False) -> Dict[str, Any]:
    info = resolve_symbol(raw_code)
    cache_key = f"{info['region']}:{info['code']}"
    now = time.time()
    if not force and cache_key in _STOCK_CACHE and (now - _STOCK_CACHE[cache_key][0]) < _STOCK_TTL:
        return _STOCK_CACHE[cache_key][1]

    # Fetch benchmarks, daily bars, and company business profile in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_bench = ex.submit(get_benchmarks, info["region"])
        f_bars = ex.submit(fetch_yahoo_daily, info["symbol"], "1y")
        f_prof = ex.submit(fetch_company_profile, dict(info)) if not info.get("alt_symbol") else None
        bench = f_bench.result()
        res = f_bars.result()
        profile = f_prof.result() if f_prof else None

    if (not res) and info.get("alt_symbol"):
        res = fetch_yahoo_daily(info["alt_symbol"], "1y")
        if res:
            info["symbol"] = info["alt_symbol"]
            info["exchange"] = "TPEx"
    if not res:
        return {"ok": False, "error": f"查無代號「{raw_code}」之日線資料，請確認台股 4 碼代號（如 2330、3491）或美股代碼（如 NVDA、AAPL）。"}

    if profile is None:
        profile = fetch_company_profile(info)

    # Fill Chinese / Yahoo company name if not in our local dictionary
    if info["name"] == info["code"]:
        if profile.get("company_name"):
            info["name"] = profile["company_name"]
        else:
            meta = res.get("meta") or {}
            info["name"] = meta.get("shortName") or meta.get("longName") or info["code"]

    out = evaluate_bars(info, res["bars"], bench)
    out["profile"] = {
        "industry": profile.get("industry") or "",
        "business": profile.get("business") or "",
        "source": profile.get("source") or "",
    }
    _STOCK_CACHE[cache_key] = (now, out)
    return out


CLOUD_PREFS_URL = os.environ.get("CLOUD_PREFS_URL", "https://ai-report-r46j.vercel.app/api/prefs")

# AI 晨報 22 檔上市櫃核心追蹤股（強制保底納入，即使量縮也不漏掃；4 檔興櫃因無標準日線不納入）
CORE_AI_TW_WATCHLIST = [
    ("3081", "聯亞", "TWO"), ("4749", "新應材", "TWO"), ("4989", "榮科", "TW"),
    ("8431", "匯鑽科", "TWO"), ("2449", "京元電", "TW"), ("6789", "采鈺", "TW"),
    ("6683", "雍智科技", "TWO"), ("6274", "台燿", "TWO"), ("3711", "日月光投控", "TW"),
    ("3055", "蔚華科", "TW"), ("2313", "華通", "TW"), ("8358", "金居", "TWO"),
    ("8021", "尖點", "TW"), ("6442", "光聖", "TW"), ("7712", "博盛半導體", "TWO"),
    ("4720", "德淵", "TW"), ("6127", "九豪", "TWO"), ("3481", "群創", "TW"),
    ("2330", "台積電", "TW"), ("3443", "創意", "TW"), ("1303", "南亞", "TW"),
    ("7792", "安葆", "TWO"), ("0050", "元大台灣50", "TW"), ("00757", "統一FANG+", "TW"),
]


def _fetch_cloud_custom_watchlist() -> Dict[str, List[Dict[str, Any]]]:
    """唯讀拉取使用者晨報雲端自選股（TW / US），不寫入任何資料，確保自選股永遠強制納入掃描。"""
    out: Dict[str, List[Dict[str, Any]]] = {"TW": [], "US": []}
    try:
        raw = _http_get_json(CLOUD_PREFS_URL, timeout=6, retries=0)
        custom = ((raw or {}).get("prefs") or {}).get("custom") or {}
        for m in ("TW", "US"):
            arr = custom.get(m) or []
            if isinstance(arr, list):
                out[m] = [x for x in arr if isinstance(x, dict) and (x.get("symbol") or x.get("code"))]
    except Exception:
        pass
    return out


def fetch_tw_full_market_universe(
    min_lots: int = 500,
    min_value_twd: float = 30_000_000.0,
    cloud_tw: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], set]:
    """
    動態抓取台灣全市場上市（TWSE）與上櫃（TPEx）活躍個股清單，並強制併入：
    - AI 晨報 22 檔上市櫃核心追蹤股 + 0050/00757
    - 使用者雲端自選台股（唯讀同步，量縮 < 500 張亦強制納入）
    """
    merged: Dict[str, Dict[str, Any]] = {}
    watch_codes = {c for c, _, _ in CORE_AI_TW_WATCHLIST}

    # 1. 上市 TWSE STOCK_DAY_ALL (gzip + 22s timeout for GitHub Actions overseas runners)
    twse_raw = _http_get_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", timeout=22, retries=2)
    if isinstance(twse_raw, list):
        for r in twse_raw:
            code = str(r.get("Code") or "").strip()
            name = str(r.get("Name") or code).strip()
            if len(code) != 4 or not code.isdigit() or code.startswith("00"):
                continue
            try:
                vol_sh = float(str(r.get("TradeVolume") or "0").replace(",", ""))
                val_twd = float(str(r.get("TradeValue") or "0").replace(",", ""))
            except Exception:
                continue
            if vol_sh >= min_lots * 1000 and val_twd >= min_value_twd:
                merged[code] = {
                    "code": code, "symbol": f"{code}.TW", "name": name,
                    "region": "TW", "exchange": "TWSE", "_val": val_twd,
                }

    # 2. 上櫃 TPEx tpex_mainboard_quotes
    tpex_raw = _http_get_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes", timeout=22, retries=2)
    if isinstance(tpex_raw, list):
        for r in tpex_raw:
            code = str(r.get("SecuritiesCompanyCode") or "").strip()
            name = str(r.get("CompanyName") or code).strip()
            if len(code) != 4 or not code.isdigit() or code.startswith("00"):
                continue
            try:
                vol_sh = float(str(r.get("TradingShares") or "0").replace(",", ""))
                val_twd = float(str(r.get("TransactionAmount") or "0").replace(",", ""))
            except Exception:
                continue
            if vol_sh >= min_lots * 1000 and val_twd >= min_value_twd:
                merged[code] = {
                    "code": code, "symbol": f"{code}.TWO", "name": name,
                    "region": "TW", "exchange": "TPEx", "_val": val_twd,
                }

    # Fallback if official OpenAPIs are temporarily under maintenance
    if len(merged) < 200:
        for c, nm, mkt in TW_UNIVERSE:
            merged.setdefault(c, {
                "code": c, "symbol": f"{c}.{mkt}", "name": nm,
                "region": "TW", "exchange": "TPEx" if mkt == "TWO" else "TWSE", "_val": 1e7,
            })

    # Force-include all 22 AI core listed/OTC watchlist stocks + ETFs (even on low-volume days)
    for c, nm, mkt in CORE_AI_TW_WATCHLIST:
        merged.setdefault(c, {
            "code": c, "symbol": f"{c}.{mkt}", "name": nm,
            "region": "TW", "exchange": "TPEx" if mkt == "TWO" else "TWSE", "_val": 5e8,
        })

    # Force-include user's cloud custom TW watchlist (read-only)
    for item in (cloud_tw or []):
        sym = str(item.get("symbol") or "").strip().upper()
        code = str(item.get("code") or sym.split(".")[0]).strip()
        if not code or not code[0].isdigit():
            continue
        if item.get("market") == "esb":
            continue
        watch_codes.add(code)
        if code not in merged:
            if not sym or "." not in sym:
                mkt = "TWO" if item.get("market") == "otc" else "TW"
                sym = f"{code}.{mkt}"
            exch = "TPEx" if sym.endswith(".TWO") else "TWSE"
            merged[code] = {
                "code": code, "symbol": sym, "name": str(item.get("name") or code),
                "region": "TW", "exchange": exch, "_val": 5e8,
            }

    return sorted(merged.values(), key=lambda x: x.get("_val", 0), reverse=True), watch_codes


def scan_market_top10(region: str = "TW", max_stocks: int = 0) -> Dict[str, Any]:
    region = region.upper()
    bench = get_benchmarks(region, force=True)
    cloud_wl = _fetch_cloud_custom_watchlist()
    if region == "TW":
        jobs, watch_codes = fetch_tw_full_market_universe(cloud_tw=cloud_wl.get("TW"))
        cloud_cnt = len(cloud_wl.get("TW") or [])
        universe_mode = f"台股全市場動態池（≥500張＆≥3,000萬＋強制納入 AI 核心與雲端自選 {cloud_cnt} 檔，共 {len(jobs)} 檔）"
    else:
        us_merged: Dict[str, Dict[str, Any]] = {
            code: {"code": code, "symbol": code, "name": name, "region": "US", "exchange": "US"}
            for code, name in US_UNIVERSE
        }
        watch_codes = {"NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "AVGO", "TSM", "AMD", "MU"}
        cloud_us = cloud_wl.get("US") or []
        for item in cloud_us:
            code = str(item.get("symbol") or item.get("code") or "").strip().upper()
            if not code:
                continue
            watch_codes.add(code)
            us_merged.setdefault(code, {
                "code": code, "symbol": code, "name": str(item.get("name") or code),
                "region": "US", "exchange": "US",
            })
        jobs = sorted(us_merged.values(), key=lambda x: (0 if x["code"] in watch_codes else 1, x["code"]))
        universe_mode = f"美股全主流池（S&P 500 + Nasdaq 100 + SOX + 雲端自選 {len(cloud_us)} 檔，共 {len(jobs)} 檔）"

    if max_stocks and len(jobs) > max_stocks:
        jobs = jobs[:max_stocks]
        universe_mode += f"（雲端快速掃描前 {max_stocks} 檔）"

    results = []
    def worker(info):
        res = fetch_yahoo_daily(info["symbol"], "1y", timeout=9)
        if not res:
            return None
        try:
            ev = evaluate_bars(info, res["bars"], bench)
            return {
                "code": ev["code"], "name": ev["name"], "exchange": ev["exchange"],
                "date": ev["date"], "close": ev["price"]["close"], "ret_1d": ev["price"]["ret_1d"],
                "ret_20d": ev["price"]["ret_20d"], "dist_ma20_atr": ev["metrics"]["dist_ma20_atr"],
                "rvol20": ev["metrics"]["rvol20"], "rs20_b1": ev["metrics"]["rs20_b1"], "rs20_b2": ev["metrics"]["rs20_b2"],
                "kc15": ev["metrics"]["kc15_ignited"], "vp_zone": ev["metrics"]["vp"]["zone_label"],
                "s1": ev["strategy1"]["score"], "s1_lamp": ev["strategy1"]["lamp"], "s1_matrix": ev["strategy1"]["matrix"],
                "s2": ev["strategy2"]["score"], "s2_lamp": ev["strategy2"]["lamp"],
                "v81_k": ev["strategy2"]["v81_k"], "v81_k_code": ev["strategy2"]["v81_k_code"],
                "sc_k": ev["strategy2"]["signal_candle"], "obv_state": ev["strategy2"]["obv_state"], "obv_val": ev["strategy2"]["obv_value"],
                "s3": ev["strategy3"]["score"], "s3_lamp": ev["strategy3"]["lamp"],
                "above_ma47": bool(ev["mas"]["sma47"] and ev["price"]["close"] >= ev["mas"]["sma47"]),
                "is_watchlist": ev["code"] in watch_codes,
            }
        except Exception:
            return None

    t0 = time.time()
    failed_jobs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        fut_map = {ex.submit(worker, j): j for j in jobs}
        for fut in concurrent.futures.as_completed(fut_map):
            r = fut.result()
            if r:
                results.append(r)
            else:
                failed_jobs.append(fut_map[fut])

    # Automatic second retry pass for any transiently rate-limited tickers
    if failed_jobs:
        time.sleep(1.0)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            for r in ex.map(worker, failed_jobs):
                if r:
                    results.append(r)

    # Filter & Rank Top 10 for each of the 3 strategies!
    # 1. Strategy 1 Top 10: A-matrix & <=2.0 ATR & KC1.5 priority -> closest to MA20 / high S1 score
    def s1_key(x):
        is_a = 1 if x["s1_matrix"] == "A" else 0
        not_oh = 1 if (x["dist_ma20_atr"] is not None and x["dist_ma20_atr"] <= 2.0) else 0
        s1_hi = 1 if x["s1"] >= 70 else 0
        kc = 1 if x["kc15"] else 0
        ab47 = 1 if x["above_ma47"] else 0
        dist_pen = -(x["dist_ma20_atr"] if x["dist_ma20_atr"] is not None else 9.0)
        return (is_a * s1_hi * not_oh, kc * not_oh, ab47, x["s1"], dist_pen)

    # 2. Strategy 2 Top 10: Cracked V8.1 黃K 多方 -> OBV 持續多頭 -> S2 score -> 20d RS
    def s2_key(x):
        yk = 1 if x["v81_k_code"] == "yellow" else 0
        obv_c = 1 if x["obv_state"] == "持續多頭" else 0
        rs_avg = ((x["rs20_b1"] or 0) + (x["rs20_b2"] or 0)) / 2.0
        return (yk, x["s2"], obv_c, rs_avg)

    # 3. Strategy 3 Top 10 (26.5-Year Champion H1_Blend50):
    #    黃K 多方 + 50/50 融合分 >= 65 + 距 MA20 <= 2.0 ATR -> KC 1.5 點火優先 -> 距 MA20 月線最近 -> 融合分高
    def s3_key(x):
        yk = 1 if x["v81_k_code"] == "yellow" else 0
        not_oh = 1 if (x["dist_ma20_atr"] is not None and x["dist_ma20_atr"] <= 2.0) else 0
        b_ok = 1 if x["s3"] >= 65 else 0
        kc = 1 if x["kc15"] else 0
        dist_pen = -(x["dist_ma20_atr"] if x["dist_ma20_atr"] is not None else 9.0)
        return (yk * b_ok * not_oh, kc * yk * not_oh, x["s3"], dist_pen)

    top10_s1 = sorted(results, key=s1_key, reverse=True)[:10]
    top10_s2 = sorted(results, key=s2_key, reverse=True)[:10]
    top10_s3 = sorted(results, key=s3_key, reverse=True)[:10]

    # Mark consensus count across the 3 Top-10 lists
    set1 = {x["code"] for x in top10_s1}
    set2 = {x["code"] for x in top10_s2}
    set3 = {x["code"] for x in top10_s3}
    for lst in (top10_s1, top10_s2, top10_s3):
        for item in lst:
            item["in_lists"] = [
                k for k, st in [("S1", set1), ("S2", set2), ("S3", set3)] if item["code"] in st
            ]

    return {
        "region": region,
        "generated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M"),
        "universe_mode": universe_mode,
        "universe_total": len(jobs),
        "scanned": len(results),
        "elapsed_sec": round(time.time() - t0, 1),
        "bench": bench,
        "top10_s1": top10_s1,
        "top10_s2": top10_s2,
        "top10_s3": top10_s3,
    }
