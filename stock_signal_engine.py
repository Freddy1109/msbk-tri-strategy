#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK V8.1 台股個股進出指標與評分引擎 (Pure Python Standard Library)
------------------------------------------------------------------
依據 MSBK V8.1《台股看盤說明書》框架打造，支援任意台股上市/上櫃個股即時分析：
1. 兩市環境與相對強弱 (RS)：同步抓取 加權 (^TWII)、櫃買 (^TWOII) 與目標個股 1 年日線＋即時報價，
   計算 5 日／20 日漲跌幅、本檔對加權／櫃買 RS 百分點差距，並檢核資料日期是否對齊。
2. 價格結構與均線位置：MA20（月線）、MA47、MA60（季線）、MA120（半年線），
   自動辨識近 20 日／60 日高低點架構（上行／下行／整理）、箱型上下緣與「收盤站上＋回測守住」狀態。
3. 分價量 120 (Volume Profile)：以近 120 日日 K 線建構分價量分佈，計算 VAH 上緣、POC 量峰、VAL 下緣
   與收盤相對量峰距離。
4. 量能與動能驗證：OBV 能量潮強弱值（零軸上下＋轉強／轉弱狀態）、量比 20／量比 47 (RVOL)、量能異常判定。
5. 波動與風控：ATR(14) 及 ATR%、距 MA20（以 ATR 倍數計）、ADX(14) 趨勢強度、跳空%、距 60 日高%。
6. 6 大構面 0–100 綜合評分、白話價量狀態提示（破線轉弱／突破 20 日高／剛站回月線／穩站月線偏多／低檔止穩觀察／常態震盪）、A/B/C/D 交易矩陣分類、
   自動生成「操作建議＋反證條件＋結構防守價」。
"""

import concurrent.futures
import datetime
import json
import math
import ssl
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from market_data_engine import (
    HEADERS,
    JP_AI_LIST,
    SSL_CONTEXT,
    TOP10_CONFIG,
    TZ_TAIPEI,
    _get_tw_directory,
    _http_get_json,
    _safe_float,
)
from fundamental_engine import fetch_stock_fundamentals

# 短暫記憶體快取（避免同檔重複連點浪費 API 呼叫）
_BENCHMARK_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_REGION_BENCH_CACHE: Dict[str, Dict[str, Any]] = {}
_BENCHMARK_TTL_SEC = 45.0

_STOCK_CACHE: Dict[str, Dict[str, Any]] = {}
_STOCK_TTL_SEC = 25.0

# MSBK 融資維持率監測盤後快取（每 10 分鐘更新一次，零延遲查詢全市場 2,000+ 檔）
_MARGIN_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_MARGIN_TTL_SEC = 600.0
MARGIN_MONITOR_URL = "https://msbk-tw.github.io/margin-monitor/data/latest.json"


def _fetch_margin_monitor(force: bool = False) -> Optional[Dict[str, Any]]:
    """抓取 MSBK 融資融券維持率監測盤後 JSON，並建立 code -> row 快速索引。"""
    now = time.time()
    if not force and _MARGIN_CACHE["data"] is not None and (now - _MARGIN_CACHE["ts"]) < _MARGIN_TTL_SEC:
        return _MARGIN_CACHE["data"]
    try:
        raw = _http_get_json(MARGIN_MONITOR_URL, timeout=5, retries=0)
        rows = (raw or {}).get("rows") or []
        by_code = {str(r.get("c", "")).strip(): r for r in rows if r.get("c")}
        bd = str((raw or {}).get("baseline_date") or "")
        date_iso = f"{bd[:4]}-{bd[4:6]}-{bd[6:8]}" if len(bd) == 8 and bd.isdigit() else bd
        parsed = {
            "date": date_iso,
            "markets": (raw or {}).get("markets") or {},
            "rules": (raw or {}).get("rules") or {"call": 130, "near": 140},
            "by_code": by_code,
        }
        if by_code:
            _MARGIN_CACHE["ts"] = now
            _MARGIN_CACHE["data"] = parsed
        return parsed
    except Exception:
        return _MARGIN_CACHE["data"]


def _evaluate_margin_chip(
    row: Optional[Dict[str, Any]],
    meta: Optional[Dict[str, Any]],
    dist_ma20_atr: Optional[float],
    tw_market: str,
) -> Dict[str, Any]:
    """將個股融資維持率、資增減、券資比轉譯為第 4 道籌碼排雷燈。"""
    mkt_key = "TPEX" if tw_market == "otc" else "TWSE"
    mkt_info = ((meta or {}).get("markets") or {}).get(mkt_key) or {}
    m_date = (meta or {}).get("date") or ""

    if not row:
        return {
            "available": False,
            "passed": True,
            "tone": "muted",
            "badge": "無信用資料",
            "headline": "本檔暫無融資融券統計（可能非信用交易標的）",
            "detail": "改以量價結構與大盤濾網為主。",
            "date": m_date,
            "market_ratio": mkt_info.get("ratio"),
            "market_call": mkt_info.get("call"),
            "market_near": mkt_info.get("near"),
        }

    mr = row.get("mr")       # 融資維持率 %
    sr = row.get("sr")       # 融券維持率 %
    or_v = row.get("or")     # 整體維持率 %
    mb = row.get("mb") or 0  # 融資餘額（張）
    mc = row.get("mc") or 0  # 融資增減（張）
    sb = row.get("sb") or 0  # 融券餘額（張）
    ssr = row.get("ssr")     # 券資比 %
    warming = bool(row.get("w"))

    # 計算資增減佔總資餘比例，衡量單日籌碼洗盤或追高力道
    mc_pct = (mc / mb * 100.0) if mb > 0 else 0.0

    if mr is None:
        passed = True
        tone = "muted"
        badge = "無維持率"
        headline = "融資餘額極低或資料暖機中，無明顯斷頭風險"
        detail = f"資餘 {mb:,} 張（單日 {mc:+,} 張）｜券資比 {ssr if ssr is not None else '--'}%"
    elif mr < 130.0:
        if mc < 0 and (mc_pct <= -2.0 or mc <= -300):
            # 跌破 130% 且融資大減 -> 斷頭出清中（提醒觀察止跌，暫不歸為健康通關）
            passed = False
            tone = "warn"
            badge = f"斷頭清洗 {mr:.1f}%"
            headline = f"融資維持率 {mr:.1f}%（<130% 紅燈）且資大減 {mc:+,} 張，籌碼清洗出清中"
            detail = "浮額正在被斷頭逼出，切忌急殺中接刀；等日線站回月線且 OBV 翻強，往往有強勁反彈。"
        else:
            passed = False
            tone = "danger"
            badge = f"斷頭高危 {mr:.1f}%"
            headline = f"融資維持率僅 {mr:.1f}%（<130% 追繳警戒）且資未清（{mc:+,} 張）"
            detail = "散戶槓桿深套且尚未明顯停損，隨時可能爆發多殺多連鎖賣壓，嚴禁盲目抄底！"
    elif mr < 140.0:
        if mc > 0:
            passed = False
            tone = "danger"
            badge = f"逼近追繳 {mr:.1f}%"
            headline = f"維持率 {mr:.1f}%（130–140% 橘燈）且融資逆勢增加 {mc:+,} 張"
            detail = "離券商追繳線僅一步之遙，仍有散戶攤平加碼，短線籌碼凌亂、極易遭主力向下灌殺洗盤。"
        else:
            passed = False
            tone = "warn"
            badge = f"追繳警戒 {mr:.1f}%"
            headline = f"融資維持率 {mr:.1f}%（逼近 130% 警戒區），單日資減 {mc:+,} 張"
            detail = "籌碼開始鬆動減碼，先等維持率站回 145% 以上或價格確認轉強再進場。"
    elif dist_ma20_atr is not None and dist_ma20_atr > 1.8 and mc > 0 and (mc_pct >= 3.0 or mc >= 500):
        passed = True
        tone = "warn"
        badge = f"高檔資增 {mr:.1f}%"
        headline = f"維持率 {mr:.1f}% 尚可，但高檔乖離偏大且融資暴增 {mc:+,} 張"
        detail = "散戶追高進場接棒跡象，短線易有震盪洗盤；持股嚴守移動停利、空手切勿追價。"
    elif ssr is not None and ssr >= 15.0:
        passed = True
        tone = "ok"
        badge = f"軋空加分 {mr:.1f}%"
        headline = f"融資維持率 {mr:.1f}% 健康，且券資比達 {ssr:.1f}% 具軋空燃料"
        detail = f"空單被套壓力大（融券維持率 {sr if sr is not None else '--'}%），若同步符合 A 格多方，極有利波段延續。"
    else:
        passed = True
        tone = "ok"
        badge = f"籌碼健康 {mr:.1f}%"
        headline = f"融資維持率 {mr:.1f}% 遠離追繳線（資餘 {mb:,} 張，單日 {mc:+,} 張）"
        detail = f"無融資斷頭賣壓風險；券資比 {ssr if ssr is not None else '--'}%，可專注依價量與趨勢紀律操作。"

    return {
        "available": True,
        "passed": passed,
        "tone": tone,
        "badge": badge,
        "headline": headline,
        "detail": detail,
        "date": m_date,
        "mr": mr,
        "sr": sr,
        "or": or_v,
        "mb": mb,
        "mc": mc,
        "sb": sb,
        "ssr": ssr,
        "warming": warming,
        "market_name": "上櫃" if mkt_key == "TPEX" else "上市",
        "market_ratio": mkt_info.get("ratio"),
        "market_call": mkt_info.get("call"),
        "market_near": mkt_info.get("near"),
    }


def _fetch_yahoo_daily_candles(symbol: str, range_str: str = "1y", timeout: int = 7) -> Optional[Dict[str, Any]]:
    """抓取 Yahoo Finance 日 K 線（query1 / query2 自動容錯），回傳乾淨的 OHLCV 陣列。"""
    enc = urllib.parse.quote(symbol, safe="")
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = (
            f"https://{host}/v8/finance/chart/{enc}"
            f"?interval=1d&range={range_str}&includePrePost=false&events=div%2Csplits"
        )
        try:
            raw = _http_get_json(url, timeout=timeout, retries=1)
            chart = (raw or {}).get("chart") or {}
            results = chart.get("result") or []
            if not results:
                continue
            res = results[0]
            meta = res.get("meta") or {}
            timestamps = res.get("timestamp") or []
            quote_list = ((res.get("indicators") or {}).get("quote") or [])
            if not timestamps or not quote_list:
                continue
            q = quote_list[0]
            opens = q.get("open") or []
            highs = q.get("high") or []
            lows = q.get("low") or []
            closes = q.get("close") or []
            vols = q.get("volume") or []

            bars_by_date: Dict[str, Dict[str, Any]] = {}
            for i, ts in enumerate(timestamps):
                if ts is None:
                    continue
                c = closes[i] if i < len(closes) else None
                if c is None or not math.isfinite(c) or c <= 0:
                    continue
                o = opens[i] if i < len(opens) and opens[i] is not None and math.isfinite(opens[i]) else c
                h = highs[i] if i < len(highs) and highs[i] is not None and math.isfinite(highs[i]) else max(o, c)
                l = lows[i] if i < len(lows) and lows[i] is not None and math.isfinite(lows[i]) else min(o, c)
                v = vols[i] if i < len(vols) and vols[i] is not None and math.isfinite(vols[i]) else 0.0
                dt = datetime.datetime.fromtimestamp(ts, tz=TZ_TAIPEI)
                d_str = dt.strftime("%Y-%m-%d")
                bars_by_date[d_str] = {
                    "date": d_str,
                    "open": float(o),
                    "high": float(max(h, o, c)),
                    "low": float(min(l, o, c)),
                    "close": float(c),
                    "volume": max(0.0, float(v)),
                }

            bars = [bars_by_date[k] for k in sorted(bars_by_date.keys())]
            if len(bars) < 25:
                continue
            return {
                "symbol": symbol,
                "meta": meta,
                "bars": bars,
            }
        except Exception:
            continue
    return None


def _fetch_twse_mis_quote(ex_ch_list: List[str], timeout: int = 5) -> Dict[str, Dict[str, Any]]:
    """從 TWSE MIS 抓取即時 0 延遲報價（支援上市 tse_、上櫃 otc_、加權 tse_t00.tw、櫃買 otc_o00.tw）。"""
    if not ex_ch_list:
        return {}
    url = (
        "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
        f"?ex_ch={'|'.join(ex_ch_list)}&json=1&delay=0"
    )
    out: Dict[str, Dict[str, Any]] = {}
    try:
        raw = _http_get_json(url, timeout=timeout, retries=0)
        for it in (raw or {}).get("msgArray") or []:
            code = str(it.get("c") or "").strip()
            ex = str(it.get("ex") or "").strip().lower()
            if not code:
                continue
            prev_c = _safe_float(it.get("y"))
            z = _safe_float(it.get("z"))
            o = _safe_float(it.get("o"))
            h = _safe_float(it.get("h"))
            l = _safe_float(it.get("l"))
            v_lots = _safe_float(it.get("v"))  # 張數 (1 張 = 1000 股)
            # 若最新成交 z 暫無，用五檔最佳買賣中間價或昨收補位
            if z is None:
                b_raw = str(it.get("b") or "").split("_")[0]
                a_raw = str(it.get("a") or "").split("_")[0]
                b1 = _safe_float(b_raw)
                a1 = _safe_float(a_raw)
                if b1 and a1:
                    z = (b1 + a1) / 2.0
                elif b1:
                    z = b1
                elif a1:
                    z = a1
                else:
                    z = prev_c
            d_raw = str(it.get("d") or "").strip()
            d_iso = f"{d_raw[:4]}-{d_raw[4:6]}-{d_raw[6:8]}" if len(d_raw) == 8 and d_raw.isdigit() else ""
            out[f"{ex}_{code}"] = {
                "code": code,
                "ex": ex,
                "name": str(it.get("n") or "").strip(),
                "date": d_iso,
                "time": str(it.get("t") or "").strip(),
                "close": z,
                "prev_close": prev_c,
                "open": o or z,
                "high": h or z,
                "low": l or z,
                "volume_shares": (v_lots * 1000.0) if (v_lots is not None and code not in ("t00", "o00")) else (v_lots or 0.0),
            }
    except Exception:
        pass
    return out


def _merge_live_bar(bars: List[Dict[str, Any]], live_q: Optional[Dict[str, Any]], is_index: bool = False) -> Tuple[List[Dict[str, Any]], bool]:
    """若即時 MIS 報價日期 >= 最新日 K 日期，將即時盤中價格合併進最後一根日 K。"""
    if not bars or not live_q:
        return bars, False
    l_date = live_q.get("date") or ""
    l_close = live_q.get("close")
    if not l_date or l_close is None or l_close <= 0:
        return bars, False

    copied = [dict(b) for b in bars]
    last = copied[-1]
    l_open = live_q.get("open") or l_close
    l_high = max(live_q.get("high") or l_close, l_open, l_close)
    l_low = min(live_q.get("low") or l_close, l_open, l_close)
    l_vol = live_q.get("volume_shares") or 0.0

    if l_date > last["date"]:
        copied.append({
            "date": l_date,
            "open": float(l_open),
            "high": float(l_high),
            "low": float(l_low),
            "close": float(l_close),
            "volume": float(l_vol) if not is_index else last.get("volume", 0.0),
        })
        return copied, True
    if l_date == last["date"]:
        last["open"] = float(l_open)
        last["high"] = float(max(last["high"], l_high))
        last["low"] = float(min(last["low"], l_low))
        last["close"] = float(l_close)
        if not is_index and l_vol > 0:
            last["volume"] = float(max(last["volume"], l_vol))
        return copied, True
    return copied, False


def _resolve_tw_stock(raw_code: str) -> Dict[str, Any]:
    """解析使用者輸入的台股代號或中文名稱，回傳 code、symbol、name、tw_market、exchange。"""
    q = str(raw_code or "").strip().upper()
    q_clean = q.replace(".TW", "").replace(".TWO", "").strip()
    tw_dir = _get_tw_directory()

    # 1. 精準比對代號
    for it in tw_dir:
        if it["code"].upper() == q_clean:
            return {
                "code": it["code"],
                "symbol": it["symbol"],
                "name": it["name"],
                "tw_market": it.get("tw_market", "otc" if it["symbol"].endswith(".TWO") else "tse"),
                "exchange": it.get("exchange", "上櫃" if it["symbol"].endswith(".TWO") else "上市"),
            }
    # 2. 精準或包含比對中文名稱
    for it in tw_dir:
        if it["name"].upper() == q_clean:
            return {
                "code": it["code"],
                "symbol": it["symbol"],
                "name": it["name"],
                "tw_market": it.get("tw_market", "otc" if it["symbol"].endswith(".TWO") else "tse"),
                "exchange": it.get("exchange", "上櫃" if it["symbol"].endswith(".TWO") else "上市"),
            }
    for it in tw_dir:
        if q_clean and q_clean in it["name"].upper():
            return {
                "code": it["code"],
                "symbol": it["symbol"],
                "name": it["name"],
                "tw_market": it.get("tw_market", "otc" if it["symbol"].endswith(".TWO") else "tse"),
                "exchange": it.get("exchange", "上櫃" if it["symbol"].endswith(".TWO") else "上市"),
            }

    # 3. 找不到名錄時，預設按 .TW / .TWO 嘗試
    return {
        "code": q_clean,
        "symbol": f"{q_clean}.TWO" if q.endswith(".TWO") else f"{q_clean}.TW",
        "name": q_clean,
        "tw_market": "otc" if q.endswith(".TWO") else "tse",
        "exchange": "上櫃" if q.endswith(".TWO") else "上市",
        "fallback_probe": True,
    }


def _fetch_tpex_index_daily(months_back: int = 9, timeout: int = 6) -> List[Dict[str, Any]]:
    """從櫃買中心官方 OpenAPI 平行抓取近 N 個月櫃買指數 (TPEx) 日線 OHLC，確保 5日/20日/月線/半年線完整。"""
    today = datetime.datetime.now(TZ_TAIPEI).date()
    ym_list: List[Tuple[int, int]] = []
    y, m = today.year, today.month
    for _ in range(months_back):
        ym_list.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1

    def _fetch_one_month(ym: Tuple[int, int]) -> List[Dict[str, Any]]:
        yy, mm = ym
        url = f"https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?date={yy}/{mm:02d}/01&response=json"
        rows_out: List[Dict[str, Any]] = []
        try:
            raw = _http_get_json(url, timeout=timeout, retries=1)
            tables = (raw or {}).get("tables") or []
            if not tables:
                return []
            for r in tables[0].get("data") or []:
                if not isinstance(r, list) or len(r) < 5:
                    continue
                d_str = str(r[0]).strip().replace("/", "-")
                # 支援西元 YYYY-MM-DD 或民國 YYY-MM-DD
                parts = d_str.split("-")
                if len(parts) == 3 and parts[0].isdigit():
                    yr = int(parts[0])
                    if yr < 1911:
                        yr += 1911
                    d_iso = f"{yr:04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
                else:
                    continue
                o = _safe_float(r[1])
                h = _safe_float(r[2])
                l = _safe_float(r[3])
                c = _safe_float(r[4])
                if c is None or c <= 0:
                    continue
                rows_out.append({
                    "date": d_iso,
                    "open": o or c,
                    "high": h or c,
                    "low": l or c,
                    "close": c,
                    "volume": 0.0,
                })
        except Exception:
            pass
        return rows_out

    bars_by_date: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(7, len(ym_list))) as ex:
        for chunk in ex.map(_fetch_one_month, ym_list):
            for b in chunk:
                bars_by_date[b["date"]] = b

    return [bars_by_date[k] for k in sorted(bars_by_date.keys())]


def _stitch_otc_history(tpex_bars: List[Dict[str, Any]], proxy_bars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """將 6 年期富櫃 50 ETF (006201.TWO) 依接點等比縮放拼接至官方櫃買指數之前，確保近 9 個月 100% 官方原值且歷史可延伸至 5 年。"""
    if not tpex_bars:
        return proxy_bars or []
    if not proxy_bars:
        return tpex_bars
    first_dt = tpex_bars[0]["date"]
    first_c = tpex_bars[0]["close"]
    proxy_by_dt = {b["date"]: b for b in proxy_bars}
    # 找接點當日或之前最近一日的 proxy 收盤價作平滑縮放比例
    anchor_px = None
    if first_dt in proxy_by_dt and proxy_by_dt[first_dt]["close"] > 0:
        anchor_px = proxy_by_dt[first_dt]["close"]
    else:
        earlier = [b for b in proxy_bars if b["date"] <= first_dt and b["close"] > 0]
        if earlier:
            anchor_px = earlier[-1]["close"]
    if not anchor_px or anchor_px <= 0:
        return tpex_bars
    ratio = first_c / anchor_px
    stitched: List[Dict[str, Any]] = []
    for b in proxy_bars:
        if b["date"] < first_dt:
            stitched.append({
                "date": b["date"],
                "open": round(b["open"] * ratio, 4),
                "high": round(b["high"] * ratio, 4),
                "low": round(b["low"] * ratio, 4),
                "close": round(b["close"] * ratio, 4),
                "volume": 0.0,
            })
    stitched.extend(tpex_bars)
    return stitched


def _fetch_benchmarks(force: bool = False) -> Dict[str, Any]:
    """平行抓取加權指數 (^TWII 6年)、櫃買中心官方櫃買指數 (TPEx 近9月) 與 006201.TWO (6年拼接延伸) 及即時報價。"""
    now = time.time()
    if not force and _BENCHMARK_CACHE["data"] is not None and (now - _BENCHMARK_CACHE["ts"]) < _BENCHMARK_TTL_SEC:
        return _BENCHMARK_CACHE["data"]

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        f_twii = ex.submit(_fetch_yahoo_daily_candles, "^TWII", "6y", 8)
        f_twoii = ex.submit(_fetch_tpex_index_daily, 9, 6)
        f_otc_proxy = ex.submit(_fetch_yahoo_daily_candles, "006201.TWO", "6y", 8)
        f_mis = ex.submit(_fetch_twse_mis_quote, ["tse_t00.tw", "otc_o00.tw"], 5)
        twii_raw = f_twii.result()
        twoii_official = f_twoii.result()
        otc_proxy_raw = f_otc_proxy.result()
        mis_map = f_mis.result()

    twii_bars = twii_raw["bars"] if twii_raw else []
    twoii_bars = _stitch_otc_history(twoii_official, (otc_proxy_raw or {}).get("bars") or [])

    twii_bars, twii_live = _merge_live_bar(twii_bars, mis_map.get("tse_t00"), is_index=True)
    twoii_bars, twoii_live = _merge_live_bar(twoii_bars, mis_map.get("otc_o00"), is_index=True)

    data = {
        "twii": {"bars": twii_bars, "live": twii_live, "mis": mis_map.get("tse_t00")},
        "twoii": {"bars": twoii_bars, "live": twoii_live, "mis": mis_map.get("otc_o00")},
    }
    if twii_bars:
        _BENCHMARK_CACHE["ts"] = now
        _BENCHMARK_CACHE["data"] = data
    return data


def _sma(values: List[float], period: int) -> Optional[float]:
    if len(values) < period or period <= 0:
        return None
    return sum(values[-period:]) / float(period)


def _ema_series(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def _calc_return_pct(closes: List[float], lookback: int) -> Optional[float]:
    if len(closes) <= lookback:
        return None
    base = closes[-1 - lookback]
    if base <= 0:
        return None
    return (closes[-1] - base) / base * 100.0


def _summarize_index_metrics(bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not bars:
        return {
            "date": None,
            "close": None,
            "chg_1d": None,
            "ret_5d": None,
            "ret_20d": None,
            "dist_ma20": None,
            "ma60": None,
            "dist_ma60": None,
            "above_ma60": None,
            "dist_ma120": None,
        }
    closes = [b["close"] for b in bars]
    c = closes[-1]
    prev_c = closes[-2] if len(closes) >= 2 else None
    ma20 = _sma(closes, 20)
    ma60 = _sma(closes, 60)
    ma120 = _sma(closes, 120)
    return {
        "date": bars[-1]["date"],
        "close": round(c, 2),
        "chg_1d": round((c - prev_c) / prev_c * 100.0, 2) if prev_c else None,
        "ret_5d": round(_calc_return_pct(closes, 5), 2) if len(closes) > 5 else None,
        "ret_20d": round(_calc_return_pct(closes, 20), 2) if len(closes) > 20 else None,
        "dist_ma20": round((c - ma20) / ma20 * 100.0, 2) if ma20 else None,
        "ma60": round(ma60, 2) if ma60 else None,
        "dist_ma60": round((c - ma60) / ma60 * 100.0, 2) if ma60 else None,
        "above_ma60": bool(c >= ma60) if ma60 else None,
        "dist_ma120": round((c - ma120) / ma120 * 100.0, 2) if ma120 else None,
    }


def _calc_atr_adx(bars: List[Dict[str, Any]], period: int = 14) -> Dict[str, Optional[float]]:
    """標準 Wilder 平滑 ATR(14) 與 ADX(14)、+DI、-DI。"""
    n = len(bars)
    if n < period + 2:
        return {"atr": None, "atr_pct": None, "adx": None, "plus_di": None, "minus_di": None}

    trs: List[float] = []
    plus_dms: List[float] = []
    minus_dms: List[float] = []
    for i in range(1, n):
        h = bars[i]["high"]
        l = bars[i]["low"]
        pc = bars[i - 1]["close"]
        ph = bars[i - 1]["high"]
        pl = bars[i - 1]["low"]

        tr = max(h - l, abs(h - pc), abs(l - pc))
        up_move = h - ph
        down_move = pl - l
        pdm = up_move if (up_move > down_move and up_move > 0) else 0.0
        mdm = down_move if (down_move > up_move and down_move > 0) else 0.0
        trs.append(tr)
        plus_dms.append(pdm)
        minus_dms.append(mdm)

    # Wilder smoothing
    atr = sum(trs[:period]) / period
    sm_pdm = sum(plus_dms[:period])
    sm_mdm = sum(minus_dms[:period])
    sm_tr = sum(trs[:period])
    dxs: List[float] = []

    for i in range(period, len(trs)):
        atr = (atr * (period - 1) + trs[i]) / period
        sm_tr = sm_tr - (sm_tr / period) + trs[i]
        sm_pdm = sm_pdm - (sm_pdm / period) + plus_dms[i]
        sm_mdm = sm_mdm - (sm_mdm / period) + minus_dms[i]
        if sm_tr > 0:
            pdi = 100.0 * sm_pdm / sm_tr
            mdi = 100.0 * sm_mdm / sm_tr
            denom = pdi + mdi
            dx = (100.0 * abs(pdi - mdi) / denom) if denom > 0 else 0.0
            dxs.append(dx)

    if len(dxs) < period:
        adx = sum(dxs) / len(dxs) if dxs else None
    else:
        adx = sum(dxs[:period]) / period
        for dx in dxs[period:]:
            adx = (adx * (period - 1) + dx) / period

    pdi_last = (100.0 * sm_pdm / sm_tr) if sm_tr > 0 else None
    mdi_last = (100.0 * sm_mdm / sm_tr) if sm_tr > 0 else None
    close_last = bars[-1]["close"]
    atr_pct = (atr / close_last * 100.0) if close_last > 0 else None

    return {
        "atr": round(atr, 4),
        "atr_pct": round(atr_pct, 2) if atr_pct is not None else None,
        "adx": round(adx, 1) if adx is not None else None,
        "plus_di": round(pdi_last, 1) if pdi_last is not None else None,
        "minus_di": round(mdi_last, 1) if mdi_last is not None else None,
    }


def _calc_keltner_20(bars: List[Dict[str, Any]], period: int = 20) -> Dict[str, Any]:
    """
    計算標準肯特納通道 Keltner Channel (EMA20 ± 1.5× / 2.0× Wilder ATR20)。
    23.5 年最長週期（2003–2026）台股 567 檔＋25 檔大型權值＋美股 530+ 檔三世代實證：
    突破 KC(20, 1.5) 上軌（且距 MA20 ≤ 2.6 ATR）為高純度「主力點火確認」甜點區，
    可濾掉黏月線假突破，大幅拉高勝率與單筆淨期望值。
    """
    if len(bars) < period + 2:
        return {
            "available": False,
            "mid": None,
            "atr20": None,
            "upper_15": None,
            "lower_15": None,
            "upper_20": None,
            "lower_20": None,
            "dist_atr": None,
            "gap_to_15_pct": None,
            "above_15": False,
        }
    closes = [b["close"] for b in bars]
    ema20_series = _ema_series(closes, period)
    kc_mid = ema20_series[-1]

    trs: List[float] = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr20 = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr20 = (atr20 * (period - 1) + tr) / period

    c = closes[-1]
    up15 = kc_mid + 1.5 * atr20
    lo15 = kc_mid - 1.5 * atr20
    up20 = kc_mid + 2.0 * atr20
    lo20 = kc_mid - 2.0 * atr20
    dist_atr = round((c - kc_mid) / atr20, 2) if atr20 > 0 else None
    gap_to_15_pct = round((c - up15) / up15 * 100.0, 2) if up15 > 0 else None
    return {
        "available": True,
        "mid": round(kc_mid, 2),
        "atr20": round(atr20, 4),
        "upper_15": round(up15, 2),
        "lower_15": round(lo15, 2),
        "upper_20": round(up20, 2),
        "lower_20": round(lo20, 2),
        "dist_atr": dist_atr,
        "gap_to_15_pct": gap_to_15_pct,
        "above_15": bool(c > up15),
    }


def _calc_obv_metrics(bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    """計算 OBV、訊號線（EMA20）與標準化強弱讀值（類似 MSBK 窗格零軸上下＋改善/轉弱）。"""
    if len(bars) < 25:
        return {
            "strength": 0.0,
            "prev_strength": 0.0,
            "delta": 0.0,
            "zone": "neutral",
            "improving": False,
            "sustained_improving": False,
            "label": "資料不足",
        }

    obv = [0.0]
    for i in range(1, len(bars)):
        c = bars[i]["close"]
        pc = bars[i - 1]["close"]
        v = bars[i]["volume"]
        if c > pc:
            obv.append(obv[-1] + v)
        elif c < pc:
            obv.append(obv[-1] - v)
        else:
            obv.append(obv[-1])

    sig = _ema_series(obv, 20)
    diffs = [obv[i] - sig[i] for i in range(len(obv))]
    # 以近 60 日均量正規化，轉換為容易閱讀的 -20 ~ +20 區間強弱讀值
    recent_vols = [b["volume"] for b in bars[-60:] if b["volume"] > 0]
    avg_vol = (sum(recent_vols) / len(recent_vols)) if recent_vols else 1.0
    scale = max(avg_vol * 1.5, 1.0)

    norm = [round(d / scale * 10.0, 2) for d in diffs]
    cur = norm[-1]
    prev = norm[-2]
    prev2 = norm[-3] if len(norm) >= 3 else prev
    delta = round(cur - prev, 2)
    improving = cur > prev
    sustained_improving = (cur > prev) and (prev >= prev2)

    if cur >= 0:
        zone = "bull"
        label = "多頭續強" if improving else "多頭轉弱"
    else:
        zone = "bear"
        label = "空頭轉強" if improving else "空頭續弱"

    return {
        "strength": round(cur, 1),
        "prev_strength": round(prev, 1),
        "delta": delta,
        "zone": zone,
        "improving": improving,
        "sustained_improving": sustained_improving,
        "label": label,
    }


def _calc_volume_profile_120(bars: List[Dict[str, Any]], lookback: int = 120, bins: int = 40) -> Dict[str, Any]:
    """
    計算近 120 日分價量（Volume Profile）：
    - 將每根 K 線的成交量均勻分配於 [low, high] 涵蓋的價格桶（標準 TradingView K 線推估法）。
    - 找出成交量最大的價格桶作為 POC 量峰。
    - 由 POC 向兩側擴張累計達總成交量 70% 的區間作為 VAH（上緣）與 VAL（下緣）。
    """
    sub = bars[-lookback:] if len(bars) > lookback else bars
    if len(sub) < 10:
        return {"available": False}

    min_p = min(b["low"] for b in sub)
    max_p = max(b["high"] for b in sub)
    if max_p <= min_p:
        return {"available": False}

    step = (max_p - min_p) / float(bins)
    hist = [0.0] * bins
    total_vol = 0.0

    for b in sub:
        v = b["volume"]
        if v <= 0:
            continue
        lo_i = max(0, min(bins - 1, int((b["low"] - min_p) / step)))
        hi_i = max(0, min(bins - 1, int((b["high"] - min_p) / step)))
        span = hi_i - lo_i + 1
        share = v / float(span)
        for idx in range(lo_i, hi_i + 1):
            hist[idx] += share
        total_vol += v

    if total_vol <= 0:
        return {"available": False}

    poc_idx = max(range(bins), key=lambda i: hist[i])
    target_vol = total_vol * 0.70
    cum_vol = hist[poc_idx]
    lo_idx = poc_idx
    hi_idx = poc_idx

    while cum_vol < target_vol and (lo_idx > 0 or hi_idx < bins - 1):
        up_v = hist[hi_idx + 1] if hi_idx + 1 < bins else -1.0
        dn_v = hist[lo_idx - 1] if lo_idx - 1 >= 0 else -1.0
        if up_v >= dn_v and hi_idx + 1 < bins:
            hi_idx += 1
            cum_vol += hist[hi_idx]
        elif lo_idx - 1 >= 0:
            lo_idx -= 1
            cum_vol += hist[lo_idx]
        else:
            break

    poc = round(min_p + (poc_idx + 0.5) * step, 2)
    vah = round(min_p + (hi_idx + 1.0) * step, 2)
    val = round(min_p + lo_idx * step, 2)
    close_last = sub[-1]["close"]
    dist_poc_pct = round((close_last - poc) / poc * 100.0, 2) if poc > 0 else 0.0

    if close_last > vah:
        zone_label = "價值區上方"
        zone_code = "above_vah"
    elif close_last < val:
        zone_label = "價值區下方"
        zone_code = "below_val"
    else:
        zone_label = "價值區內"
        zone_code = "in_value_above_poc" if close_last >= poc else "in_value_below_poc"

    side_label = "量峰上方" if close_last >= poc else "量峰下方"

    # 精簡 24 桶供前端圖表疊加顯示
    profile_bins = []
    max_bin_v = max(hist) or 1.0
    for i in range(bins):
        profile_bins.append({
            "price": round(min_p + (i + 0.5) * step, 2),
            "ratio": round(hist[i] / max_bin_v, 3),
        })

    return {
        "available": True,
        "lookback": len(sub),
        "vah": vah,
        "poc": poc,
        "val": val,
        "dist_poc_pct": dist_poc_pct,
        "zone_label": zone_label,
        "zone_code": zone_code,
        "side_label": side_label,
        "bins": profile_bins,
    }


def _analyze_price_structure(bars: List[Dict[str, Any]], ma20: Optional[float], vp: Dict[str, Any]) -> Dict[str, Any]:
    """
    分析日線高低點結構、箱型區間、是否「收在區外」與「回測守住」（對應 MSBK 第 7–9 頁）。
    """
    n = len(bars)
    last = bars[-1]
    c = last["close"]
    h = last["high"]
    l = last["low"]
    o = last["open"]

    # 近 20 日（不含最近 3 根以觀察是否突破前期整理箱）與近 60 日區間
    box_slice = bars[-23:-3] if n >= 25 else bars[:-1]
    recent_20 = bars[-20:] if n >= 20 else bars
    prev_20_excl_last = bars[-21:-1] if n >= 21 else bars[:-1]

    box_high = round(max(b["high"] for b in box_slice), 2)
    box_low = round(min(b["low"] for b in box_slice), 2)
    prev_20_high = round(max(b["high"] for b in prev_20_excl_last), 2)
    prev_20_low = round(min(b["low"] for b in prev_20_excl_last), 2)
    high_60 = round(max(b["high"] for b in bars[-60:]), 2) if n >= 20 else box_high
    low_60 = round(min(b["low"] for b in bars[-60:]), 2) if n >= 20 else box_low

    # 比較前後兩段 10 日高低點判斷結構方向（上行／下行／整理）
    if n >= 20:
        seg1 = bars[-20:-10]
        seg2 = bars[-10:]
        h1, l1 = max(b["high"] for b in seg1), min(b["low"] for b in seg1)
        h2, l2 = max(b["high"] for b in seg2), min(b["low"] for b in seg2)
        if h2 > h1 * 1.01 and l2 > l1 * 1.005:
            trend = "uptrend"
            trend_label = "上行（高低點抬高）"
        elif h2 < h1 * 0.99 and l2 < l1 * 0.995:
            trend = "downtrend"
            trend_label = "下行（高低點下移）"
        else:
            trend = "range"
            trend_label = "箱型整理"
    else:
        trend = "range"
        trend_label = "箱型整理"

    # 檢查最近 3~5 根是否突破箱型上緣並完成「回測守住」
    last5 = bars[-5:] if n >= 5 else bars
    broke_box_up = c > box_high
    upper_wick_reject = (h > box_high) and (c <= box_high)
    broke_box_down = c < box_low

    # 回測守住定義：
    # 情境 1：近 5 根曾收盤站上 box_high，且之後有拉回測試（低點靠近 box_high 3% 內）但收盤仍守在 box_high 上方
    # 情境 2：呈現上行結構且價格站穩 MA20 上方，近 5 日曾回測 MA20 或前支撐（低點距 MA20 3% 內）並守住收紅/收高
    retest_held = False
    retest_note = "尚未出現有效突破回測"

    closes_above_box = [b["close"] > box_high for b in last5]
    if any(closes_above_box[:-1]) and c > box_high:
        # 突破後至少維持收在箱外，檢查是否回測不破
        min_low_after = min(b["low"] for b in last5[-3:])
        if min_low_after <= box_high * 1.035:
            retest_held = True
            retest_note = f"突破箱頂 {box_high} 後回測守住，收在區外"
        else:
            retest_held = True
            retest_note = f"連續收在箱頂 {box_high} 上方，多方結構延續"
    elif broke_box_up:
        retest_note = f"當日收盤剛站上箱頂 {box_high}，尚待隔日回測確認"
    elif upper_wick_reject:
        retest_note = f"上影線摸過箱頂 {box_high} 但收回區內，屬未確認"
    elif ma20 and c > ma20 and trend == "uptrend":
        near_ma20_retest = any(b["low"] <= ma20 * 1.03 and b["close"] >= ma20 for b in last5)
        if near_ma20_retest:
            retest_held = True
            retest_note = f"上行趨勢中回測月線 {round(ma20, 2)} 守住"
        elif vp.get("available") and c >= vp["poc"]:
            retest_held = True
            retest_note = f"高低點抬高，穩站月線 {round(ma20, 2)} 與量峰 {vp['poc']} 上方"
        else:
            retest_note = f"站上月線 {round(ma20, 2)}，觀察拉回守住狀況"
    elif ma20 and c > ma20 and len(bars) >= 3 and bars[-2]["close"] > ma20:
        # 局部修復：收復月線並連兩日守住
        if vp.get("available") and c >= vp["val"]:
            retest_held = True
            retest_note = f"短線收復月線 {round(ma20, 2)} 並守住關鍵區"
        else:
            retest_note = f"剛站回月線 {round(ma20, 2)}，留意量價是否延續"
    elif broke_box_down:
        retest_note = f"收盤跌破箱底 {box_low}，結構轉弱"
    else:
        retest_note = f"卡在區間 {box_low}～{box_high} 內，尚未收復關鍵位"

    return {
        "trend": trend,
        "trend_label": trend_label,
        "box_high": box_high,
        "box_low": box_low,
        "prev_20_high": prev_20_high,
        "prev_20_low": prev_20_low,
        "high_60": high_60,
        "low_60": low_60,
        "dist_60_high_pct": round((c - high_60) / high_60 * 100.0, 2) if high_60 > 0 else 0.0,
        "broke_box_up": broke_box_up,
        "upper_wick_reject": upper_wick_reject,
        "broke_box_down": broke_box_down,
        "retest_held": retest_held,
        "retest_note": retest_note,
    }


def _classify_k_candle(
    bars: List[Dict[str, Any]],
    ma20: Optional[float],
    dist_ma20_atr: Optional[float],
    vp: Dict[str, Any],
    obv: Dict[str, Any],
    rvol20: Optional[float],
    struct: Dict[str, Any],
) -> Dict[str, str]:
    """依公開日 K 價量結構產生白話狀態提示（不冒充 TradingView 腳本原色）。"""
    last = bars[-1]
    prev = bars[-2]
    c, o, h, l = last["close"], last["open"], last["high"], last["low"]
    pc = prev["close"]
    is_red = c >= o and c >= pc
    is_black = c < o or c < pc
    chg_pct = (c - pc) / pc * 100.0 if pc > 0 else 0.0
    lower_wick = min(o, c) - l
    body = abs(c - o)

    # 1. 破線轉弱（出場警示）：收黑且跌破箱底、跌破月線、在月線下大跌或帶量長黑
    if is_black and (
        struct["broke_box_down"]
        or (ma20 and prev["close"] >= ma20 and c < ma20)
        or (ma20 and c < ma20 and chg_pct <= -2.0)
        or (chg_pct <= -3.5 and (rvol20 or 0) >= 1.2)
    ):
        return {
            "color": "black",
            "name": "破線轉弱",
            "tag": "出場警示",
            "hex": "#ef4444",
            "desc": "收黑且跌破箱底、月線或出現帶量長黑。請核對是整理區內震盪，還是真的收破關鍵支撐。",
        }

    # 2. 突破 20 日高（強勢創高）：收紅且收盤突破近 20 日前高
    if is_red and c > struct["prev_20_high"]:
        return {
            "color": "pink",
            "name": "突破 20 日高",
            "tag": "強勢創高",
            "hex": "#ec4899",
            "desc": "收紅並突破近 20 日前高！先確認是局部反彈高點還是重要頸線，並追蹤後續回測守住狀況。",
        }

    # 3. 剛站回月線（修復確認）：前 1–2 日在月線下，今日站回 MA20 上方
    if ma20 and c >= ma20 and (prev["close"] < ma20 or (len(bars) >= 3 and bars[-3]["close"] < ma20)):
        return {
            "color": "cyan",
            "name": "剛站回月線",
            "tag": "修復確認",
            "hex": "#06b6d4",
            "desc": "前 1～2 日仍在 MA20 月線下，今日剛重新站回月線。後續若回測月線守不住，需重新撤回判斷。",
        }

    # 4. 穩站月線偏多（多方延續）：站上月線且 OBV 偏多或完成回測守住，且未收黑
    if ma20 and c >= ma20 and (obv["zone"] == "bull" or struct["retest_held"]) and not is_black:
        return {
            "color": "yellow",
            "name": "穩站月線偏多",
            "tag": "多方延續",
            "hex": "#eab308",
            "desc": "收盤穩站 MA20 月線上方且量價結構偏多。若上方仍緊貼前高或箱頂壓力，切忌過度追價。",
        }

    # 5. 低檔止穩觀察（抄底觀察）：低位超跌出現長下影線或 OBV 改善（絕非已落底）
    if (
        (dist_ma20_atr is not None and dist_ma20_atr <= -1.2)
        or struct["dist_60_high_pct"] <= -25.0
    ) and (lower_wick > body * 1.1 or obv["improving"]):
        return {
            "color": "blue",
            "name": "低檔止穩觀察",
            "tag": "跌深留意",
            "hex": "#3b82f6",
            "desc": "低位超跌出現長下影線或資金改善，用來檢查低點是否不再下移；不可直接讀成已經落底。",
        }

    # 6. 常態震盪（持續觀察）
    return {
        "color": "neutral",
        "name": "常態震盪",
        "tag": "持續觀察",
        "hex": "#94a3b8",
        "desc": "未觸發破線、創 20 日高或剛站回月線等特殊價量狀態，請沿用主圖結構、均線與量價綜合判讀。",
    }


def _calc_signal_age(
    bars: List[Dict[str, Any]],
    twii_bars: List[Dict[str, Any]],
    twoii_bars: List[Dict[str, Any]],
    current_score: int,
    current_matrix_code: str,
) -> Dict[str, Any]:
    """
    回溯近 65 個交易日，計算本檔自「最近一次出現強勢訊號（站上月線＋跑贏大盤＋資金轉強）」以來
    已經過幾個交易日 (elapsed_days)、起漲日 (start_date) 與期間累積漲幅 (since_signal_pct)，
    協助使用者評估現在搶進是「起漲初期」還是「高檔末段」。
    """
    n = len(bars)
    if n < 25:
        return {"active": False, "elapsed_days": None, "signal_days": None, "label": "資料不足", "tone": "muted"}

    closes = [b["close"] for b in bars]
    vols = [b["volume"] for b in bars]
    last_c = closes[-1]
    last_ma20 = _sma(closes, 20)
    last_ma47 = _sma(closes, 47)

    # 僅在目前處於偏強狀態（站上月線且分數 >= 55 或屬 A/C/DIV-OK 格）時計算強勢天數
    is_strong_now = bool(last_ma20 and last_c >= last_ma20 and (current_score >= 55 or current_matrix_code in ("A", "C", "DIV-OK")))
    if not is_strong_now:
        return {
            "active": False,
            "elapsed_days": None,
            "signal_days": None,
            "start_date": None,
            "start_price": None,
            "since_signal_pct": None,
            "label": "非強勢階段",
            "short_badge": "--",
            "tone": "muted",
            "risk_note": "目前尚未進入強勢多方階段。",
        }

    # 建立加權與櫃買 20 日報酬日期對照表
    def _ret20_map(idx_bars: List[Dict[str, Any]]) -> Dict[str, float]:
        out: Dict[str, float] = {}
        cs = [x["close"] for x in idx_bars]
        for k in range(20, len(idx_bars)):
            base = cs[k - 20]
            if base > 0:
                out[idx_bars[k]["date"]] = (cs[k] - base) / base * 100.0
        return out

    tw_r20 = _ret20_map(twii_bars)
    otc_r20 = _ret20_map(twoii_bars)

    # 計算完整 OBV 與 EMA20(OBV)
    obv = [0.0] * n
    for k in range(1, n):
        if closes[k] > closes[k - 1]:
            obv[k] = obv[k - 1] + vols[k]
        elif closes[k] < closes[k - 1]:
            obv[k] = obv[k - 1] - vols[k]
        else:
            obv[k] = obv[k - 1]
    obv_sig = _ema_series(obv, 20)

    # 往前追溯最多 65 個交易日，找出「本波未曾破壞（未連 2 日破 MA20、未破 MA47、未大幅落後大盤）」的起點
    lookback_start = max(21, n - 66)
    currently_above_ma47 = bool(last_ma47 and last_c >= last_ma47)
    beating_both_now = current_matrix_code in ("A", "B")

    wave_start = n - 1
    below20_consec = 0
    for j in range(n - 2, lookback_start - 1, -1):
        cj = closes[j]
        m20j = _sma(closes[: j + 1], 20)
        m47j = _sma(closes[: j + 1], 47)
        if m20j and cj < m20j:
            below20_consec += 1
        else:
            below20_consec = 0

        if below20_consec >= 2:
            break
        if currently_above_ma47 and m47j and cj < m47j:
            break

        dj = bars[j]["date"]
        st_r20 = (cj - closes[j - 20]) / closes[j - 20] * 100.0 if closes[j - 20] > 0 else 0.0
        tw_ref = tw_r20.get(dj)
        if tw_ref is not None and (st_r20 - tw_ref) <= -3.0:
            break
        wave_start = j

    # 在本波段 [wave_start .. n-1] 中，找最早符合「強勢訊號發動（站上 MA20 + 跑贏大盤 + 資金/量能偏多）」的那一天
    sig_idx = n - 1
    for j in range(wave_start, n):
        cj = closes[j]
        m20j = _sma(closes[: j + 1], 20)
        if not m20j or cj < m20j:
            continue
        dj = bars[j]["date"]
        st_r20 = (cj - closes[j - 20]) / closes[j - 20] * 100.0 if closes[j - 20] > 0 else 0.0
        tw_ref = tw_r20.get(dj)
        otc_ref = otc_r20.get(dj)

        rs_tw_ok = (tw_ref is None) or (st_r20 > tw_ref)
        rs_otc_ok = (not beating_both_now) or (otc_ref is None) or (st_r20 > otc_ref)
        obv_ok = (obv[j] >= obv_sig[j]) or (j > 0 and obv[j] - obv_sig[j] > obv[j - 1] - obv_sig[j - 1])

        if rs_tw_ok and rs_otc_ok and obv_ok:
            sig_idx = j
            break

    elapsed_days = (n - 1) - sig_idx
    signal_days = elapsed_days + 1
    start_date = bars[sig_idx]["date"]
    start_price = round(bars[sig_idx]["close"], 2)
    since_pct = round((last_c - start_price) / start_price * 100.0, 2) if start_price > 0 else 0.0

    if elapsed_days == 0:
        tone = "ok"
        label = "🟢 今日首現（第 1 天）"
        short_badge = "今日首現"
        risk_note = "強勢訊號今日剛出現，屬起漲最初期，追高風險最低。"
    elif elapsed_days <= 3 and since_pct <= 10.0:
        tone = "ok"
        label = f"🟢 起漲初期（已過 {elapsed_days} 日）"
        short_badge = f"已過 {elapsed_days} 日"
        risk_note = f"訊號自 {start_date[5:]} 起僅過 {elapsed_days} 個交易日（累漲 {since_pct:+.1f}%），切入風險相對可控。"
    elif elapsed_days <= 10 and since_pct <= 18.0:
        tone = "info"
        label = f"🔵 趨勢初段（已過 {elapsed_days} 日）"
        short_badge = f"已過 {elapsed_days} 日"
        risk_note = f"訊號自 {start_date[5:]} 起已走 {elapsed_days} 個交易日（累漲 {since_pct:+.1f}%），進場須控制停損距離、切忌追遠。"
    elif elapsed_days <= 20 and since_pct <= 28.0:
        tone = "warn"
        label = f"🟠 波段中段（已過 {elapsed_days} 日）"
        short_badge = f"已過 {elapsed_days} 日"
        risk_note = f"已連續走強 {elapsed_days} 個交易日（累漲 {since_pct:+.1f}%），現在搶進屬中後段，建議縮小倉位或等拉回月線。"
    else:
        tone = "danger"
        label = f"🔴 高檔延伸（已過 {elapsed_days} 日）"
        short_badge = f"已過 {elapsed_days} 日"
        risk_note = f"自 {start_date[5:]} 起已強勢 {elapsed_days} 個交易日（累漲 {since_pct:+.1f}%），此時搶進追高風險極高，僅宜原持股續抱！"

    return {
        "active": True,
        "elapsed_days": elapsed_days,
        "signal_days": signal_days,
        "start_date": start_date,
        "start_price": start_price,
        "since_signal_pct": since_pct,
        "label": label,
        "short_badge": short_badge,
        "tone": tone,
        "risk_note": risk_note,
    }


def _calc_score_history(
    bars: List[Dict[str, Any]],
    twii_bars: List[Dict[str, Any]],
    twoii_bars: List[Dict[str, Any]],
    max_days: int = 1260,
) -> List[Dict[str, Any]]:
    """
    回溯近 max_days（最長 5 年 ≈ 1,260 個交易日），逐日精準計算與當日主評分引擎 100% 同口徑之
    S1（策略一原版）、S2（策略二 TV V8.1 破解）、S3（策略三雙強融合 H1_Blend50）每日分數趨勢，
    並同步模擬 S3 與 S1 兩套策略的建議進出場點（大盤≥MA60＋門檻進場；破MA47 / -8% / +15%→-3%保本棘輪出場）。
    零額外網路請求，僅於個股深度查詢（skip_mis=False）時執行，5 年期總耗時約 50~80ms。
    """
    n = len(bars)
    if n < 30:
        return []

    import tri_engine as _te
    _te._load_strategy3_config()
    cfg = _te.STRATEGY3_CONFIG
    w1, w2 = float(cfg.get("w_s1", 0.50)), float(cfg.get("w_s2", 0.50))
    s3_min_blend = float(cfg.get("entry_min_blend", 65))
    s3_max_atr = float(cfg.get("max_dist_atr", 2.0))

    closes = [b["close"] for b in bars]
    vols = [b["volume"] for b in bars]

    # 1. Precompute index daily lookup tables (exact _summarize_index_metrics parity)
    def _build_idx_timeline(idx_bars: List[Dict[str, Any]]) -> Tuple[List[str], Dict[str, Dict[str, Any]]]:
        dts: List[str] = []
        mp: Dict[str, Dict[str, Any]] = {}
        cs = [x["close"] for x in idx_bars]
        for k, xb in enumerate(idx_bars):
            dt = xb["date"]
            c_k = cs[k]
            ma20_k = sum(cs[k - 19 : k + 1]) / 20.0 if k >= 19 else None
            ma60_k = sum(cs[k - 59 : k + 1]) / 60.0 if k >= 59 else None
            r5_k = round((c_k - cs[k - 5]) / cs[k - 5] * 100.0, 2) if (k >= 5 and cs[k - 5] > 0) else None
            r20_k = round((c_k - cs[k - 20]) / cs[k - 20] * 100.0, 2) if (k >= 20 and cs[k - 20] > 0) else None
            d20_k = round((c_k - ma20_k) / ma20_k * 100.0, 2) if (ma20_k and ma20_k > 0) else None
            dts.append(dt)
            mp[dt] = {
                "ret_5d": r5_k,
                "ret_20d": r20_k,
                "dist_ma20": d20_k,
                "above_ma60": bool(c_k >= ma60_k) if ma60_k else None,
            }
        return dts, mp

    import bisect
    tw_dts, tw_mp = _build_idx_timeline(twii_bars or [])
    otc_dts, otc_mp = _build_idx_timeline(twoii_bars or [])

    def _lookup_idx(dts: List[str], mp: Dict[str, Dict[str, Any]], target_dt: str) -> Dict[str, Any]:
        if not dts:
            return {"ret_5d": None, "ret_20d": None, "dist_ma20": None, "above_ma60": None}
        pos = bisect.bisect_right(dts, target_dt) - 1
        if pos < 0:
            return {"ret_5d": None, "ret_20d": None, "dist_ma20": None, "above_ma60": None}
        return mp[dts[pos]]

    # 2. Precompute Wilder ATR(14) & ADX(14) series (bit-exact with _calc_atr_adx)
    period = 14
    atr_arr: List[Optional[float]] = [None] * n
    adx_arr: List[Optional[float]] = [None] * n
    pdi_arr: List[Optional[float]] = [None] * n
    mdi_arr: List[Optional[float]] = [None] * n
    if n >= period + 2:
        trs: List[float] = []
        pdms: List[float] = []
        mdms: List[float] = []
        for i in range(1, n):
            h, l = bars[i]["high"], bars[i]["low"]
            pc, ph, pl = bars[i - 1]["close"], bars[i - 1]["high"], bars[i - 1]["low"]
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
            up_m, dn_m = h - ph, pl - l
            pdms.append(up_m if (up_m > dn_m and up_m > 0) else 0.0)
            mdms.append(dn_m if (dn_m > up_m and dn_m > 0) else 0.0)
        atr_v = sum(trs[:period]) / period
        sm_pdm = sum(pdms[:period])
        sm_mdm = sum(mdms[:period])
        sm_tr = sum(trs[:period])
        dxs: List[float] = []
        adx_v: Optional[float] = None
        for idx_t in range(period, len(trs)):
            bar_i = idx_t + 1
            atr_v = (atr_v * (period - 1) + trs[idx_t]) / period
            sm_tr = sm_tr - (sm_tr / period) + trs[idx_t]
            sm_pdm = sm_pdm - (sm_pdm / period) + pdms[idx_t]
            sm_mdm = sm_mdm - (sm_mdm / period) + mdms[idx_t]
            pdi_v = (100.0 * sm_pdm / sm_tr) if sm_tr > 0 else 0.0
            mdi_v = (100.0 * sm_mdm / sm_tr) if sm_tr > 0 else 0.0
            denom = pdi_v + mdi_v
            dx = (100.0 * abs(pdi_v - mdi_v) / denom) if denom > 0 else 0.0
            dxs.append(dx)
            if len(dxs) < period:
                adx_v = sum(dxs) / len(dxs)
            elif len(dxs) == period:
                adx_v = sum(dxs[:period]) / period
            else:
                adx_v = (adx_v * (period - 1) + dx) / period
            atr_arr[bar_i] = round(atr_v, 4)
            adx_arr[bar_i] = round(adx_v, 1) if adx_v is not None else None
            pdi_arr[bar_i] = round(pdi_v, 1) if sm_tr > 0 else None
            mdi_arr[bar_i] = round(mdi_v, 1) if sm_tr > 0 else None

    # 3. Precompute OBV & S1 / S2 series once in O(N)
    obv = [0.0] * n
    for i in range(1, n):
        if closes[i] > closes[i - 1]:
            obv[i] = obv[i - 1] + vols[i]
        elif closes[i] < closes[i - 1]:
            obv[i] = obv[i - 1] - vols[i]
        else:
            obv[i] = obv[i - 1]

    obv_sig_s1 = _ema_series(obv, 20)
    obv_diffs_s1 = [obv[i] - obv_sig_s1[i] for i in range(n)]

    # Strategy 2 MAs & OBV Z-Score (exact tri_engine.compute_s2_s3_from_bars parity)
    s20_s = _te._sma_series(closes, 20)
    e20_s = _te._ema_series(closes, 20)
    s47_s = _te._sma_series(closes, 47)
    s120_s = _te._sma_series(closes, 120)
    v20_inc_s = _te._sma_series(vols, 20)
    obv_s21 = _te._sma_series(obv, 21)
    obv_z = [0.0] * n
    for i in range(59, n):
        if obv_s21[i] is not None:
            sub_o = obv[i - 59 : i + 1]
            mu = sum(sub_o) / 60.0
            sd = math.sqrt(max(0.0, sum((x - mu) ** 2 for x in sub_o) / 60.0))
            if sd > 0:
                obv_z[i] = 35.6 * (obv[i] - obv_s21[i]) / sd
    obv_z_sig = _te._ema_series(obv_z, 9)

    start_i = max(25, n - max_days)
    exact_vp_from = max(start_i, n - 125)  # 近半年逐日精算，更早期每 5 日重算兼顧 5 年速度 (<80ms)
    cached_vp_levels: Optional[Tuple[float, float, float]] = None

    # Stateful S3 & S1 wave entry/exit trackers
    s3_in = False
    s3_entry_px = 0.0
    s3_ratchet = False
    s1_in = False
    s1_entry_px = 0.0
    s1_ratchet = False

    history: List[Dict[str, Any]] = []

    for i in range(start_i, n):
        b = bars[i]
        dt = b["date"]
        c = closes[i]
        prev_c = closes[i - 1]

        ma20 = s20_s[i]
        ma20_prev = s20_s[i - 1] if i >= 20 else ma20
        ma47 = s47_s[i]
        ma120 = s120_s[i]
        ema20 = e20_s[i]

        ret_5d = ((c - closes[i - 5]) / closes[i - 5] * 100.0) if (i >= 5 and closes[i - 5] > 0) else None
        ret_20d = ((c - closes[i - 20]) / closes[i - 20] * 100.0) if (i >= 20 and closes[i - 20] > 0) else None

        tw_m = _lookup_idx(tw_dts, tw_mp, dt)
        otc_m = _lookup_idx(otc_dts, otc_mp, dt)
        rs_5d_tw = round(ret_5d - tw_m["ret_5d"], 2) if (ret_5d is not None and tw_m["ret_5d"] is not None) else None
        rs_20d_tw = round(ret_20d - tw_m["ret_20d"], 2) if (ret_20d is not None and tw_m["ret_20d"] is not None) else None
        rs_5d_otc = round(ret_5d - otc_m["ret_5d"], 2) if (ret_5d is not None and otc_m["ret_5d"] is not None) else None
        rs_20d_otc = round(ret_20d - otc_m["ret_20d"], 2) if (ret_20d is not None and otc_m["ret_20d"] is not None) else None

        # RVOL 20 / 47 (S1 excludes today when enough bars)
        avg_v20 = (sum(vols[i - 20 : i]) / 20.0) if i >= 20 else (sum(vols[: i + 1]) / float(i + 1))
        avg_v47 = (sum(vols[i - 47 : i]) / 47.0) if i >= 47 else None
        rvol20 = round(vols[i] / avg_v20, 2) if (avg_v20 and avg_v20 > 0) else None
        rvol47 = round(vols[i] / avg_v47, 2) if (avg_v47 and avg_v47 > 0) else None

        # Exact S1 OBV state at day i
        rec_vols = [vols[k] for k in range(max(0, i - 59), i + 1) if vols[k] > 0]
        avg_v60 = (sum(rec_vols) / len(rec_vols)) if rec_vols else 1.0
        scale = max(avg_v60 * 1.5, 1.0)
        obv_cur = round(obv_diffs_s1[i] / scale * 10.0, 2)
        obv_prv = round(obv_diffs_s1[i - 1] / scale * 10.0, 2)
        obv_prv2 = round(obv_diffs_s1[i - 2] / scale * 10.0, 2) if i >= 2 else obv_prv
        obv_bull = obv_cur >= 0
        obv_imp = obv_cur > obv_prv
        obv_sus_imp = obv_imp and (obv_prv >= obv_prv2)

        # VP120 & price structure at day i (exact daily for last 125 bars, every 5 bars earlier)
        sub_bars_60 = bars[max(0, i - 64) : i + 1]
        if i >= exact_vp_from or cached_vp_levels is None or ((i - start_i) % 5 == 0):
            vp_i = _calc_volume_profile_120(bars[max(0, i - 119) : i + 1], lookback=120, bins=40)
            if vp_i.get("available"):
                cached_vp_levels = (vp_i["val"], vp_i["poc"], vp_i["vah"])
            else:
                cached_vp_levels = None
        else:
            vl, pc_v, vh = cached_vp_levels
            zc_fast = "above_vah" if c > vh else ("below_val" if c < vl else ("in_value_above_poc" if c >= pc_v else "in_value_below_poc"))
            vp_i = {"available": True, "val": vl, "poc": pc_v, "vah": vh, "zone_code": zc_fast}

        struct_i = _analyze_price_structure(sub_bars_60, ma20, vp_i)
        atr_i = atr_arr[i]
        dist_atr_i = round((c - ma20) / atr_i, 2) if (ma20 and atr_i and atr_i > 0) else None
        obv_dict_i = {"zone": "bull" if obv_bull else "bear", "improving": obv_imp}
        kc_i = _classify_k_candle(sub_bars_60, ma20, dist_atr_i, vp_i, obv_dict_i, rvol20, struct_i)

        # --- S1 6 Pillars ---
        s_trend = 0
        if ma20 and c >= ma20:
            s_trend += 8
        if ma20 and ma20_prev and ma20 >= ma20_prev:
            s_trend += 3
        if ma120 and c >= ma120:
            s_trend += 4
        elif ma47 and c >= ma47:
            s_trend += 2
        if struct_i["trend"] == "uptrend":
            s_trend += 5
        elif struct_i["trend"] == "range":
            s_trend += 2
        if struct_i["retest_held"]:
            s_trend += 5
        elif struct_i["broke_box_up"]:
            s_trend += 2
        s_trend = min(25, s_trend)

        if vp_i.get("available"):
            zc = vp_i["zone_code"]
            s_vp = 15 if zc == "above_vah" else (12 if zc == "in_value_above_poc" else (4 if zc == "in_value_below_poc" else 0))
        else:
            zc = ""
            s_vp = 7

        s_rs = 0
        if rs_20d_tw is not None and rs_20d_otc is not None:
            if rs_20d_tw > 0 and rs_20d_otc > 0:
                s_rs += 12
                rs_state = "beat_both"
            elif rs_20d_tw < 0 and rs_20d_otc < 0:
                rs_state = "lag_both"
            else:
                s_rs += 6
                rs_state = "divergent"
        elif rs_20d_tw is not None:
            if rs_20d_tw > 0:
                s_rs += 10
                rs_state = "beat_both"
            else:
                rs_state = "lag_both"
        else:
            rs_state = "divergent"
        if rs_5d_tw is not None and rs_5d_otc is not None:
            if rs_5d_tw > 0 and rs_5d_otc > 0:
                s_rs += 6
            elif rs_5d_tw > 0 or rs_5d_otc > 0:
                s_rs += 3
        if ret_20d is not None and ret_20d > 0:
            s_rs += 2
        s_rs = min(20, s_rs)

        if obv_bull:
            s_obv = 8 + (7 if obv_imp else 2)
        else:
            s_obv = 4 if obv_sus_imp else (3 if obv_imp else 0)

        is_up = c >= prev_c
        if rvol20 is not None:
            if is_up and rvol20 >= 1.15:
                s_vol = 12
            elif is_up and rvol20 >= 0.85:
                s_vol = 8
            elif (not is_up) and rvol20 <= 0.85 and ma20 and c >= ma20:
                s_vol = 8
            elif rvol20 < 0.5:
                s_vol = 1 if (not is_up) else 3
            elif (not is_up) and rvol20 >= 1.3:
                s_vol = 0
            else:
                s_vol = 5
            if rvol47 is not None and is_up and rvol47 >= 1.05:
                s_vol = min(15, s_vol + 3)
        else:
            s_vol = 5

        tw_ok = bool(tw_m["ret_20d"] is not None and tw_m["ret_20d"] > 0 and tw_m["dist_ma20"] is not None and tw_m["dist_ma20"] >= 0)
        otc_ok = bool(otc_m["ret_20d"] is not None and otc_m["ret_20d"] > 0 and otc_m["dist_ma20"] is not None and otc_m["dist_ma20"] >= 0)
        s_env = 6 if (tw_ok and otc_ok) else (3 if (tw_ok or otc_ok) else 0)
        adx_i, pdi_i, mdi_i = adx_arr[i], pdi_arr[i], mdi_arr[i]
        if adx_i is not None and pdi_i is not None and mdi_i is not None:
            if pdi_i > mdi_i and adx_i >= 20:
                s_env += 4
            elif pdi_i > mdi_i:
                s_env += 2
        s_env = min(10, s_env)

        s1_score = int(s_trend + s_vp + s_rs + s_obv + s_vol + s_env)
        s1_conf = bool(
            ma20 and c >= ma20 and struct_i["retest_held"] and kc_i["color"] != "black"
            and (obv_bull or obv_imp) and (rvol20 is None or rvol20 >= 0.65)
        )
        s1_a = 1 if (rs_state == "beat_both" and s1_conf) else 0

        # --- S2 Cracked TV V8.1 ---
        s2_obv_val = round(obv_z[i], 1)
        s2_obv_sig_val = obv_z_sig[i] if obv_z_sig[i] is not None else 0.0
        if s2_obv_val > 0 and s2_obv_val > s2_obv_sig_val:
            s2_obv_pts = 20
        elif s2_obv_val > 0:
            s2_obv_pts = 12
        elif s2_obv_val > s2_obv_sig_val:
            s2_obv_pts = 8
        else:
            s2_obv_pts = 0

        s2_price = (10 if (ema20 and c > ema20) else 0) + (10 if (ma47 and c > ma47) else 0)
        s2_rs = 20 if rs_state == "beat_both" else (0 if rs_state == "lag_both" else 10)
        v20_inc_i = v20_inc_s[i]
        rvol20_s2 = round(vols[i] / v20_inc_i, 2) if (v20_inc_i and v20_inc_i > 0) else None
        s2_vol = 15 if (rvol20_s2 is not None and rvol20_s2 >= 2.0) else (10 if (rvol20_s2 is not None and rvol20_s2 >= 1.5) else 0)
        s2_vp = 10 if zc == "above_vah" else (5 if zc in ("in_above_poc", "in_value_above_poc") else 0)
        s2_env = 15 if (tw_ok and otc_ok) else (8 if (tw_ok or otc_ok) else 0)
        s2_score = int(s2_price + s2_obv_pts + s2_rs + s2_vol + s2_vp + s2_env)

        c_gt_e20 = bool(ema20 and c > ema20)
        s20_gt_s47 = bool(ma20 and ma47 and ma20 > ma47)
        if c_gt_e20 and s20_gt_s47 and s2_obv_val > 0:
            v81_k = "y"
        elif (not c_gt_e20) and s2_obv_val <= 0:
            v81_k = "b"
        else:
            v81_k = "n"

        # --- S3 H1_Blend50 ---
        s3_base = w1 * float(s1_score) + w2 * float(s2_score)
        s3_score = int(round(max(0.0, min(100.0, s3_base))))
        mkt_ok = 1 if (tw_m["above_ma60"] is None or tw_m["above_ma60"]) else 0
        atr_ok = (dist_atr_i is None) or (dist_atr_i <= s3_max_atr)

        # --- S3 Suggested Entry / Exit State Machine ---
        s3p = 0
        s3r = None
        if s3_in:
            ret_pct = (c / s3_entry_px - 1.0) * 100.0 if s3_entry_px > 0 else 0.0
            if ret_pct >= 15.0:
                s3_ratchet = True
            stop_lim = -3.0 if s3_ratchet else -8.0
            if ret_pct <= stop_lim:
                s3p = -2  # 停損/保本棘輪出場
                s3r = round(ret_pct, 1)
                s3_in = False
                s3_ratchet = False
            elif ma47 is not None and c < ma47:
                s3p = -1  # 破 MA47 出場
                s3r = round(ret_pct, 1)
                s3_in = False
                s3_ratchet = False
            else:
                s3p = 1   # 持倉續抱
                s3r = round(ret_pct, 1)
        else:
            if mkt_ok and v81_k == "y" and s3_base >= s3_min_blend and atr_ok:
                s3p = 2   # 建議買進
                s3_in = True
                s3_entry_px = c
                s3_ratchet = False
                s3r = 0.0

        # --- S1 Suggested Entry / Exit State Machine ---
        s1p = 0
        s1r = None
        if s1_in:
            ret_pct = (c / s1_entry_px - 1.0) * 100.0 if s1_entry_px > 0 else 0.0
            if ret_pct >= 15.0:
                s1_ratchet = True
            stop_lim = -3.0 if s1_ratchet else -8.0
            if ret_pct <= stop_lim:
                s1p = -2
                s1r = round(ret_pct, 1)
                s1_in = False
                s1_ratchet = False
            elif ma47 is not None and c < ma47:
                s1p = -1
                s1r = round(ret_pct, 1)
                s1_in = False
                s1_ratchet = False
            else:
                s1p = 1
                s1r = round(ret_pct, 1)
        else:
            if mkt_ok and s1_a == 1 and s1_score >= 70 and atr_ok:
                s1p = 2
                s1_in = True
                s1_entry_px = c
                s1_ratchet = False
                s1r = 0.0

        rec: Dict[str, Any] = {
            "d": dt,
            "c": round(c, 2),
            "s1": s1_score,
            "s2": s2_score,
            "s3": s3_score,
            "k": v81_k,
            "a": s1_a,
            "mkt": mkt_ok,
            "s3p": s3p,
            "s1p": s1p,
        }
        if s3r is not None:
            rec["s3r"] = s3r
        if s1r is not None:
            rec["s1r"] = s1r
        history.append(rec)

    return history


def _fetch_benchmarks_by_region(region: str = "TW", force: bool = False) -> Dict[str, Any]:
    """依市場自動抓取對應雙基準指數（TW: 加權+櫃買 / US: S&P500+Nasdaq100 / JP: 日經225+TOPIX）。"""
    reg = (region or "TW").upper()
    if reg == "TW":
        b = _fetch_benchmarks(force=force)
        b["b1_name"] = "加權指數"
        b["b2_name"] = "櫃買指數"
        return b

    now = time.time()
    cached = _REGION_BENCH_CACHE.get(reg)
    if not force and cached and (now - cached["ts"]) < _BENCHMARK_TTL_SEC:
        return cached["data"]

    if reg == "US":
        s1, n1, s2, n2 = "^GSPC", "S&P 500", "^NDX", "Nasdaq 100"
    else:
        s1, n1, s2, n2 = "^N225", "日經 225", "1306.T", "TOPIX"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(_fetch_yahoo_daily_candles, s1, "6y", 8)
        f2 = ex.submit(_fetch_yahoo_daily_candles, s2, "6y", 8)
        r1 = f1.result()
        r2 = f2.result()

    data = {
        "twii": {"bars": r1["bars"] if r1 else [], "live": False, "mis": None},
        "twoii": {"bars": r2["bars"] if r2 else [], "live": False, "mis": None},
        "b1_name": n1,
        "b2_name": n2,
    }
    if data["twii"]["bars"]:
        _REGION_BENCH_CACHE[reg] = {"ts": now, "data": data}
    return data


def _resolve_any_stock(raw_code: str, market_hint: str = "") -> Dict[str, Any]:
    """自動辨識台股 (TW)、美股 (US)、日股 (JP) 代號或名稱，回傳完整元資料。"""
    q = str(raw_code or "").strip()
    q_up = q.upper()
    hint = (market_hint or "").strip().upper()

    # 1. 先比對內建日本 AI 5 大材料股與美/日 Top10 清單（支援中文名、英文名與代號）
    for j in JP_AI_LIST:
        if q_up in (j["code"].upper(), j["ticker"].upper(), j["jp_code"].upper()) or (q and q.lower() in j["name"].lower()):
            return {
                "region": "JP", "code": j["ticker"], "symbol": j["ticker"], "name": j["name"],
                "tw_market": "jp", "exchange": "日股 東證", "currency": "JPY",
                "unit_shares": 100, "unit_label": "手(100股)", "vol_unit": "千股", "vol_div": 1000.0,
            }
    for j in TOP10_CONFIG.get("JP", []):
        if q_up in (j["symbol"].upper(), f"{j['code']}.T") or (hint == "JP" and q_up == j["code"].upper()) or (q and q.lower() in j["name"].lower()):
            return {
                "region": "JP", "code": j["symbol"], "symbol": j["symbol"], "name": j["name"],
                "tw_market": "jp", "exchange": "日股 東證", "currency": "JPY",
                "unit_shares": 100, "unit_label": "手(100股)", "vol_unit": "千股", "vol_div": 1000.0,
            }
    for u in TOP10_CONFIG.get("US", []):
        if q_up in (u["code"].upper(), u["symbol"].upper()) or (q and q.lower() == u["name"].lower()):
            return {
                "region": "US", "code": u["symbol"], "symbol": u["symbol"], "name": u["name"],
                "tw_market": "us", "exchange": "美股", "currency": "USD",
                "unit_shares": 1, "unit_label": "股", "vol_unit": "萬股", "vol_div": 10000.0,
            }

    # 2. 明確指定日股 (.T 或 market=JP)
    if q_up.endswith(".T") or hint == "JP":
        sym = q_up if q_up.endswith(".T") else f"{q_up}.T"
        return {
            "region": "JP", "code": sym, "symbol": sym, "name": sym,
            "tw_market": "jp", "exchange": "日股 東證", "currency": "JPY",
            "unit_shares": 100, "unit_label": "手(100股)", "vol_unit": "千股", "vol_div": 1000.0,
        }

    # 3. 明確指定美股，或純英文字母/美股代碼格式（如 NVDA、PLTR、BRK-B、QQQ）
    is_us_like = (
        hint == "US"
        or (
            bool(q_up)
            and not q_up.endswith(".TW")
            and not q_up.endswith(".TWO")
            and all(ch.isalpha() or ch in ("-", ".") for ch in q_up)
            and any(ch.isalpha() for ch in q_up)
            and all(ord(ch) < 128 for ch in q_up)
        )
    )
    if is_us_like:
        return {
            "region": "US", "code": q_up, "symbol": q_up, "name": q_up,
            "tw_market": "us", "exchange": "美股", "currency": "USD",
            "unit_shares": 1, "unit_label": "股", "vol_unit": "萬股", "vol_div": 10000.0,
        }

    # 4. 台股模式（數字代號、.TW/.TWO 或中文公司名）
    tw_info = _resolve_tw_stock(raw_code)
    tw_info.update({
        "region": "TW", "currency": "TWD",
        "unit_shares": 1000, "unit_label": "張(1000股)", "vol_unit": "張", "vol_div": 1000.0,
    })
    return tw_info


def analyze_tw_stock(
    raw_code: str,
    force: bool = False,
    prefetched_info: Optional[Dict[str, Any]] = None,
    prefetched_bench: Optional[Dict[str, Any]] = None,
    prefetched_margin: Optional[Dict[str, Any]] = None,
    skip_mis: bool = False,
    official_bar: Optional[Dict[str, Any]] = None,
    market_hint: str = "",
) -> Dict[str, Any]:
    """
    核心入口：支援台股 (TW)、美股 (US)、日股 (JP) 代號或名稱，回傳完整 MSBK V8.1 指標、0-100 分數、
    A/B/C/D 矩陣、四道濾網、3 秒買賣燈號與風控建議。
    """
    info = dict(prefetched_info) if prefetched_info else _resolve_any_stock(raw_code, market_hint=market_hint)
    if "region" not in info:
        info.update({
            "region": "TW", "currency": "TWD",
            "unit_shares": 1000, "unit_label": "張(1000股)", "vol_unit": "張", "vol_div": 1000.0,
        })
    region = info["region"]
    code = info["code"]
    if not code:
        return {"ok": False, "error": "請輸入有效的股票代碼（台股如 2330、3081；美股如 NVDA、AVGO；日股如 4062.T）"}

    cache_key = f"{region}:{code}"
    now = time.time()
    if prefetched_bench is None and not force:
        cached = _STOCK_CACHE.get(cache_key)
        if cached and (now - cached["ts"]) < _STOCK_TTL_SEC:
            res = dict(cached["payload"])
            res["cached"] = True
            return res

    # 1. 平行抓取：對應市場雙大盤基準 ＋ 個股日線 ＋ (台股專屬: 即時 MIS 與融資維持率)
    is_tw = (region == "TW")
    ex_prefix = "otc" if info.get("tw_market") == "otc" else "tse"
    mis_candidates = [f"{ex_prefix}_{code}.tw"] if is_tw else []
    if is_tw and info.get("fallback_probe"):
        mis_candidates = [f"tse_{code}.tw", f"otc_{code}.tw"]

    if prefetched_bench is not None and (skip_mis or not is_tw):
        bench = prefetched_bench
        margin_meta = prefetched_margin if is_tw else None
        mis_map = {}
        fundamental = None
        stock_raw = _fetch_yahoo_daily_candles(info["symbol"], "1y", 7)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            f_bench = ex.submit(_fetch_benchmarks_by_region, region, force) if prefetched_bench is None else None
            f_stock = ex.submit(_fetch_yahoo_daily_candles, info["symbol"], "6y" if not skip_mis else "1y", 8)
            f_mis = ex.submit(_fetch_twse_mis_quote, mis_candidates, 5) if (is_tw and not skip_mis) else None
            f_margin = ex.submit(_fetch_margin_monitor, force) if (is_tw and prefetched_margin is None) else None
            f_fund = ex.submit(fetch_stock_fundamentals, region, code, None, force, info.get("tw_market", "")) if prefetched_bench is None else None
            bench = f_bench.result() if f_bench else prefetched_bench
            stock_raw = f_stock.result()
            mis_map = f_mis.result() if f_mis else {}
            margin_meta = f_margin.result() if f_margin else (prefetched_margin if is_tw else None)
            fundamental = f_fund.result() if f_fund else None

    # 台股若預設市場抓不到日線，自動切換 .TW <-> .TWO 重試
    if not stock_raw and is_tw:
        alt_sym = f"{code}.TWO" if info["symbol"].endswith(".TW") else f"{code}.TW"
        stock_raw = _fetch_yahoo_daily_candles(alt_sym, "6y" if not skip_mis else "1y", 8)
        if stock_raw:
            info["symbol"] = alt_sym
            info["tw_market"] = "otc" if alt_sym.endswith(".TWO") else "tse"
            info["exchange"] = "上櫃" if alt_sym.endswith(".TWO") else "上市"
            if not skip_mis:
                alt_prefix = "otc" if info["tw_market"] == "otc" else "tse"
                if f"{alt_prefix}_{code}" not in mis_map:
                    mis_map.update(_fetch_twse_mis_quote([f"{alt_prefix}_{code}.tw"], 4))

    if not stock_raw or len(stock_raw["bars"]) < 25:
        return {
            "ok": False,
            "error": f"查無「{raw_code}」足夠的日線交易資料（支援台股如 2330/3081、美股如 NVDA/AVGO、日股如 4062.T）",
        }

    live_q = mis_map.get(f"{info['tw_market']}_{code}") or mis_map.get(f"tse_{code}") or mis_map.get(f"otc_{code}")
    if live_q and live_q.get("name") and info["name"] == code:
        info["name"] = live_q["name"]
    elif stock_raw.get("meta", {}).get("shortName") and info["name"] == code:
        info["name"] = stock_raw["meta"]["shortName"]

    if official_bar and not live_q:
        bars, is_live_merged = _merge_live_bar(stock_raw["bars"], official_bar, is_index=False)
    else:
        bars, is_live_merged = _merge_live_bar(stock_raw["bars"], live_q, is_index=False)
    closes = [b["close"] for b in bars]
    vols = [b["volume"] for b in bars]
    last = bars[-1]
    prev = bars[-2]

    # 2. 基本價格與均線
    c = last["close"]
    prev_c = prev["close"]
    chg_1d = round(c - prev_c, 2)
    chg_1d_pct = round((c - prev_c) / prev_c * 100.0, 2) if prev_c > 0 else 0.0
    gap_pct = round((last["open"] - prev_c) / prev_c * 100.0, 2) if prev_c > 0 else 0.0

    ma5 = _sma(closes, 5)
    ma10 = _sma(closes, 10)
    ma20 = _sma(closes, 20)
    ma20_prev = _sma(closes[:-1], 20) if len(closes) >= 21 else ma20
    ma47 = _sma(closes, 47)
    ma60 = _sma(closes, 60)
    ma120 = _sma(closes, 120)

    ret_5d = _calc_return_pct(closes, 5)
    ret_20d = _calc_return_pct(closes, 20)
    ret_60d = _calc_return_pct(closes, 60)
    dist_ma20_pct = round((c - ma20) / ma20 * 100.0, 2) if ma20 else None
    dist_ma120_pct = round((c - ma120) / ma120 * 100.0, 2) if ma120 else None

    # 3. 兩市大盤與 RS 相對強弱
    b1_name = bench.get("b1_name") or ("S&P 500" if region == "US" else ("日經 225" if region == "JP" else "加權指數"))
    b2_name = bench.get("b2_name") or ("Nasdaq 100" if region == "US" else ("TOPIX" if region == "JP" else "櫃買指數"))
    twii_m = _summarize_index_metrics(bench["twii"]["bars"])
    twoii_m = _summarize_index_metrics(bench["twoii"]["bars"])

    date_aligned = (
        last["date"] == twii_m["date"]
        and (twoii_m["date"] is None or last["date"] == twoii_m["date"])
    )
    date_status = "同日對齊" if date_aligned else f"異日留意（個股 {last['date']}／{b1_name} {twii_m['date']}）"

    rs_5d_twii = round(ret_5d - twii_m["ret_5d"], 2) if (ret_5d is not None and twii_m["ret_5d"] is not None) else None
    rs_20d_twii = round(ret_20d - twii_m["ret_20d"], 2) if (ret_20d is not None and twii_m["ret_20d"] is not None) else None
    rs_5d_twoii = round(ret_5d - twoii_m["ret_5d"], 2) if (ret_5d is not None and twoii_m["ret_5d"] is not None) else None
    rs_20d_twoii = round(ret_20d - twoii_m["ret_20d"], 2) if (ret_20d is not None and twoii_m["ret_20d"] is not None) else None
    mkt_5d_diff = round(twoii_m["ret_5d"] - twii_m["ret_5d"], 2) if (twoii_m["ret_5d"] is not None and twii_m["ret_5d"] is not None) else None
    mkt_20d_diff = round(twoii_m["ret_20d"] - twii_m["ret_20d"], 2) if (twoii_m["ret_20d"] is not None and twii_m["ret_20d"] is not None) else None

    # 4. 量比 (RVOL 20 / 47)、ATR、ADX、OBV、分價量 120、結構
    avg_v20 = _sma(vols[:-1], 20) if len(vols) >= 21 else _sma(vols, 20)
    avg_v47 = _sma(vols[:-1], 47) if len(vols) >= 48 else _sma(vols, 47)
    rvol20 = round(last["volume"] / avg_v20, 2) if (avg_v20 and avg_v20 > 0) else None
    rvol47 = round(last["volume"] / avg_v47, 2) if (avg_v47 and avg_v47 > 0) else None

    if rvol20 is None:
        vol_state = "無量能資料"
        vol_anomaly = "待同步"
    elif rvol20 >= 2.2:
        vol_state = "爆量"
        vol_anomaly = "異常放量"
    elif rvol20 >= 1.25:
        vol_state = "放量"
        vol_anomaly = "正常"
    elif rvol20 <= 0.55:
        vol_state = "量縮"
        vol_anomaly = "正常"
    else:
        vol_state = "溫和"
        vol_anomaly = "正常"

    atr_adx = _calc_atr_adx(bars, 14)
    atr_val = atr_adx["atr"]
    dist_ma20_atr = round((c - ma20) / atr_val, 2) if (ma20 and atr_val and atr_val > 0) else None
    kc20 = _calc_keltner_20(bars, 20)

    adx_v = atr_adx["adx"]
    if adx_v is None:
        adx_label = "計算中"
    elif adx_v >= 25:
        adx_label = "趨勢"
    elif adx_v >= 18:
        adx_label = "醞釀"
    else:
        adx_label = "盤整"

    obv = _calc_obv_metrics(bars)
    vp = _calc_volume_profile_120(bars, lookback=120, bins=40)
    struct = _analyze_price_structure(bars, ma20, vp)
    k_candle = _classify_k_candle(bars, ma20, dist_ma20_atr, vp, obv, rvol20, struct)

    # 5. 六大構面計分 (合計 0 - 100 分，嚴格呼應 MSBK V8.1 第 3 頁 6 項讀圖重點)
    pillars = []

    # (1) 價格趨勢與結構 (25 分)
    s_trend = 0
    trend_reasons = []
    if ma20 and c >= ma20:
        s_trend += 8
        trend_reasons.append(f"站上月線 {round(ma20, 2)}")
    else:
        trend_reasons.append(f"仍在月線下方 ({dist_ma20_pct}%)")
    if ma20 and ma20_prev and ma20 >= ma20_prev:
        s_trend += 3
    if ma120 and c >= ma120:
        s_trend += 4
        trend_reasons.append("站穩半年線")
    elif ma47 and c >= ma47:
        s_trend += 2
    if struct["trend"] == "uptrend":
        s_trend += 5
        trend_reasons.append("日線高低點抬高")
    elif struct["trend"] == "range":
        s_trend += 2
    if struct["retest_held"]:
        s_trend += 5
        trend_reasons.append("回測守住關鍵區")
    elif struct["broke_box_up"]:
        s_trend += 2
    s_trend = min(25, s_trend)
    pillars.append({
        "key": "trend",
        "name": "價格趨勢與結構",
        "score": s_trend,
        "max": 25,
        "summary": "、".join(trend_reasons[:3]),
    })

    # (2) 分價量 120 位置 (15 分)
    s_vp = 0
    if vp.get("available"):
        zc = vp["zone_code"]
        if zc == "above_vah":
            s_vp = 15
            vp_sum = f"突破 VAH 上緣 ({vp['vah']})，上方無明顯套牢"
        elif zc == "in_value_above_poc":
            s_vp = 12
            vp_sum = f"價值區內且位處 POC 量峰 ({vp['poc']}) 上方"
        elif zc == "in_value_below_poc":
            s_vp = 4
            vp_sum = f"雖在價值區內，但位處 POC 量峰 ({vp['poc']}) 下方承壓"
        else:
            s_vp = 0
            vp_sum = f"跌破 VAL 下緣 ({vp['val']})，籌碼全面套牢"
    else:
        s_vp = 7
        vp_sum = "分價量資料不足，改以均線結構判讀"
    pillars.append({
        "key": "vp",
        "name": "分價量 120 籌碼位",
        "score": s_vp,
        "max": 15,
        "summary": vp_sum,
    })

    # (3) 相對強弱 RS (20 分)
    s_rs = 0
    if rs_20d_twii is not None and rs_20d_twoii is not None:
        if rs_20d_twii > 0 and rs_20d_twoii > 0:
            s_rs += 12
            rs_20_state = "beat_both"
            rs_sum = f"20 日跑贏兩市（加權 {rs_20d_twii:+.1f}%／櫃買 {rs_20d_twoii:+.1f}%）"
        elif rs_20d_twii < 0 and rs_20d_twoii < 0:
            s_rs += 0
            rs_20_state = "lag_both"
            rs_sum = f"20 日落後兩市（加權 {rs_20d_twii:+.1f}%／櫃買 {rs_20d_twoii:+.1f}%）"
        else:
            s_rs += 6
            rs_20_state = "divergent"
            rs_sum = f"20 日對兩市分歧（加權 {rs_20d_twii:+.1f}%／櫃買 {rs_20d_twoii:+.1f}%）"
    elif rs_20d_twii is not None:
        if rs_20d_twii > 0:
            s_rs += 10
            rs_20_state = "beat_both"
            rs_sum = f"20 日跑贏加權 ({rs_20d_twii:+.1f}%)"
        else:
            s_rs += 0
            rs_20_state = "lag_both"
            rs_sum = f"20 日落後加權 ({rs_20d_twii:+.1f}%)"
    else:
        rs_20_state = "divergent"
        rs_sum = "RS 資料不足"

    if rs_5d_twii is not None and rs_5d_twoii is not None:
        if rs_5d_twii > 0 and rs_5d_twoii > 0:
            s_rs += 6
        elif rs_5d_twii > 0 or rs_5d_twoii > 0:
            s_rs += 3
    if ret_20d is not None and ret_20d > 0:
        s_rs += 2
    s_rs = min(20, s_rs)
    pillars.append({
        "key": "rs",
        "name": "相對強弱 RS",
        "score": s_rs,
        "max": 20,
        "summary": rs_sum,
    })

    # (4) OBV 能量潮 (15 分)
    s_obv = 0
    if obv["zone"] == "bull":
        s_obv += 8
        s_obv += 7 if obv["improving"] else 2
    else:
        s_obv += 4 if obv["sustained_improving"] else (3 if obv["improving"] else 0)
    pillars.append({
        "key": "obv",
        "name": "OBV 能量潮",
        "score": s_obv,
        "max": 15,
        "summary": f"{obv['label']}（讀值 {obv['strength']:+.1f}，{'零軸上強區' if obv['zone']=='bull' else '零軸下弱區'}）",
    })

    # (5) 成交量與量比 RVOL (15 分)
    s_vol = 0
    is_price_up = c >= prev_c
    if rvol20 is not None:
        if is_price_up and rvol20 >= 1.15:
            s_vol = 12
            vol_sum = f"價漲量增（量比20 {rvol20:.2f}×），買盤參與度佳"
        elif is_price_up and rvol20 >= 0.85:
            s_vol = 8
            vol_sum = f"溫和走揚（量比20 {rvol20:.2f}×）"
        elif (not is_price_up) and rvol20 <= 0.85 and ma20 and c >= ma20:
            s_vol = 8
            vol_sum = f"拉回縮量守月線（量比20 {rvol20:.2f}×），籌碼安定"
        elif rvol20 < 0.5:
            s_vol = 1 if (not is_price_up) else 3
            vol_sum = f"量能偏低（量比20 {rvol20:.2f}×），市場參與度不足"
        elif (not is_price_up) and rvol20 >= 1.3:
            s_vol = 0
            vol_sum = f"帶量下殺（量比20 {rvol20:.2f}×），警戒出貨賣壓"
        else:
            s_vol = 5
            vol_sum = f"量能常態（量比20 {rvol20:.2f}×）"
        if rvol47 is not None and is_price_up and rvol47 >= 1.05:
            s_vol = min(15, s_vol + 3)
    else:
        s_vol = 5
        vol_sum = "量比資料不足"
    pillars.append({
        "key": "volume",
        "name": "成交量與量比",
        "score": s_vol,
        "max": 15,
        "summary": vol_sum,
    })

    # (6) 兩市大盤環境與 ADX 趨勢 (10 分)
    s_env = 0
    twii_ok = (twii_m["ret_20d"] is not None and twii_m["ret_20d"] > 0) and (twii_m["dist_ma20"] is not None and twii_m["dist_ma20"] >= 0)
    twoii_ok = (twoii_m["ret_20d"] is not None and twoii_m["ret_20d"] > 0) and (twoii_m["dist_ma20"] is not None and twoii_m["dist_ma20"] >= 0)
    if twii_ok and twoii_ok:
        s_env += 6
        env_txt = "加權與櫃買雙強，大盤順風"
    elif twii_ok or twoii_ok:
        s_env += 3
        env_txt = "兩市僅單邊強勢，需挑強勢族群"
    else:
        env_txt = "兩市 20 日皆弱，大盤逆風控水位"

    if adx_v is not None and atr_adx["plus_di"] is not None and atr_adx["minus_di"] is not None:
        if atr_adx["plus_di"] > atr_adx["minus_di"] and adx_v >= 20:
            s_env += 4
        elif atr_adx["plus_di"] > atr_adx["minus_di"]:
            s_env += 2
    pillars.append({
        "key": "market",
        "name": "兩市環境與趨勢強度",
        "score": min(10, s_env),
        "max": 10,
        "summary": f"{env_txt}｜ADX {adx_v if adx_v is not None else '--'}（{adx_label}）",
    })

    total_score = sum(p["score"] for p in pillars)

    # 6. MSBK 交易矩陣 (A / B / C / D 或 分歧) 判定
    price_and_vol_confirmed = bool(
        ma20
        and c >= ma20
        and struct["retest_held"]
        and k_candle["color"] != "black"
        and (obv["zone"] == "bull" or obv["improving"])
        and (rvol20 is None or rvol20 >= 0.65)
    )

    if rs_20_state == "beat_both":
        if price_and_vol_confirmed:
            matrix = {
                "code": "A",
                "title": "A｜跑贏＋已確認",
                "tone": "bull",
                "action": "順勢偏多／可分批進場或續抱",
                "desc": "20 日跑贏加權與櫃買，且收盤站穩關鍵區並完成回測守住，量價證據一致。",
                "next_step": "觀察後續是否持續墊高高低點；只要收盤跌回關鍵支撐區下方就撤回判斷。",
            }
        else:
            matrix = {
                "code": "B",
                "title": "B｜跑贏＋未確認",
                "tone": "warn",
                "action": "列入觀察名單／等收盤與回測確認",
                "desc": "20 日相對兩市抗跌或領先，但價格仍受制於月線／前高壓力，或尚未驗證回測。",
                "next_step": "不先猜突破；等日線收盤正式站上關鍵區並量價回測守住，才移入 A 格進場。",
            }
    elif rs_20_state == "lag_both":
        if price_and_vol_confirmed:
            matrix = {
                "code": "C",
                "title": "C｜落後＋改善已確認",
                "tone": "info",
                "action": "局部修復／僅宜小部位短打試單",
                "desc": "20 日仍落後兩市，但短線已收復月線／關鍵區且回測獲得量價支持，屬修復格局。",
                "next_step": "先當反彈修復處理，倉位減半、嚴守剛收復區間下緣，勿誤當全面翻多。",
            }
        else:
            matrix = {
                "code": "D",
                "title": "D｜落後＋未確認",
                "tone": "danger",
                "action": "弱勢觀望／嚴禁盲目抄底",
                "desc": "20 日落後兩市，且價格結構與量能均未確認轉強，仍處弱勢區。",
                "next_step": "即使單日出現紅 K 或 OBV 短線回升，先看能否站回月線與 POC 量峰，切忌搶接刀。",
            }
    else:
        if price_and_vol_confirmed:
            matrix = {
                "code": "DIV-OK",
                "title": "分歧＋結構已確認",
                "tone": "info",
                "action": "可輕倉順勢／留意兩市輪動",
                "desc": "20 日對加權與櫃買一正一負（分歧），不硬塞入 A/C；但個股本身結構與量價已確認守住。",
                "next_step": "待另一個市場 RS 也翻正即可升級 A 格；跌破關鍵支撐則立刻減碼。",
            }
        else:
            matrix = {
                "code": "DIV-WAIT",
                "title": "分歧＋未確認",
                "tone": "warn",
                "action": "分歧整理／暫緩出手",
                "desc": "20 日對加權與櫃買表現分歧，且價格結構或量能尚未確認，勝率偏低。",
                "next_step": "等待方向明朗，觀察是否能放量站穩月線並完成回測。",
            }

    # 7. 第 4 道籌碼排雷燈（台股接 MSBK 融資維持率；美/日股採中性放行並提示市場專屬風險）
    if is_tw:
        margin_row = ((margin_meta or {}).get("by_code") or {}).get(code)
        margin_chip = _evaluate_margin_chip(margin_row, margin_meta, dist_ma20_atr, info["tw_market"])
    elif region == "US":
        margin_chip = {
            "available": False,
            "passed": True,
            "tone": "info",
            "badge": "美股財報提醒",
            "headline": "美股無個股維持率，請自行確認財報日（財報前 1–2 日勿新開倉，嚴防跳空 ±15%）",
            "detail": "美股無漲跌幅限制，請務必透過下方 ATR 計算機嚴控單筆部位風險。",
            "date": last["date"],
        }
    else:
        margin_chip = {
            "available": False,
            "passed": True,
            "tone": "info",
            "badge": "日股匯率提醒",
            "headline": "日股無每日維持率，外銷 AI 材料／半導體股請留意日圓匯率（USD/JPY）與 100 股交易單位",
            "detail": "20 年回測顯示日本 AI 5 大材料股單筆期望 +4.02%（PF 2.43），表現遠優於傳統大權值股。",
            "date": last["date"],
        }

    twii_above_ma60 = twii_m.get("above_ma60")
    gate_market_ok = bool(twii_above_ma60) if twii_above_ma60 is not None else True
    gate_overheat_ok = (dist_ma20_atr is None) or (dist_ma20_atr <= 2.0)
    gate_matrix_ok = matrix["code"] == "A"
    gate_margin_ok = bool(margin_chip.get("passed", True))

    # 計算連 2 日收破 MA20 防洗盤狀態
    below_ma20_days = 0
    if ma20 and len(bars) >= 2:
        if c < ma20:
            below_ma20_days = 1
            m20_y = _sma(closes[:-1], 20)
            if m20_y and bars[-2]["close"] < m20_y:
                below_ma20_days = 2

    below_ma47 = bool(ma47 and c < ma47)
    hard_stop_8pct = round(c * 0.92, 2)
    ma47_r = round(ma47, 2) if ma47 else None
    ma20_r = round(ma20, 2) if ma20 else None
    wave_stop_price = max(ma47_r, hard_stop_8pct) if (ma47_r and ma47_r < c) else hard_stop_8pct
    wave_stop_label = (
        f"MA47 波段生命線 ({ma47_r})"
        if (ma47_r and ma47_r < c and ma47_r >= hard_stop_8pct)
        else f"-8% 硬停損底線 ({hard_stop_8pct})"
    )

    if gate_matrix_ok and gate_market_ok and gate_overheat_ok and gate_margin_ok:
        golden_overall = {
            "status": "pass",
            "tone": "ok",
            "title": "🟢 通過 26 年高期望進場四道濾網（歷史年化 12.7%～14.1%｜PF 1.71～1.87）",
            "advice": "大盤站穩季線順風、個股處於 A 格確認、未過熱（≤2 ATR）且無融資斷頭風險。建議分批進場，出場改守「連 2 日破 MA20」或「破 MA47」（搭配 -8% 硬停損）防洗盤。",
        }
    elif gate_matrix_ok and not gate_market_ok:
        golden_overall = {
            "status": "veto_market",
            "tone": "danger",
            "title": "🔒 大盤季線逆風否決鎖（加權位於 MA60 下方，暫緩積極買進）",
            "advice": "個股雖符合 A 格，但 26 年實測顯示加權在 MA60 下方硬做多易於空頭補跌被巴。建議保守觀望，或將部位嚴控在正常倉位 3 成以內。",
        }
    elif gate_matrix_ok and not gate_overheat_ok:
        golden_overall = {
            "status": "warn_overheat",
            "tone": "warn",
            "title": f"⚠️ 短線過熱禁止追高（距月線 +{dist_ma20_atr:.2f} ATR > 2.0 ATR）",
            "advice": "26 年數據顯示短線乖離 >2 ATR 或 85 分以上時，未來 5 日追價報酬反而最低。空手請忍住不追，等拉回靠攏月線再切入；持股者可續抱或上移停利。",
        }
    elif not gate_margin_ok:
        golden_overall = {
            "status": "veto_margin",
            "tone": "danger",
            "title": f"💣 融資籌碼警戒燈（{margin_chip['badge']}，嚴防多殺多斷頭）",
            "advice": margin_chip["detail"],
        }
    elif not gate_market_ok:
        golden_overall = {
            "status": "wait_bear",
            "tone": "danger",
            "title": "🔒 大盤季線下方且個股尚未 A 格確認（保留現金為上）",
            "advice": "加權指數低於 MA60 季線且個股結構未完成確認，雙重逆風下切忌搶反彈或凹單。",
        }
    elif not gate_overheat_ok:
        golden_overall = {
            "status": "warn_overheat",
            "tone": "warn",
            "title": f"⚠️ 乖離過熱警戒（距月線 +{dist_ma20_atr:.2f} ATR），切忌追價",
            "advice": "短線偏離月線過遠且結構尚未完成回測確認，建議等拉回整理後再評估。",
        }
    else:
        golden_overall = {
            "status": "wait",
            "tone": "info",
            "title": "⏳ 大盤順風可留意，待個股升級 A 格且達 70 分再出手",
            "advice": "大盤位於 MA60 季線上方屬偏多背景，但本檔尚未同時滿足 A 格與 70 分門檻，先放觀察名單等待發動。",
        }

    # 7a-2. 🚀 26 年實證「趁勢可輕倉追高」指標（僅針對 > +2.0 ATR 過熱強勢股）
    # 2000–2026 台股 574 檔＋美股 537 檔實測：
    # ① 機構爆量創半年高（量比 ≥ 3.5× ＋ 紅K ＋ 創近 120 日新高）：台 PF 2.04(+5.13%) / 美 PF 2.13(+3.88%)
    # ② 主升段續強（連續過熱 ≥ 3 日 ＋ 20日漲 18~45% ＋ 量比 1.0~3.5× ＋ 未跌逾 -2%）：台 PF 1.98(+5.31%) / 美 PF 1.73(+3.19%)
    # 嚴格風控：必須大盤 ≥ MA60（順風期）才開燈；空頭期全面鎖定；進場限半倉＋守 MA47 / -8% 停損。
    overheat_streak = 0
    if len(bars) >= 35 and atr_val and atr_val > 0:
        # 逐日往回計數連續收盤距 MA20 > 2.0 ATR 天數（上限回看 15 日）
        for back in range(min(15, len(bars) - 20)):
            idx_b = len(bars) - 1 - back
            if idx_b < 20:
                break
            m20_b = sum(bars[k]["close"] for k in range(idx_b - 19, idx_b + 1)) / 20.0
            # 近 14 日 ATR
            tr_sum = 0.0
            tr_cnt = 0
            for k in range(max(1, idx_b - 13), idx_b + 1):
                bh, bl, pc = bars[k]["high"], bars[k]["low"], bars[k - 1]["close"]
                tr_sum += max(bh - bl, abs(bh - pc), abs(bl - pc))
                tr_cnt += 1
            atr_b = (tr_sum / tr_cnt) if tr_cnt > 0 else atr_val
            if atr_b > 0 and ((bars[idx_b]["close"] - m20_b) / atr_b) > 2.0:
                overheat_streak += 1
            else:
                break

    prior_120_bars = bars[max(0, len(bars) - 121) : -1]
    high_120 = max((b["high"] for b in prior_120_bars), default=None) if len(prior_120_bars) >= 40 else None
    is_breakout_120 = bool(high_120 and c >= high_120 * 0.99)
    is_red_k = bool(last["close"] >= last["open"])
    above_ma47_now = bool(ma47 is not None and c >= ma47)
    is_overheat_strong = bool((gate_matrix_ok or total_score >= 70) and (not gate_overheat_ok))

    trig_ep = bool(
        is_overheat_strong
        and above_ma47_now
        and gate_margin_ok
        and (rvol20 is not None and rvol20 >= 3.5)
        and is_red_k
        and is_breakout_120
    )
    trig_mom = bool(
        is_overheat_strong
        and above_ma47_now
        and gate_margin_ok
        and overheat_streak >= 3
        and (ret_20d is not None and 18.0 <= ret_20d <= 45.0)
        and (rvol20 is not None and 1.0 <= rvol20 <= 3.5)
        and ((chg_1d_pct if chg_1d_pct is not None else 0.0) > -2.0)
    )
    chase_triggers = []
    if trig_ep:
        chase_triggers.append("🏆 機構爆量創半年高（量比≥3.5×＋紅K＋120日新高）")
    if trig_mom:
        chase_triggers.append(f"🔥 主升段連站高檔（連 {overheat_streak} 日過熱＋20日漲 {ret_20d:+.1f}%）")

    if not is_overheat_strong:
        chase_signal = {
            "is_overheat": False,
            "status": "na",
            "tone": "muted",
            "badge": "",
            "trigger": "",
            "detail": "",
            "overheat_streak": overheat_streak,
            "breakout_120": is_breakout_120,
        }
    elif chase_triggers and gate_market_ok:
        trig_short = "機構爆量創半年高" if trig_ep else f"主升段連站{overheat_streak}日"
        chase_signal = {
            "is_overheat": True,
            "status": "allow_half",
            "tone": "info",
            "badge": f"🚀 可輕倉追高（{trig_short}・建議半倉）",
            "trigger": " ＋ ".join(chase_triggers),
            "detail": (
                f"符合 26 年實證順勢追高標準（台股 PF 1.98–2.04／美股 PF 1.73–2.13）且大盤站穩季線順風。"
                f"因追高撞 -8% 停損機率較高，建議僅用「平時一半倉位」切入，嚴守 -8% 硬停損（{hard_stop_8pct}）並抱到破 MA47（{ma47_r}）！"
            ),
            "overheat_streak": overheat_streak,
            "breakout_120": is_breakout_120,
        }
    elif chase_triggers and not gate_market_ok:
        trig_short = "機構爆量創半年高" if trig_ep else f"主升段連站{overheat_streak}日"
        chase_signal = {
            "is_overheat": True,
            "status": "locked_bear",
            "tone": "warn",
            "badge": f"🔒 達追高型態（{trig_short}｜大盤逆風鎖定）",
            "trigger": " ＋ ".join(chase_triggers),
            "detail": (
                f"個股本身已達 26 年追高型態，但目前大盤仍在 MA60 季線下方（26 年空頭期追高 PF 大幅下滑），"
                f"依紀律鎖定禁追，等待大盤站回季線或個股拉回月線（{ma20_r}）再進場！"
            ),
            "overheat_streak": overheat_streak,
            "breakout_120": is_breakout_120,
        }
    else:
        no_reasons = []
        if not gate_margin_ok:
            no_reasons.append("融資維持率警戒")
        elif overheat_streak <= 2 and not trig_ep:
            no_reasons.append(f"僅剛破 2 ATR 第 {max(1, overheat_streak)} 天且非 3.5× 爆量創高（隔日易回測洗盤）")
        elif ret_20d is not None and ret_20d > 45.0:
            no_reasons.append(f"20 日已暴漲 {ret_20d:+.1f}%（末段波動過大）")
        elif ret_20d is not None and ret_20d < 18.0:
            no_reasons.append(f"20 日漲幅僅 {ret_20d:+.1f}%（未達主升段加速門檻 18%）")
        else:
            no_reasons.append("量價未達爆量創高或主升段續強門檻")
        chase_signal = {
            "is_overheat": True,
            "status": "no_chase",
            "tone": "muted",
            "badge": "🟠 純續抱勿追",
            "trigger": "",
            "detail": f"未符合 26 年順勢追高條件（{'、'.join(no_reasons)}），空手請等拉回靠攏月線（{ma20_r}，≤ 1.5 ATR）再布局。",
            "overheat_streak": overheat_streak,
            "breakout_120": is_breakout_120,
        }

    # 7a-2. 🔥 23.5 年跨市場實證「肯特納通道 KC(20, 1.5) 上軌點火指標」
    # 2003–2026 最長週期對決 0050（含息 13.51%）實證：
    # - 台股 567 檔全市場：單筆淨期望 +4.43% → +8.33%、勝率 32.5% → 39.5%、年化 24.20% → 38.13%（CP值 1.042）
    # - 台股 25 檔大型權值：單筆淨期望 +2.69% → +4.15%、勝率 34.3% → 36.9%、年化 14.87% → 15.98%
    # - 美股 530+ 檔樣本外：勝率 33.5% → 39.5%、單筆期望幾近翻倍（三世代全勝現行）
    kc_avail = bool(kc20.get("available"))
    kc_up15 = kc20.get("upper_15")
    kc_lo15 = kc20.get("lower_15")
    kc_mid = kc20.get("mid")
    kc_above15 = bool(kc20.get("above_15"))
    kc_gap_pct = kc20.get("gap_to_15_pct")
    kc_sweet_zone = bool(
        kc_avail
        and kc_above15
        and (dist_ma20_atr is not None and dist_ma20_atr <= 2.6)
    )
    kc_core_strong = bool(gate_matrix_ok and total_score >= 70 and gate_margin_ok and above_ma47_now)
    if not kc_avail:
        kc_signal = {
            "available": False,
            "ignited": False,
            "status": "na",
            "tone": "muted",
            "badge": "",
            "mid": None,
            "upper_15": None,
            "lower_15": None,
            "dist_atr": None,
            "gap_to_15_pct": None,
            "detail": "",
        }
    elif kc_core_strong and kc_sweet_zone and gate_market_ok:
        kc_signal = {
            "available": True,
            "ignited": True,
            "status": "ignited",
            "tone": "ok",
            "badge": "🔥 KC1.5黃金點火",
            "mid": kc_mid,
            "upper_15": kc_up15,
            "lower_15": kc_lo15,
            "dist_atr": kc20.get("dist_atr"),
            "gap_to_15_pct": kc_gap_pct,
            "detail": (
                f"收盤已實體站上肯特納上軌 KC(20, 1.5)＝{kc_up15}（超出 {kc_gap_pct:+.1f}%）且距月線 +{dist_ma20_atr:.2f} ATR（≤ 2.6 ATR 黃金甜點區），"
                f"有效濾掉黏月線假突破！23.5 年實證台股全市場年化 38.1%（單筆 +8.3%／勝率 39.5%）、大型權值 16.0%，全面超越 0050（13.5%）。"
            ),
        }
    elif kc_core_strong and kc_sweet_zone and not gate_market_ok:
        kc_signal = {
            "available": True,
            "ignited": True,
            "status": "ignited_bear",
            "tone": "warn",
            "badge": "⚡ KC1.5點火(逆風)",
            "mid": kc_mid,
            "upper_15": kc_up15,
            "lower_15": kc_lo15,
            "dist_atr": kc20.get("dist_atr"),
            "gap_to_15_pct": kc_gap_pct,
            "detail": (
                f"個股本身已突破肯特納上軌 KC(20, 1.5)＝{kc_up15}（+{dist_ma20_atr:.2f} ATR 甜點區），屬逆勢表態最強領頭羊；"
                f"唯大盤仍在 MA60 季線下，若進場請嚴控黃燈輕倉（3～5 成）並加守連 2 日破 MA20（{ma20_r}）保護！"
            ),
        }
    elif kc_above15 and dist_ma20_atr is not None and dist_ma20_atr > 2.6:
        kc_signal = {
            "available": True,
            "ignited": False,
            "status": "extended",
            "tone": "warn",
            "badge": "🟠 已過KC1.5偏遠",
            "mid": kc_mid,
            "upper_15": kc_up15,
            "lower_15": kc_lo15,
            "dist_atr": kc20.get("dist_atr"),
            "gap_to_15_pct": kc_gap_pct,
            "detail": (
                f"雖已突破 KC(20, 1.5) 上軌（{kc_up15}），但距月線已達 +{dist_ma20_atr:.2f} ATR（> 2.6 ATR 甜點區上限），"
                f"請改依上方「🚀 追高指標」判斷，或等回測靠攏上軌／月線再介入。"
            ),
        }
    else:
        need_pct = round((kc_up15 - c) / c * 100.0, 1) if (kc_up15 and c > 0) else None
        need_txt = f"（還差 +{need_pct:.1f}%）" if (need_pct is not None and need_pct > 0) else ""
        kc_signal = {
            "available": True,
            "ignited": False,
            "status": "warming",
            "tone": "muted",
            "badge": "⏳ 待破KC1.5點火",
            "mid": kc_mid,
            "upper_15": kc_up15,
            "lower_15": kc_lo15,
            "dist_atr": kc20.get("dist_atr"),
            "gap_to_15_pct": kc_gap_pct,
            "detail": (
                f"尚未突破肯特納點火門檻 KC(20, 1.5) 上軌 {kc_up15}{need_txt}。"
                f"可先納入觀察清單，待收盤帶量站上 {kc_up15} 確認主力點火後勝率與期望值更高！"
            ),
        }

    # 7b. 🚦 3 秒超直覺「買進／賣出燈號與進出參考卡」（對應 26 年回測模式 A / B）
    if total_score >= 85:
        score_band = "85–100 分（極強易過熱區）"
    elif total_score >= 70:
        score_band = "70–84 分（黃金主力進場區）"
    elif total_score >= 55:
        score_band = "55–69 分（暖身觀察／輕倉試單區）"
    elif total_score >= 35:
        score_band = "35–54 分（整理修復區）"
    else:
        score_band = "0–34 分（弱勢警戒區）"

    # 判定買進／賣出主燈號
    if gate_market_ok and gate_matrix_ok and total_score >= 70 and gate_overheat_ok and gate_margin_ok:
        trade_signal = {
            "lamp": "buy",
            "emoji": "🟢",
            "tone": "ok",
            "label": "買進燈號｜主力波段進場",
            "score_band": score_band,
            "headline": f"符合 26 年高期望買進條件（{total_score} 分・A 格・四濾網全過）",
            "if_flat": (
                f"【可買進】先建立 5 成基本倉（依下方計算機控制單筆風險 1.5%），"
                f"若收盤續穩可補至 100% 目標部位。切忌固定 5 天賣出，讓利潤走波段！"
            ),
            "if_holding": (
                f"【安心續抱】波段模式守 MA47（{ma47_r}），中短線模式守連 2 日收破 MA20（{ma20_r}），"
                f"絕不超過 -8% 硬停損（{hard_stop_8pct}）。"
            ),
        }
    elif (gate_matrix_ok or total_score >= 70) and (not gate_overheat_ok):
        if chase_signal["status"] == "allow_half":
            flat_txt = (
                f"【🚀 可輕倉追高（建議半倉）】符合 26 年實證「{chase_signal['trigger']}」（台美 PF 2.0+），"
                f"且大盤順風！可用平時一半倉位順勢切入，嚴守 -8% 停損（{hard_stop_8pct}）並一樣抱到破 MA47（{ma47_r}），切忌改守過緊的 10 日線！"
            )
            ov_lbl = "過熱續抱・🚀 達順勢輕倉追高條件"
            ov_hl = f"強勢過熱（+{dist_ma20_atr:.2f} ATR）但符合 26 年追高突破標準（建議半倉）"
        else:
            flat_txt = (
                f"【暫勿追高】{chase_signal['detail']}"
            )
            ov_lbl = "持股續抱・空手勿追（過熱警示）"
            ov_hl = f"強勢但短線乖離過大（距月線 +{dist_ma20_atr:.2f} ATR > 2.0 ATR）"
        trade_signal = {
            "lamp": "hold_no_chase",
            "emoji": "🟠",
            "tone": "warn",
            "label": ov_lbl,
            "score_band": score_band,
            "headline": ov_hl,
            "if_flat": flat_txt,
            "if_holding": (
                f"【續抱／翻倍分批鎖利】未翻倍前安心守 MA47（{ma47_r}）；"
                f"若帳上已暴賺翻倍（≥+100%），一旦連 2 日收破 MA20（{ma20_r}）先賣一半鎖利，另一半續守 MA47！"
            ),
        }
    elif (
        below_ma20_days >= 2
        or k_candle["color"] == "black"
        or (below_ma47 and total_score < 45)
        or (not gate_margin_ok)
        or (not gate_market_ok and total_score < 55)
    ):
        sell_reasons = []
        if not gate_market_ok:
            sell_reasons.append("大盤在 MA60 季線下")
        if below_ma20_days >= 2:
            sell_reasons.append("已連續 2 日收破 MA20")
        if below_ma47:
            sell_reasons.append("價格位於 MA47 下方")
        if k_candle["color"] == "black":
            sell_reasons.append("出現破線轉弱警示（破月線／破底或帶量長黑）")
        if not gate_margin_ok:
            sell_reasons.append(f"融資{margin_chip['badge']}")
        trade_signal = {
            "lamp": "sell_alert",
            "emoji": "🔴",
            "tone": "danger",
            "label": "賣出／減碼警戒燈（嚴禁買進）",
            "score_band": score_band,
            "headline": f"觸發防守警訊：{'、'.join(sell_reasons[:3])}",
            "if_flat": (
                "【嚴禁買進／嚴禁抄底】勝率與期望值處於劣勢，請保留現金等待大盤站回季線與個股重新站穩月線。"
            ),
            "if_holding": (
                f"【建議減碼或出場】若中短線操作已觸發連 2 日破 MA20（{ma20_r}）或破線破底，請依紀律執行停損／獲利了結；"
                f"波段單最晚於收破 MA47（{ma47_r}）或 -8%（{hard_stop_8pct}）全數撤退，絕不凹單！"
            ),
        }
    elif gate_market_ok and gate_overheat_ok and gate_margin_ok and matrix["code"] in ("A", "C", "DIV-OK") and total_score >= 55:
        trade_signal = {
            "lamp": "trial",
            "emoji": "🔵",
            "tone": "info",
            "label": "輕倉試單燈（2～3 成觀察倉）",
            "score_band": score_band,
            "headline": f"大盤順風且結構初確認（{total_score} 分・{matrix['title']}），尚未達 70 分滿格",
            "if_flat": (
                f"【可小額試單】僅建議先用 2～3 成資金試單，待分數站上 70 分且升級 A 格綠燈再加碼；"
                f"若只想做最穩策略，可等亮 🟢 綠燈再出手。"
            ),
            "if_holding": (
                f"【小倉續抱】嚴守月線 MA20（{ma20_r}）或 -6% 停損，不破則等升級綠燈擴大獲利。"
            ),
        }
    else:
        trade_signal = {
            "lamp": "wait",
            "emoji": "⚪",
            "tone": "muted",
            "label": "空手觀望燈（條件未齊）",
            "score_band": score_band,
            "headline": f"目前 {total_score} 分・{matrix['title']}（{'大盤季線下逆風鎖定' if not gate_market_ok else '等待結構確認與分數達標'}）",
            "if_flat": (
                f"【空手觀望】先列入觀察名單，待四道濾網全過（大盤 > MA60、A 格、≥70 分、≤2 ATR）亮起 🟢 綠燈再買進。"
            ),
            "if_holding": (
                f"【收緊防守】若已有持股，反彈不過月線（{ma20_r}）或 POC（{vp['poc'] if vp.get('available') else '--'}）可逢高減碼，"
                f"並嚴守連 2 日破 MA20 或 -8% 底線。"
            ),
        }

    # 7c. 計算強勢訊號已過幾個交易日與期間累積漲幅（評估搶進風險高低）
    signal_age = _calc_signal_age(
        bars=bars,
        twii_bars=bench["twii"]["bars"],
        twoii_bars=bench["twoii"]["bars"],
        current_score=total_score,
        current_matrix_code=matrix["code"],
    )

    golden_filters = {
        "overall": golden_overall,
        "gates": [
            {
                "key": "market_ma60",
                "name": "1. 大盤季線否決鎖",
                "passed": gate_market_ok,
                "badge": "順風通過" if gate_market_ok else "逆風鎖定",
                "detail": (
                    f"{b1_name} {twii_m['close']:,.0f} vs MA60 {twii_m['ma60']:,.0f} ({twii_m['dist_ma60']:+.1f}%)"
                    if (twii_m.get("close") and twii_m.get("ma60"))
                    else f"{b1_name} MA60 資料計算中"
                ),
            },
            {
                "key": "overheat_atr",
                "name": "2. 不追高濾網 (≤2 ATR)",
                "passed": gate_overheat_ok,
                "badge": "乖離健康" if gate_overheat_ok else "過熱警戒",
                "detail": (
                    f"距 MA20 {dist_ma20_atr:+.2f} ATR（門檻 ≤ +2.00 ATR）"
                    if dist_ma20_atr is not None
                    else "ATR 乖離計算中"
                ),
            },
            {
                "key": "matrix_a",
                "name": "3. MSBK A 格＋≥70分",
                "passed": gate_matrix_ok and total_score >= 70,
                "badge": "主力達標" if (gate_matrix_ok and total_score >= 70) else f"{matrix['code']} · {total_score}分",
                "detail": f"目前「{matrix['title']}」（評分 {total_score}/100，門檻 A 格且 ≥70 分）",
            },
            {
                "key": "margin_chip",
                "name": "4. 融資籌碼排雷燈",
                "passed": gate_margin_ok,
                "badge": margin_chip["badge"],
                "detail": margin_chip["headline"],
            },
        ],
        "exit_modes": {
            "wave": {
                "name": "波段防洗盤出場（26 年 100萬→2,333萬｜PF 1.87）",
                "rule": (
                    f"波段續抱守 MA47 生命線（{ma47_r}），並以 -8%（{hard_stop_8pct}）為最大硬停損底線。"
                    if (ma47_r and ma47_r < c)
                    else f"目前股價尚在 MA47 波段線（{ma47_r if ma47_r else '--'}）下方，尚未進入波段多頭；若試單須嚴守 -8% 硬停損底線（{hard_stop_8pct}）。"
                ),
                "suggested_stop": wave_stop_price,
                "suggested_label": wave_stop_label,
            },
            "swing": {
                "name": "中短線防洗盤出場（26 年 100萬→3,280萬｜年化 14.1%）",
                "rule": f"改採「連續 2 日收盤跌破 MA20（{ma20_r if ma20_r else '--'}）」再出場，過濾單日假跌破洗盤（目前已連破 {below_ma20_days} 日），硬停損 -8%（{hard_stop_8pct}）。",
                "below_ma20_days": below_ma20_days,
            },
        },
    }

    # 8. 反證防守點與操作風控指引（整合 26 年防洗盤波段防守位）
    support_candidates = []
    if ma47 and ma47 < c:
        support_candidates.append(("MA47 波段線", round(ma47, 2)))
    if ma20 and ma20 < c:
        support_candidates.append(("月線 MA20 (連破2日)", round(ma20, 2)))
    support_candidates.append(("-8% 硬停損底線", hard_stop_8pct))
    if struct["box_low"] < c:
        support_candidates.append(("近 20 日箱底", struct["box_low"]))
    if vp.get("available") and vp["poc"] < c:
        support_candidates.append(("POC 量峰", vp["poc"]))
    if vp.get("available") and vp["val"] < c:
        support_candidates.append(("VAL 價值區下緣", vp["val"]))
    if atr_val:
        support_candidates.append(("1.5×ATR 動態防守", round(c - 1.5 * atr_val, 2)))

    # 優先採 26 年實測波段防守（MA47 或 -8% 底線，取合理距離 3% ~ 10% 內者）
    if ma47 and 0.025 <= (c - ma47) / c <= 0.11:
        stop_label, stop_price = "MA47 波段生命線", round(ma47, 2)
    else:
        reasonable_stops = [x for x in support_candidates if 0.03 <= (c - x[1]) / c <= 0.12]
        if reasonable_stops:
            reasonable_stops.sort(key=lambda x: abs((c - x[1]) / c - 0.075))
            stop_label, stop_price = reasonable_stops[0]
        else:
            stop_label, stop_price = "-8% 硬停損底線", hard_stop_8pct

    stop_dist_pct = round((c - stop_price) / c * 100.0, 2) if c > 0 else 8.0

    # 上方壓力觀察位
    resist_candidates = []
    if ma20 and ma20 > c:
        resist_candidates.append(("月線 MA20", round(ma20, 2)))
    if vp.get("available") and vp["poc"] > c:
        resist_candidates.append(("POC 量峰", vp["poc"]))
    if struct["box_high"] > c:
        resist_candidates.append(("箱型上緣", struct["box_high"]))
    if vp.get("available") and vp["vah"] > c:
        resist_candidates.append(("VAH 上緣", vp["vah"]))
    if struct["high_60"] > c:
        resist_candidates.append(("60 日前高", struct["high_60"]))
    resist_candidates.sort(key=lambda x: x[1])

    # 綜合一句話讀圖 & 反證句
    one_liner_parts = []
    if rs_20_state == "beat_both":
        one_liner_parts.append("20 日跑贏加權與櫃買")
    elif rs_20_state == "lag_both":
        one_liner_parts.append("20 日仍落後兩市")
    else:
        one_liner_parts.append("20 日對兩市分歧")

    if ma20 and c >= ma20:
        one_liner_parts.append(f"股價站上月線 ({dist_ma20_pct:+.1f}%)")
    elif dist_ma20_pct is not None:
        one_liner_parts.append(f"仍在月線下 ({dist_ma20_pct:+.1f}%)")

    if vp.get("available"):
        one_liner_parts.append(f"位於 POC {vp['side_label']} ({vp['dist_poc_pct']:+.1f}%)")

    one_liner_parts.append(f"量能{vol_state}（{rvol20:.2f}×），OBV {obv['label']}" if rvol20 is not None else f"OBV {obv['label']}")

    invalidation_rule = (
        f"目前屬「{matrix['title']}」；"
        + (
            f"防洗盤出場建議：中短線以連 2 日收破 MA20（{ma20_r}）為撤退訊號，波段抱單則守 {stop_label}（{stop_price}），絕不超過 -8% 硬停損（{hard_stop_8pct}）。"
            if price_and_vol_confirmed
            else (
                f"若後續日線放量收盤站上 {resist_candidates[0][0]}（{resist_candidates[0][1]}）且回測守住，才改判已確認。"
                if resist_candidates
                else "等待結構與量價同步確認後再行改判。"
            )
        )
    )

    # 9. 整理近 1 年圖表 K 線（最多 250 日，附帶每日 MA20 / MA47 / MA120，供前端自由切換 1M/3M/6M/1Y）
    vol_div = float(info.get("vol_div", 1000.0))
    chart_all = []
    start_idx = max(0, len(bars) - 250)
    for i in range(start_idx, len(bars)):
        b = bars[i]
        m20_i = _sma(closes[: i + 1], 20)
        m47_i = _sma(closes[: i + 1], 47)
        m120_i = _sma(closes[: i + 1], 120)
        chart_all.append({
            "d": b["date"],
            "o": round(b["open"], 2),
            "h": round(b["high"], 2),
            "l": round(b["low"], 2),
            "c": round(b["close"], 2),
            "v": round(b["volume"] / vol_div, 1),
            "ma20": round(m20_i, 2) if m20_i else None,
            "ma47": round(m47_i, 2) if m47_i else None,
            "ma120": round(m120_i, 2) if m120_i else None,
        })
    chart_bars = chart_all[-60:]

    # 總分等級顏色
    if total_score >= 75:
        score_grade = {"label": "強勢多方", "tone": "bull"}
    elif total_score >= 55:
        score_grade = {"label": "偏多觀察", "tone": "info"}
    elif total_score >= 35:
        score_grade = {"label": "中性震盪", "tone": "warn"}
    else:
        score_grade = {"label": "弱勢警戒", "tone": "danger"}

    # 補算即時動態本益比與預估 Forward EPS
    if isinstance(fundamental, dict) and fundamental.get("available"):
        fundamental = dict(fundamental)
        t_eps = fundamental.get("ttm_eps")
        if t_eps and t_eps > 0 and not fundamental.get("pe_from_sa"):
            fundamental["pe"] = round(c / t_eps, 1)
        f_pe = fundamental.get("forward_pe")
        if f_pe and f_pe > 0 and not fundamental.get("forward_eps"):
            fundamental["forward_eps"] = round(c / f_pe, 2)

    # 同步計算三軌策略（策略二 TV 原版 V8.1＋Signal Candles、策略三 26.5 年冠軍 H1_Blend50）與公司營業項目
    tri_data = None
    profile_data = {"industry": "", "business": "", "source": ""}
    score_history: List[Dict[str, Any]] = []
    try:
        import tri_engine as _te
        tri_data = _te.compute_s2_s3_from_bars(
            bars=bars,
            s1_score=total_score,
            b1_bull=bool(twii_ok),
            b2_bull=bool(twoii_ok),
            mkt_ma60_ok=bool(gate_market_ok),
            rs20_state=rs_20_state,
            vp_zone_code=vp.get("zone_code") or "",
            dist_ma20_atr=dist_ma20_atr,
            kc15_ignited=bool(kc_signal.get("ignited")),
        )
        if not skip_mis:
            score_history = _calc_score_history(
                bars=bars,
                twii_bars=bench["twii"]["bars"],
                twoii_bars=bench["twoii"]["bars"],
                max_days=1260,
            )
            prof_raw = _te.fetch_company_profile({
                "symbol": info["symbol"],
                "region": region,
                "code": code,
            })
            profile_data = {
                "industry": prof_raw.get("industry") or "",
                "business": prof_raw.get("business") or "",
                "source": prof_raw.get("source") or "",
            }
            if info["name"] == code and prof_raw.get("company_name"):
                info["name"] = prof_raw["company_name"]
    except Exception:
        pass

    payload = {
        "ok": True,
        "cached": False,
        "generated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
        "profile": profile_data,
        "tri": tri_data,
        "stock": {
            "region": region,
            "currency": info.get("currency", "TWD"),
            "unit_shares": info.get("unit_shares", 1000),
            "unit_label": info.get("unit_label", "張(1000股)"),
            "vol_unit": info.get("vol_unit", "張"),
            "code": code,
            "name": info["name"],
            "symbol": info["symbol"],
            "exchange": info["exchange"],
            "tw_market": info["tw_market"],
            "date": last["date"],
            "is_live": is_live_merged,
            "live_time": live_q.get("time", "") if live_q else "",
            "close": round(c, 2),
            "prev_close": round(prev_c, 2),
            "open": round(last["open"], 2),
            "high": round(last["high"], 2),
            "low": round(last["low"], 2),
            "change": chg_1d,
            "change_pct": chg_1d_pct,
            "volume_lots": round(last["volume"] / float(info.get("vol_div", 1000.0)), 1),
        },
        "score": {
            "total": total_score,
            "grade": score_grade,
            "pillars": pillars,
        },
        "matrix": matrix,
        "trade_signal": trade_signal,
        "chase_signal": chase_signal,
        "kc_signal": kc_signal,
        "signal_age": signal_age,
        "golden_filters": golden_filters,
        "margin_chip": margin_chip,
        "fundamental": fundamental,
        "k_candle": k_candle,
        "one_liner": "；".join(one_liner_parts) + "。",
        "invalidation_rule": invalidation_rule,
        "date_aligned": date_aligned,
        "date_status": date_status,
        "market_table": {
            "bench1_name": b1_name,
            "bench2_name": b2_name,
            "twii": twii_m,
            "twoii": twoii_m,
            "stock": {
                "date": last["date"],
                "ret_5d": round(ret_5d, 2) if ret_5d is not None else None,
                "ret_20d": round(ret_20d, 2) if ret_20d is not None else None,
                "ret_60d": round(ret_60d, 2) if ret_60d is not None else None,
                "dist_ma20": dist_ma20_pct,
                "dist_ma120": dist_ma120_pct,
            },
            "rs": {
                "mkt_5d_diff": mkt_5d_diff,
                "mkt_20d_diff": mkt_20d_diff,
                "vs_twii_5d": rs_5d_twii,
                "vs_twii_20d": rs_20d_twii,
                "vs_twoii_5d": rs_5d_twoii,
                "vs_twoii_20d": rs_20d_twoii,
                "state_20d": rs_20_state,
            },
        },
        "indicators": {
            "ma5": round(ma5, 2) if ma5 else None,
            "ma10": round(ma10, 2) if ma10 else None,
            "ma20": round(ma20, 2) if ma20 else None,
            "ma47": round(ma47, 2) if ma47 else None,
            "ma60": round(ma60, 2) if ma60 else None,
            "ma120": round(ma120, 2) if ma120 else None,
            "rvol20": rvol20,
            "rvol47": rvol47,
            "vol_state": vol_state,
            "vol_anomaly": vol_anomaly,
            "atr": atr_val,
            "atr_pct": atr_adx["atr_pct"],
            "dist_ma20_atr": dist_ma20_atr,
            "kc_mid": kc_mid,
            "kc_upper_15": kc_up15,
            "kc_lower_15": kc_lo15,
            "kc_dist_atr": kc20.get("dist_atr"),
            "adx": adx_v,
            "adx_label": adx_label,
            "plus_di": atr_adx["plus_di"],
            "minus_di": atr_adx["minus_di"],
            "gap_pct": gap_pct,
            "dist_60_high_pct": struct["dist_60_high_pct"],
            "obv": obv,
            "vp120": vp,
            "structure": struct,
        },
        "risk": {
            "stop_label": stop_label,
            "stop_price": stop_price,
            "stop_dist_pct": stop_dist_pct,
            "supports": [{"label": k, "price": v} for k, v in support_candidates[:6]],
            "resistances": [{"label": k, "price": v} for k, v in resist_candidates[:4]],
        },
        "chart_60d": chart_bars,
        "chart_1y": chart_all,
        "score_history": score_history,
    }

    _STOCK_CACHE[cache_key] = {"ts": now, "payload": payload}
    return payload


if __name__ == "__main__":
    import sys
    test_code = sys.argv[1] if len(sys.argv) > 1 else "3081"
    res = analyze_tw_stock(test_code, force=True)
    print(json.dumps({
        "ok": res.get("ok"),
        "stock": res.get("stock"),
        "score": res.get("score"),
        "matrix": res.get("matrix"),
        "k_candle": res.get("k_candle"),
        "one_liner": res.get("one_liner"),
        "invalidation_rule": res.get("invalidation_rule"),
        "date_status": res.get("date_status"),
        "risk": res.get("risk"),
    }, ensure_ascii=False, indent=2))
