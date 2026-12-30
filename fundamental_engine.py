#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 基本面體檢與估價引擎 (TW FinMind MOPS / US SEC EDGAR / JP Fallback)
========================================================================
依據台股 10 年（MOPS）與美股 16 年（SEC 10-Q/10-K）實證回測結論：
- 毛利率持平或上升（YoY ≥ 0）與營益率改善，是唯一跨市場穩定拉升單筆期望、勝率與 PF 的基本面黃金因子；
- 本益比（PE）不宜設成死板買進門檻（會砍掉成長飆股），而應作為合理估價與長抱／波段定位參考。
"""

import concurrent.futures
import datetime
import http.cookiejar
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

SSL_CTX = ssl._create_unverified_context()
SEC_UA = "AntigravityQuantResearch research@antigravity.local"
WEB_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"

_FUND_MEM_CACHE: Dict[str, Dict[str, Any]] = {}
_FUND_TTL_SEC = 6 * 3600  # 財報為季／月更新，記憶體快取 6 小時
_SEC_CIK_CACHE: Dict[str, Any] = {"ts": 0.0, "map": {}}


def _http_json(url: str, ua: str = WEB_UA, timeout: int = 8) -> Optional[Any]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": ua})
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _get_sec_cik_map() -> Dict[str, str]:
    now = time.time()
    if _SEC_CIK_CACHE["map"] and (now - _SEC_CIK_CACHE["ts"]) < 24 * 3600:
        return _SEC_CIK_CACHE["map"]
    raw = _http_json("https://www.sec.gov/files/company_tickers.json", ua=SEC_UA, timeout=10)
    out: Dict[str, str] = {}
    if isinstance(raw, dict):
        for v in raw.values():
            t = str(v.get("ticker", "")).upper().replace(".", "-")
            cik = str(v.get("cik_str", "")).zfill(10)
            if t and cik:
                out[t] = cik
    if out:
        _SEC_CIK_CACHE["ts"] = now
        _SEC_CIK_CACHE["map"] = out
    return _SEC_CIK_CACHE["map"]


def _grade_fundamental(
    gm: Optional[float],
    gm_yoy_diff: Optional[float],
    om: Optional[float],
    om_yoy_diff: Optional[float],
    rev_yoy: Optional[float],
    month_rev_yoy: Optional[float],
    ttm_eps: Optional[float],
) -> Dict[str, str]:
    """依台股 10 年／美股 16 年實證權重，給出白話基本面體檢燈號。"""
    gm_ok = gm_yoy_diff is not None and gm_yoy_diff >= -0.1
    om_ok = (om is not None and om > 0) and (om_yoy_diff is not None and om_yoy_diff >= -0.1)
    rev_best = month_rev_yoy if month_rev_yoy is not None else rev_yoy
    rev_ok = rev_best is not None and rev_best > 0
    has_profit = ttm_eps is not None and ttm_eps > 0

    if gm_ok and om_ok and rev_ok:
        return {
            "tone": "ok",
            "badge": "🟢 毛利＋獲利＋業績全升",
            "summary": "符合 10–16 年實證最加分條件（毛利率與營益率同步改善且營收成長），適合安心抱大波段或核心配置。",
        }
    if gm_ok and (om_ok or rev_ok):
        return {
            "tone": "ok",
            "badge": "🟢 毛利率改善（實證加分）",
            "summary": "毛利率持平或上升，搭配獲利／業績正向，具基本面撐腰，可按 MSBK 紀律抱波段。",
        }
    if has_profit and rev_ok and not gm_ok and gm_yoy_diff is not None:
        return {
            "tone": "warn",
            "badge": "🟡 業績成長但毛利微降",
            "summary": "營收維持成長且有獲利，但單季毛利率較去年同期下滑，須留意是否殺價競爭或產品組合變化。",
        }
    if (gm is not None and gm < 0) or (om is not None and om < 0):
        return {
            "tone": "danger",
            "badge": "⚠️ 本業虧損（負毛利／負營益）",
            "summary": "本業毛利率或營業利益率為負，代表主業仍在燒錢（即使業外撐正 EPS 也須提防題材退潮），建議跳過或嚴守短打紀律。",
        }
    if ttm_eps is not None and ttm_eps <= 0:
        return {
            "tone": "danger",
            "badge": "⚠️ 近4季仍虧損（純題材留意）",
            "summary": "基本面尚未轉盈；若毛利率未顯著反轉，建議嚴格當波段短打、絕不盲目長抱凹單。",
        }
    if gm_yoy_diff is not None and gm_yoy_diff < -1.5 and (om_yoy_diff is not None and om_yoy_diff < -1.5):
        return {
            "tone": "warn",
            "badge": "🟠 毛利／營益雙降警戒",
            "summary": "獲利能力較去年同期下滑，操作宜縮小部位並嚴守 MA47／-8% 出場紀律。",
        }
    return {
        "tone": "info",
        "badge": "🔵 基本面中性觀察",
        "summary": "財報表現平穩，可結合法說會產能展望與下方合理估價計算機評估目標空間。",
    }


def _fmt_q_label(iso_date: str) -> str:
    """將 2026-09-30 轉成易讀季別 26Q3。"""
    try:
        y = int(iso_date[:4]) % 100
        m = int(iso_date[5:7])
        q = (m - 1) // 3 + 1
        return f"{y:02d}Q{q}"
    except Exception:
        return iso_date


def _calc_streak(vals: List[Optional[float]], tol: float = 0.0, strictly_pos: bool = False) -> int:
    """從最新一筆往回數，連續幾期呈現「>= 前一期 - tol」（或若 strictly_pos 則 > 0）。"""
    if strictly_pos:
        cnt = 0
        for v in reversed(vals):
            if v is not None and v > tol:
                cnt += 1
            else:
                break
        return cnt
    cnt = 0
    for i in range(len(vals) - 1, 0, -1):
        cur, prev = vals[i], vals[i - 1]
        if cur is not None and prev is not None and cur >= prev - tol:
            cnt += 1
        else:
            break
    return cnt


def _fetch_tw_fund(code: str, close_price: Optional[float]) -> Dict[str, Any]:
    start_q = (datetime.date.today() - datetime.timedelta(days=820)).isoformat()
    start_m = (datetime.date.today() - datetime.timedelta(days=560)).isoformat()

    q_raw = _http_json(
        f"https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockFinancialStatements&data_id={code}&start_date={start_q}",
        timeout=8,
    )
    m_raw = _http_json(
        f"https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockMonthRevenue&data_id={code}&start_date={start_m}",
        timeout=7,
    )

    q_rows = (q_raw or {}).get("data") or []
    m_rows = (m_raw or {}).get("data") or []
    if not q_rows and not m_rows:
        return {"available": False, "source": "MOPS / FinMind", "note": "暫無公開季報資料（如 ETF 或新掛牌標的）"}

    by_q: Dict[str, Dict[str, float]] = {}
    for r in q_rows:
        dt, tp, val = r.get("date"), r.get("type"), r.get("value")
        if dt and tp in ("Revenue", "GrossProfit", "OperatingIncome", "EPS") and val is not None:
            by_q.setdefault(dt, {})[tp] = float(val)

    q_dates = sorted(by_q.keys())
    latest_q = q_dates[-1] if q_dates else None
    cur = by_q.get(latest_q, {}) if latest_q else {}
    prev_q_d = q_dates[-2] if len(q_dates) >= 2 else None
    prev_q = by_q.get(prev_q_d, {}) if prev_q_d else None

    def _q_metrics(qd: str) -> Dict[str, Any]:
        row = by_q[qd]
        rv, gp_v, op_v, ep_v = row.get("Revenue"), row.get("GrossProfit"), row.get("OperatingIncome"), row.get("EPS")
        gm_v = round(gp_v / rv * 100.0, 2) if (gp_v is not None and rv and rv > 0) else None
        om_v = round(op_v / rv * 100.0, 2) if (op_v is not None and rv and rv > 0) else None
        return {"d": qd, "q": _fmt_q_label(qd), "rev": rv, "gm": gm_v, "om": om_v, "eps": round(ep_v, 2) if ep_v is not None else None}

    q_series = [_q_metrics(qd) for qd in q_dates]

    # 去年同期季報
    prev_y = None
    if latest_q:
        d_cur = datetime.date.fromisoformat(latest_q)
        for qd in reversed(q_dates[:-1]):
            if 330 <= (d_cur - datetime.date.fromisoformat(qd)).days <= 400:
                prev_y = by_q[qd]
                break

    ttm_eps = None
    if len(q_dates) >= 4:
        e4 = [by_q[qd].get("EPS") for qd in q_dates[-4:]]
        if all(v is not None for v in e4):
            ttm_eps = round(sum(e4), 2)

    rev = cur.get("Revenue")
    gp = cur.get("GrossProfit")
    op = cur.get("OperatingIncome")
    gm = round(gp / rev * 100.0, 2) if (gp is not None and rev and rev > 0) else None
    om = round(op / rev * 100.0, 2) if (op is not None and rev and rev > 0) else None

    # 較去年同期 (YoY)
    rev_yoy, gm_diff, om_diff = None, None, None
    if prev_y:
        pr, pg, po = prev_y.get("Revenue"), prev_y.get("GrossProfit"), prev_y.get("OperatingIncome")
        if rev is not None and pr and pr > 0:
            rev_yoy = round((rev - pr) / pr * 100.0, 2)
        if gm is not None and pg is not None and pr and pr > 0:
            gm_diff = round(gm - (pg / pr * 100.0), 2)
        if om is not None and po is not None and pr and pr > 0:
            om_diff = round(om - (po / pr * 100.0), 2)

    # 較上一季 (QoQ)
    rev_qoq, gm_qoq_diff, om_qoq_diff, eps_qoq_diff = None, None, None, None
    if prev_q:
        qr, qg, qo, qe = prev_q.get("Revenue"), prev_q.get("GrossProfit"), prev_q.get("OperatingIncome"), prev_q.get("EPS")
        if rev is not None and qr and qr > 0:
            rev_qoq = round((rev - qr) / qr * 100.0, 2)
        if gm is not None and qg is not None and qr and qr > 0:
            gm_qoq_diff = round(gm - (qg / qr * 100.0), 2)
        if om is not None and qo is not None and qr and qr > 0:
            om_qoq_diff = round(om - (qo / qr * 100.0), 2)
        if cur.get("EPS") is not None and qe is not None:
            eps_qoq_diff = round(cur["EPS"] - qe, 2)

    # 近 4 季完整趨勢表（由舊到新，附每季 QoQ / YoY）
    recent_quarters = []
    for idx_q in range(max(0, len(q_series) - 4), len(q_series)):
        qm = dict(q_series[idx_q])
        # QoQ
        if idx_q > 0:
            pq = q_series[idx_q - 1]
            qm["rev_qoq"] = round((qm["rev"] - pq["rev"]) / pq["rev"] * 100.0, 1) if (qm["rev"] and pq["rev"] and pq["rev"] > 0) else None
            qm["gm_qoq"] = round(qm["gm"] - pq["gm"], 2) if (qm["gm"] is not None and pq["gm"] is not None) else None
            qm["om_qoq"] = round(qm["om"] - pq["om"], 2) if (qm["om"] is not None and pq["om"] is not None) else None
        else:
            qm["rev_qoq"] = qm["gm_qoq"] = qm["om_qoq"] = None
        # YoY
        d_i = datetime.date.fromisoformat(qm["d"])
        py_m = None
        for j in range(idx_q - 1, max(-1, idx_q - 6), -1):
            if 330 <= (d_i - datetime.date.fromisoformat(q_series[j]["d"])).days <= 400:
                py_m = q_series[j]
                break
        qm["rev_yoy"] = round((qm["rev"] - py_m["rev"]) / py_m["rev"] * 100.0, 1) if (py_m and qm["rev"] and py_m["rev"] and py_m["rev"] > 0) else None
        qm["rev_b"] = round(qm["rev"] / 1e8, 1) if qm["rev"] is not None else None
        qm.pop("rev", None)
        recent_quarters.append(qm)

    gm_up_streak = _calc_streak([x["gm"] for x in q_series], tol=0.05)
    om_up_streak = _calc_streak([x["om"] for x in q_series], tol=0.05)

    # 月營收（MoM 較前月 + YoY 較去年同期 + 近 6 個月走勢 + 連月計數）
    month_rev_yoy = None
    month_rev_mom = None
    month_label = None
    recent_months = []
    month_mom_streak = 0
    month_yoy_streak = 0
    if m_rows:
        # 去重並依年月排序
        m_by_ym: Dict[Tuple[int, int], float] = {}
        for x in m_rows:
            yy, mm = int(x.get("revenue_year", 0)), int(x.get("revenue_month", 0))
            rv_m = x.get("revenue")
            if yy > 2000 and 1 <= mm <= 12 and rv_m is not None:
                m_by_ym[(yy, mm)] = float(rv_m)
        yms = sorted(m_by_ym.keys())
        m_calc = []
        for idx_m, (yy, mm) in enumerate(yms):
            rv_c = m_by_ym[(yy, mm)]
            # 較前一個月 MoM
            py_m, pm_m = (yy - 1, 12) if mm == 1 else (yy, mm - 1)
            prev_m_v = m_by_ym.get((py_m, pm_m))
            mom = round((rv_c - prev_m_v) / prev_m_v * 100.0, 2) if (prev_m_v and prev_m_v > 0) else None
            # 較去年同期 YoY
            yoy_v = m_by_ym.get((yy - 1, mm))
            yoy = round((rv_c - yoy_v) / yoy_v * 100.0, 2) if (yoy_v and yoy_v > 0) else None
            m_calc.append({
                "ym": f"{yy % 100:02d}/{mm:02d}",
                "ym_full": f"{yy}/{mm:02d}",
                "rev_b": round(rv_c / 1e8, 2),
                "mom": mom,
                "yoy": yoy,
            })
        if m_calc:
            last_m = m_calc[-1]
            month_label = last_m["ym_full"]
            month_rev_mom = last_m["mom"]
            month_rev_yoy = last_m["yoy"]
            month_mom_streak = _calc_streak([x["mom"] for x in m_calc], tol=0.0, strictly_pos=True)
            month_yoy_streak = _calc_streak([x["yoy"] for x in m_calc], tol=0.0, strictly_pos=True)
            recent_months = [{k: x[k] for k in ("ym", "rev_b", "mom", "yoy")} for x in m_calc[-6:]]

    pe = round(close_price / ttm_eps, 1) if (close_price and ttm_eps and ttm_eps > 0) else None
    grade = _grade_fundamental(gm, gm_diff, om, om_diff, rev_yoy, month_rev_yoy, ttm_eps)

    return {
        "available": True,
        "source": "公開資訊觀測站 (MOPS / FinMind)",
        "quarter": latest_q or "--",
        "quarter_label": _fmt_q_label(latest_q) if latest_q else "--",
        "month_label": month_label,
        "month_rev_mom": month_rev_mom,
        "month_rev_yoy": month_rev_yoy,
        "month_mom_streak": month_mom_streak,
        "month_yoy_streak": month_yoy_streak,
        "rev_qoq": rev_qoq,
        "rev_yoy": rev_yoy,
        "gross_margin": gm,
        "gm_qoq_diff": gm_qoq_diff,
        "gm_yoy_diff": gm_diff,
        "gm_up_streak": gm_up_streak,
        "op_margin": om,
        "om_qoq_diff": om_qoq_diff,
        "om_yoy_diff": om_diff,
        "om_up_streak": om_up_streak,
        "ttm_eps": ttm_eps,
        "latest_q_eps": round(cur["EPS"], 2) if cur.get("EPS") is not None else None,
        "eps_qoq_diff": eps_qoq_diff,
        "pe": pe,
        "recent_quarters": recent_quarters,
        "recent_months": recent_months,
        "tone": grade["tone"],
        "badge": grade["badge"],
        "summary": grade["summary"],
    }


def _fetch_us_fund(symbol: str, close_price: Optional[float]) -> Dict[str, Any]:
    sym = symbol.upper().replace(".", "-")
    cik_map = _get_sec_cik_map()
    cik = cik_map.get(sym)
    if not cik:
        return {"available": False, "source": "SEC EDGAR", "note": "非美國本土申報公司或 ETF（無 SEC 10-Q 季報）"}

    raw = _http_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", ua=SEC_UA, timeout=10)
    gaap = ((raw or {}).get("facts") or {}).get("us-gaap") or {}
    if not gaap:
        return {"available": False, "source": "SEC EDGAR", "note": "暫無標準 US-GAAP 季報資料"}

    def extract_q(tags: List[str], unit_pref: str = "USD") -> Dict[str, Tuple[float, str]]:
        res: Dict[str, Tuple[float, str]] = {}
        for tag in tags:
            node = gaap.get(tag)
            if not node:
                continue
            units = node.get("units") or {}
            arr = units.get(unit_pref)
            if not arr:
                for uk, uv in units.items():
                    if unit_pref.lower() in uk.lower():
                        arr = uv
                        break
            if not arr:
                continue
            for item in arr:
                st, en, fl, val = item.get("start"), item.get("end"), item.get("filed"), item.get("val")
                form = str(item.get("form", ""))
                if not (st and en and fl and val is not None) or not form.startswith(("10-Q", "10-K")):
                    continue
                try:
                    days = (datetime.date.fromisoformat(en) - datetime.date.fromisoformat(st)).days
                except Exception:
                    continue
                if 70 <= days <= 105:
                    if en not in res or fl > res[en][1]:
                        res[en] = (float(val), fl)
        return res

    revs = extract_q([
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ], "USD")
    gps = extract_q(["GrossProfit"], "USD")
    ops = extract_q(["OperatingIncomeLoss"], "USD")
    epss = extract_q(["EarningsPerShareDiluted", "EarningsPerShareBasic"], "USD/shares")

    all_ends = sorted(set(revs.keys()) | set(ops.keys()) | set(epss.keys()))
    if not all_ends:
        return {"available": False, "source": "SEC EDGAR", "note": "暫無足夠單季財報資料"}

    latest_q = all_ends[-1]
    prev_q_en = all_ends[-2] if len(all_ends) >= 2 else None
    d_cur = datetime.date.fromisoformat(latest_q)
    prev_q = None
    for en in reversed(all_ends[:-1]):
        if 330 <= (d_cur - datetime.date.fromisoformat(en)).days <= 400:
            prev_q = en
            break

    def _us_qm(en: str) -> Dict[str, Any]:
        rv = revs[en][0] if en in revs else None
        gv = gps[en][0] if en in gps else None
        ov = ops[en][0] if en in ops else None
        ev = round(epss[en][0], 2) if en in epss else None
        gm_v = round(gv / rv * 100.0, 2) if (gv is not None and rv and rv > 0) else None
        om_v = round(ov / rv * 100.0, 2) if (ov is not None and rv and rv > 0) else None
        return {"d": en, "q": _fmt_q_label(en), "rev": rv, "gm": gm_v, "om": om_v, "eps": ev}

    q_series = [_us_qm(en) for en in all_ends[-8:]]
    cur_m = q_series[-1]
    pq_m = q_series[-2] if len(q_series) >= 2 else None

    rev = cur_m["rev"]
    gm = cur_m["gm"]
    om = cur_m["om"]
    q_eps = cur_m["eps"]

    ttm_eps = None
    if len(all_ends) >= 4:
        e4 = [epss[en][0] for en in all_ends[-4:] if en in epss]
        if len(e4) == 4:
            ttm_eps = round(sum(e4), 2)

    rev_yoy, gm_diff, om_diff = None, None, None
    if prev_q:
        pr = revs[prev_q][0] if prev_q in revs else None
        pg = gps[prev_q][0] if prev_q in gps else None
        po = ops[prev_q][0] if prev_q in ops else None
        if rev is not None and pr and pr > 0:
            rev_yoy = round((rev - pr) / pr * 100.0, 2)
        if gm is not None and pg is not None and pr and pr > 0:
            gm_diff = round(gm - (pg / pr * 100.0), 2)
        if om is not None and po is not None and pr and pr > 0:
            om_diff = round(om - (po / pr * 100.0), 2)

    rev_qoq, gm_qoq_diff, om_qoq_diff, eps_qoq_diff = None, None, None, None
    if pq_m:
        if rev is not None and pq_m["rev"] and pq_m["rev"] > 0:
            rev_qoq = round((rev - pq_m["rev"]) / pq_m["rev"] * 100.0, 2)
        if gm is not None and pq_m["gm"] is not None:
            gm_qoq_diff = round(gm - pq_m["gm"], 2)
        if om is not None and pq_m["om"] is not None:
            om_qoq_diff = round(om - pq_m["om"], 2)
        if q_eps is not None and pq_m["eps"] is not None:
            eps_qoq_diff = round(q_eps - pq_m["eps"], 2)

    recent_quarters = []
    for idx_q in range(max(0, len(q_series) - 4), len(q_series)):
        qm = dict(q_series[idx_q])
        if idx_q > 0:
            pq_i = q_series[idx_q - 1]
            qm["rev_qoq"] = round((qm["rev"] - pq_i["rev"]) / pq_i["rev"] * 100.0, 1) if (qm["rev"] and pq_i["rev"] and pq_i["rev"] > 0) else None
            qm["gm_qoq"] = round(qm["gm"] - pq_i["gm"], 2) if (qm["gm"] is not None and pq_i["gm"] is not None) else None
            qm["om_qoq"] = round(qm["om"] - pq_i["om"], 2) if (qm["om"] is not None and pq_i["om"] is not None) else None
        else:
            qm["rev_qoq"] = qm["gm_qoq"] = qm["om_qoq"] = None
        d_i = datetime.date.fromisoformat(qm["d"])
        py_m = None
        for en_p in reversed(all_ends):
            if en_p < qm["d"] and 330 <= (d_i - datetime.date.fromisoformat(en_p)).days <= 400:
                py_m = revs[en_p][0] if en_p in revs else None
                break
        qm["rev_yoy"] = round((qm["rev"] - py_m) / py_m * 100.0, 1) if (py_m and qm["rev"] and py_m > 0) else None
        qm["rev_b"] = round(qm["rev"] / 1e9, 2) if qm["rev"] is not None else None
        qm.pop("rev", None)
        recent_quarters.append(qm)

    gm_up_streak = _calc_streak([x["gm"] for x in q_series], tol=0.05)
    om_up_streak = _calc_streak([x["om"] for x in q_series], tol=0.05)

    pe = round(close_price / ttm_eps, 1) if (close_price and ttm_eps and ttm_eps > 0) else None
    grade = _grade_fundamental(gm, gm_diff, om, om_diff, rev_yoy, None, ttm_eps)

    return {
        "available": True,
        "source": "SEC EDGAR (官方 10-Q / 10-K)",
        "quarter": latest_q,
        "quarter_label": _fmt_q_label(latest_q),
        "month_label": None,
        "month_rev_mom": None,
        "month_rev_yoy": None,
        "month_mom_streak": 0,
        "month_yoy_streak": 0,
        "rev_qoq": rev_qoq,
        "rev_yoy": rev_yoy,
        "gross_margin": gm,
        "gm_qoq_diff": gm_qoq_diff,
        "gm_yoy_diff": gm_diff,
        "gm_up_streak": gm_up_streak,
        "op_margin": om,
        "om_qoq_diff": om_qoq_diff,
        "om_yoy_diff": om_diff,
        "om_up_streak": om_up_streak,
        "ttm_eps": ttm_eps,
        "latest_q_eps": q_eps,
        "eps_qoq_diff": eps_qoq_diff,
        "pe": pe,
        "recent_quarters": recent_quarters,
        "recent_months": [],
        "tone": grade["tone"],
        "badge": grade["badge"],
        "summary": grade["summary"],
    }


def _fetch_yahoo_summary_fallback(symbol: str, close_price: Optional[float]) -> Dict[str, Any]:
    """針對日股或非美 SEC ADR（如 TSM、ASML）嘗試 Yahoo quoteSummary 補位。"""
    try:
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=SSL_CTX),
        )
        op.addheaders = [("User-Agent", WEB_UA)]
        try:
            op.open("https://fc.yahoo.com", timeout=5)
        except Exception:
            pass
        crumb = op.open("https://query2.finance.yahoo.com/v1/test/getcrumb", timeout=5).read().decode("utf-8").strip()
        u = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{urllib.parse.quote(symbol)}?modules=financialData,defaultKeyStatistics,summaryDetail&crumb={urllib.parse.quote(crumb)}"
        raw = json.loads(op.open(u, timeout=7).read().decode("utf-8"))
        res = ((raw.get("quoteSummary") or {}).get("result") or [{}])[0]
        fd = res.get("financialData") or {}
        ks = res.get("defaultKeyStatistics") or {}
        sd = res.get("summaryDetail") or {}

        gm_r = (fd.get("grossMargins") or {}).get("raw")
        om_r = (fd.get("operatingMargins") or {}).get("raw")
        rv_r = (fd.get("revenueGrowth") or {}).get("raw")
        t_eps = (ks.get("trailingEps") or {}).get("raw")
        f_eps = (ks.get("forwardEps") or {}).get("raw")
        pe_r = (sd.get("trailingPE") or {}).get("raw")

        gm = round(gm_r * 100.0, 2) if gm_r is not None else None
        om = round(om_r * 100.0, 2) if om_r is not None else None
        rev_yoy = round(rv_r * 100.0, 2) if rv_r is not None else None
        ttm_eps = round(t_eps, 2) if t_eps is not None else None
        pe = round(pe_r, 1) if pe_r is not None else (round(close_price / ttm_eps, 1) if (close_price and ttm_eps and ttm_eps > 0) else None)
        if gm is None and om is None and rev_yoy is None and ttm_eps is None:
            return {"available": False, "source": "Yahoo Finance", "note": "暫無公開財報摘要"}

        # 無前期毛利對比時，依毛利/營益水準與營收成長給評語
        if rev_yoy is not None and rev_yoy > 0 and (om is not None and om > 8.0):
            tone, badge, summary = "ok", "🟢 業績成長＋獲利率穩健", "營收維持正成長且營業利益率表現穩健，可搭配下方合理估價計算機評估波段空間。"
        elif ttm_eps is not None and ttm_eps <= 0:
            tone, badge, summary = "danger", "⚠️ 近4季仍虧損（留意題材風險）", "目前尚未轉盈，建議嚴守 MSBK 波段紀律、不盲目長抱。"
        else:
            tone, badge, summary = "info", "🔵 基本面摘要已載入", "可核對毛利率、營益率與營收成長，並使用下方合理估價計算機試算目標價。"

        return {
            "available": True,
            "source": "Yahoo Finance 財報摘要",
            "quarter": "TTM / 最新季",
            "month_label": None,
            "month_rev_yoy": None,
            "rev_yoy": rev_yoy,
            "gross_margin": gm,
            "gm_yoy_diff": None,
            "op_margin": om,
            "om_yoy_diff": None,
            "ttm_eps": ttm_eps,
            "forward_eps": round(f_eps, 2) if f_eps is not None else None,
            "latest_q_eps": None,
            "pe": pe,
            "tone": tone,
            "badge": badge,
            "summary": summary,
        }
    except Exception:
        return {"available": False, "source": "公開財報", "note": "日股／ADR 公開財報接口暫忙，可直接使用下方合理估價計算機手動試算。"}


def _parse_num(raw_s: Optional[str]) -> Optional[float]:
    if not raw_s:
        return None
    s = str(raw_s).strip().replace(",", "").replace("$", "").replace("¥", "").replace("NT$", "").replace("%", "")
    if not s or s.lower() in ("n/a", "na", "-", "--", "none"):
        return None
    try:
        v = float(s)
        return v
    except Exception:
        return None


def _fetch_stockanalysis_valuation(region: str, code: str, tw_market: str = "") -> Dict[str, Any]:
    """
    從 StockAnalysis 抓取台股 (TPE/TPEX)、美股 (stocks)、日股 (TYO) 的
    Forward PE、PEG Ratio、3 年預估 EPS／營收成長率、毛利率、營益率與 ROE。
    """
    reg = (region or "TW").upper()
    c_clean = str(code or "").strip().upper()
    paths: List[str] = []
    if reg == "US":
        sa_sym = c_clean.replace("-", ".").lower()
        paths = [f"stocks/{sa_sym}/statistics/"]
        if "." in sa_sym:
            paths.append(f"stocks/{c_clean.lower()}/statistics/")
    elif reg == "JP":
        jp_num = c_clean.split(".")[0]
        paths = [f"quote/tyo/{jp_num}/statistics/"]
    else:
        tw_num = c_clean.split(".")[0]
        if (tw_market or "").lower() == "otc":
            paths = [f"quote/tpex/{tw_num}/statistics/", f"quote/tpe/{tw_num}/statistics/"]
        else:
            paths = [f"quote/tpe/{tw_num}/statistics/", f"quote/tpex/{tw_num}/statistics/"]

    html = None
    for p in paths:
        try:
            req = urllib.request.Request(
                f"https://stockanalysis.com/{p}",
                headers={"User-Agent": WEB_UA, "Accept-Language": "en-US,en;q=0.9"},
            )
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=8) as r:
                body = r.read().decode("utf-8", errors="ignore")
                if "Forward PE" in body or "PE Ratio" in body:
                    html = body
                    break
        except Exception:
            continue

    if not html:
        return {}

    kv: Dict[str, str] = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        tds = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", td)).strip()
            for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        ]
        if len(tds) >= 2 and tds[0] and tds[0] not in kv:
            kv[tds[0]] = tds[1]

    fwd_pe = _parse_num(kv.get("Forward PE"))
    peg = _parse_num(kv.get("PEG Ratio"))
    pe = _parse_num(kv.get("PE Ratio"))
    eps = _parse_num(kv.get("Earnings Per Share (EPS)"))
    gm = _parse_num(kv.get("Gross Margin"))
    om = _parse_num(kv.get("Operating Margin"))
    roe = _parse_num(kv.get("Return on Equity (ROE)") or kv.get("ROE"))
    eps_g3 = _parse_num(kv.get("EPS Growth Forecast (3Y)"))
    rev_g3 = _parse_num(kv.get("Revenue Growth Forecast (3Y)"))
    rev_yoy = _parse_num(kv.get("Revenue Growth (YoY)") or kv.get("Quarterly Revenue Growth"))

    peg_estimated = False
    if peg is None and fwd_pe is not None and fwd_pe > 0 and eps_g3 is not None and eps_g3 > 1.0:
        peg = round(fwd_pe / eps_g3, 2)
        peg_estimated = True

    return {
        "forward_pe": round(fwd_pe, 2) if fwd_pe is not None else None,
        "peg_ratio": round(peg, 2) if peg is not None else None,
        "peg_estimated": peg_estimated,
        "eps_growth_3y": round(eps_g3, 1) if eps_g3 is not None else None,
        "rev_growth_3y": round(rev_g3, 1) if rev_g3 is not None else None,
        "sa_pe": round(pe, 1) if pe is not None else None,
        "sa_eps": round(eps, 2) if eps is not None else None,
        "sa_gm": round(gm, 2) if gm is not None else None,
        "sa_om": round(om, 2) if om is not None else None,
        "sa_rev_yoy": round(rev_yoy, 2) if rev_yoy is not None else None,
        "roe": round(roe, 1) if roe is not None else None,
    }


def _parse_sa_table(html: str) -> Tuple[List[str], Dict[str, List[Optional[float]]], str]:
    """解析 StockAnalysis financials / balance-sheet 網頁表格，回傳 (periods, row_map, unit_hint)。"""
    if not html:
        return [], {}, ""
    m_u = re.search(r"in\s+(millions|billions|thousands)\s+([A-Z]{3})", html, re.I)
    unit_hint = f"{m_u.group(1).lower()} {m_u.group(2).upper()}" if m_u else ""

    periods: List[str] = []
    rows: Dict[str, List[Optional[float]]] = {}
    cur_hdr: List[str] = []

    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        tds = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", td)).replace("&amp;", "&").replace("&#39;", "'").strip()
            for td in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)
        ]
        if len(tds) < 2 or not tds[0]:
            continue
        k = tds[0]
        if k == "Fiscal Year":
            cur_hdr = tds[1:6]  # 最多取 TTM + 近 4 個完整財年
            if not periods and cur_hdr:
                periods = list(cur_hdr)
            continue
        if k == "Period Ending":
            continue
        # 若某小表欄位與主表（TTM + FY）一致或為 Current 對應 TTM，則收入
        if not periods:
            continue
        vals = [_parse_num(x) for x in tds[1 : 1 + len(periods)]]
        if len(vals) < len(periods):
            vals.extend([None] * (len(periods) - len(vals)))
        # 清理 StockAnalysis 偶見的雙標籤（如 "Revenue Revenue Growth" -> "Revenue"）
        clean_k = re.sub(r"\s+(Revenue|Gross Profit|Operating Income|Net Income|Earnings Per Share|Operating Cash Flow|Capital Expenditures|Free Cash Flow|Cash & Investments|Total Debt|Net Cash|Net Cash Per Share)\s+Growth$", "", k).strip()
        clean_k = re.sub(r"\s+Growth$", "", clean_k).strip() if k.endswith(" Growth") and k != "Revenue Growth" and k != "EPS Growth" else clean_k
        if k not in rows:
            rows[k] = vals
        if clean_k and clean_k not in rows:
            rows[clean_k] = vals
    return periods, rows, unit_hint


def _fetch_stockanalysis_biz_model(region: str, code: str, tw_market: str = "") -> Dict[str, Any]:
    """
    從 StockAnalysis 平行抓取 financials/ 與 financials/balance-sheet/，
    建立完整「17 數字／營利模式 8 大健康檢查」（近 4 年＋近四季 TTM），
    跨台（TWSE/TPEx）、美（含 ADR）、日（TYO）三國通用且無 FinMind 配額限制。
    """
    reg = (region or "TW").upper()
    c_clean = str(code or "").strip().upper()
    if reg == "US":
        sa_sym = c_clean.replace("-", ".").lower()
        bases = [f"stocks/{sa_sym}"]
        if "." in sa_sym:
            bases.append(f"stocks/{c_clean.lower()}")
    elif reg == "JP":
        bases = [f"quote/tyo/{c_clean.split('.')[0]}"]
    else:
        tw_num = c_clean.split(".")[0]
        if (tw_market or "").lower() == "otc":
            bases = [f"quote/tpex/{tw_num}", f"quote/tpe/{tw_num}"]
        else:
            bases = [f"quote/tpe/{tw_num}", f"quote/tpex/{tw_num}"]

    def _get_html(url: str) -> str:
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": WEB_UA, "Accept-Language": "en-US,en;q=0.9"}
            )
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=9) as r:
                return r.read().decode("utf-8", errors="ignore")
        except Exception:
            return ""

    base_ok = ""
    html_is = ""
    for b in bases:
        body = _get_html(f"https://stockanalysis.com/{b}/financials/")
        if body and ("Gross Profit" in body or "Operating Income" in body or "Revenue" in body):
            base_ok = b
            html_is = body
            break
    if not base_ok:
        return {"available": False}

    html_bs = _get_html(f"https://stockanalysis.com/{base_ok}/financials/balance-sheet/")
    if not html_bs:
        return {"available": False}

    per_is, r_is, unit_is = _parse_sa_table(html_is)
    per_bs, r_bs, unit_bs = _parse_sa_table(html_bs)
    if not per_is or not per_bs:
        return {"available": False}

    # 以 IS 欄序為準，對齊 BS 對應期別（例如 TTM / FY 2025 / FY 2024...）
    bs_idx_map = {p: i for i, p in enumerate(per_bs)}
    aligned_cols: List[Tuple[str, int, int]] = []
    for i_is, p in enumerate(per_is):
        i_bs = bs_idx_map.get(p)
        if i_bs is None and p in ("TTM", "Current"):
            i_bs = bs_idx_map.get("TTM") if "TTM" in bs_idx_map else bs_idx_map.get("Current")
        if i_bs is not None:
            aligned_cols.append((p, i_is, i_bs))
    if not aligned_cols:
        return {"available": False}

    # 由舊到新排列（方便計算 ΔWC / ΔPA / YoY）
    aligned_cols.reverse()

    def _pick(rmap: Dict[str, List[Optional[float]]], keys: List[str], idx: int) -> Optional[float]:
        for k in keys:
            arr = rmap.get(k)
            if arr and idx < len(arr) and arr[idx] is not None:
                return arr[idx]
        return None

    # 單位換算：StockAnalysis 原始多為 millions（百萬）；台股／日股換算成「億」（÷100），美股維持「百萬美元 (M)」
    unit_raw = (unit_is or unit_bs or "").lower()
    if reg == "TW":
        disp_div, disp_unit, cur_sym = 100.0, "億台幣", "NT$"
        if "thousands" in unit_raw:
            disp_div = 100000.0
    elif reg == "JP":
        disp_div, disp_unit, cur_sym = 100.0, "億日圓", "¥"
        if "thousands" in unit_raw:
            disp_div = 100000.0
    else:
        disp_div, disp_unit, cur_sym = 1.0, "百萬美元", "$"
        if "thousands" in unit_raw:
            disp_div = 1000.0
        elif "billions" in unit_raw:
            disp_div = 0.001

    def _u(val: Optional[float]) -> Optional[float]:
        return round(val / disp_div, 2) if val is not None else None

    raw_periods: List[Dict[str, Any]] = []
    for p_lbl, i_is, i_bs in aligned_cols:
        rev = _pick(r_is, ["Revenue", "Revenue (Total)"], i_is)
        gp = _pick(r_is, ["Gross Profit"], i_is)
        opinc = _pick(r_is, ["Operating Income"], i_is)
        np_v = _pick(r_is, ["Net Income"], i_is)
        eps_v = _pick(r_is, ["Earnings Per Share"], i_is)
        ocf_real = _pick(r_is, ["Operating Cash Flow"], i_is)
        capex = _pick(r_is, ["Capital Expenditures"], i_is)
        pretax_m = _pick(r_is, ["Pretax Margin"], i_is)

        if rev is None or rev <= 0:
            continue
        sga = (gp - opinc) if (gp is not None and opinc is not None) else None
        if sga is not None and sga <= 0:
            sga = None
        ebit = opinc
        ebt = (rev * pretax_m / 100.0) if pretax_m is not None else opinc

        cash = _pick(r_bs, ["Cash & Short-Term Investments", "Cash & Equivalents"], i_bs)
        if cash is None:
            c1 = _pick(r_bs, ["Cash & Equivalents"], i_bs) or 0.0
            c2 = _pick(r_bs, ["Short-Term Investments"], i_bs) or 0.0
            cash = c1 + c2 if (c1 or c2) else None
        ar = _pick(r_bs, ["Accounts Receivable", "Receivables"], i_bs) or 0.0
        inv = _pick(r_bs, ["Inventory"], i_bs) or 0.0
        ap = _pick(r_bs, ["Accounts Payable"], i_bs) or 0.0
        ppe = _pick(r_bs, ["Property, Plant & Equipment"], i_bs)
        eq = _pick(r_bs, ["Shareholders' Equity", "Total Common Equity"], i_bs)
        ib_debt = _pick(r_bs, ["Total Debt"], i_bs)
        if ib_debt is None:
            d1 = _pick(r_bs, ["Short-Term Debt"], i_bs) or 0.0
            d2 = _pick(r_bs, ["Current Portion of Long-Term Debt"], i_bs) or 0.0
            d3 = _pick(r_bs, ["Long-Term Debt"], i_bs) or 0.0
            ib_debt = d1 + d2 + d3
        shares = _pick(r_bs, ["Total Common Shares Outstanding", "Filing Date Shares Outstanding"], i_bs)
        if (shares is None or shares <= 0) and np_v is not None and eps_v is not None and abs(eps_v) > 1e-6:
            shares = abs(np_v / eps_v)

        wc = ar + inv - ap
        q_cap = (ib_debt + eq - (cash or 0.0)) if eq is not None else None
        pa = (q_cap - wc) if q_cap is not None else None

        dv = max(0.0, ebt / 0.10) if ebt is not None else None
        sv = None
        if cash is not None and pa is not None:
            sv = (cash - ib_debt - ap) + (ar + inv) * 0.75 + pa * 0.95
        ev = (dv + sv) if (dv is not None and sv is not None) else None
        # StockAnalysis 金額與股數皆為百萬單位，兩者相除即為精準每股企業價值（已無台灣面額 10 元乘數 Bug！）
        evps = round(ev / shares, 2) if (ev is not None and shares and shares > 0) else None

        gm = round(gp / rev * 100.0, 2) if gp is not None else None
        prod = round(gp / sga, 2) if (gp is not None and sga and sga > 0) else None
        safety = round(cash / sga, 2) if (cash is not None and sga and sga > 0) else None
        res = (q_cap + 4.0 * sga) if (q_cap is not None and sga and sga > 0) else None
        rores = round(ebit / res * 100.0, 2) if (ebit is not None and res and res > 0) else None

        raw_periods.append({
            "label": "近四季(TTM)" if p_lbl in ("TTM", "Current") else p_lbl.replace("FY ", ""),
            "is_ttm": p_lbl in ("TTM", "Current"),
            "_rev": rev, "_gp": gp, "_sga": sga, "_ebit": ebit, "_ebt": ebt, "_np": np_v,
            "_cash": cash, "_ar": ar, "_inv": inv, "_ap": ap, "_wc": wc, "_pa": pa,
            "_q": q_cap, "_res": res, "_debt": ib_debt, "_eq": eq, "_ocf_real": ocf_real, "_capex": capex,
            "evps": evps, "dv": _u(dv), "sv": _u(sv), "ev": _u(ev),
            "gm": gm, "prod": prod, "safety": safety, "rores": rores,
            "rev": _u(rev), "gp": _u(gp), "sga": _u(sga), "ebit": _u(ebit), "np": _u(np_v),
            "wc": _u(wc), "cash": _u(cash), "ib_debt": _u(ib_debt), "pa": _u(pa),
            "res": _u(res), "ocf_real": _u(ocf_real), "capex": _u(abs(capex)) if capex is not None else None,
        })

    if not raw_periods:
        return {"available": False}

    # 計算跨期變動（ΔWC -> 模型自算 OCF、ΔPA -> 新投資、還債能力 OCF/Debt）
    periods_out: List[Dict[str, Any]] = []
    for i, cur in enumerate(raw_periods):
        prev = raw_periods[i - 1] if i > 0 else None
        ocf_model = None
        new_inv = None
        debt_serve = None
        debt_free = bool(cur["_debt"] is not None and cur["_debt"] <= 0.01)

        if prev is not None and cur["_np"] is not None:
            d_wc = cur["_wc"] - prev["_wc"]
            ocf_model = cur["_np"] - d_wc
            if cur["_pa"] is not None and prev["_pa"] is not None:
                new_inv = cur["_pa"] - prev["_pa"]
            if not debt_free and cur["_debt"] and cur["_debt"] > 0:
                debt_serve = round(ocf_model / cur["_debt"], 2)

        ocf_real_debt = None
        if not debt_free and cur["_ocf_real"] is not None and cur["_debt"] and cur["_debt"] > 0:
            ocf_real_debt = round(cur["_ocf_real"] / cur["_debt"], 2)

        row_clean = {k: v for k, v in cur.items() if not k.startswith("_")}
        row_clean["ocf_model"] = _u(ocf_model)
        row_clean["new_inv"] = _u(new_inv)
        row_clean["debt_serve"] = debt_serve
        row_clean["ocf_real_debt"] = ocf_real_debt
        row_clean["debt_free"] = debt_free
        periods_out.append(row_clean)

    # 最多顯示最近 5 期（4 個財年 + 近四季 TTM）
    periods_show = periods_out[-5:]
    cur_p = periods_show[-1]
    prev_p = periods_show[-2] if len(periods_show) >= 2 else None

    def _is_up(k: str, tol: float = 0.0) -> Optional[bool]:
        if prev_p is None or cur_p.get(k) is None or prev_p.get(k) is None:
            return None
        return cur_p[k] > prev_p[k] - tol

    safety_v = cur_p.get("safety")
    if safety_v is None:
        safety_tone = "muted"
    elif safety_v < 0.25:
        safety_tone = "danger"
    elif safety_v < 0.5:
        safety_tone = "warn"
    else:
        safety_tone = "ok"

    summary = {
        "evps": cur_p.get("evps"),
        "evps_prev": prev_p.get("evps") if prev_p else None,
        "evps_up": _is_up("evps"),
        "prod": cur_p.get("prod"),
        "prod_prev": prev_p.get("prod") if prev_p else None,
        "prod_up": _is_up("prod"),
        "rores": cur_p.get("rores"),
        "rores_prev": prev_p.get("rores") if prev_p else None,
        "rores_up": _is_up("rores"),
        "gm": cur_p.get("gm"),
        "gm_prev": prev_p.get("gm") if prev_p else None,
        "gm_up": _is_up("gm", tol=0.1),
        "safety": safety_v,
        "safety_tone": safety_tone,
        "wc": cur_p.get("wc"),
        "ocf_model": cur_p.get("ocf_model"),
        "ocf_real": cur_p.get("ocf_real"),
        "debt_serve": cur_p.get("debt_serve"),
        "ocf_real_debt": cur_p.get("ocf_real_debt"),
        "debt_free": cur_p.get("debt_free"),
        "new_inv": cur_p.get("new_inv"),
        "ebit": cur_p.get("ebit"),
    }

    return {
        "available": True,
        "source": "StockAnalysis 官方財報彙整（17 數字數量模型）",
        "unit": disp_unit,
        "currency": cur_sym,
        "latest_label": cur_p["label"],
        "prev_label": prev_p["label"] if prev_p else None,
        "summary": summary,
        "periods": periods_show,
    }


def _peg_hint(peg: Optional[float]) -> Dict[str, str]:
    if peg is None:
        return {"tone": "muted", "label": "無法人成長預估"}
    if peg <= 0:
        return {"tone": "danger", "label": "負成長或虧損"}
    if peg < 1.0:
        return {"tone": "ok", "label": "成長具低估空間 (<1.0)"}
    if peg <= 1.5:
        return {"tone": "info", "label": "合理成長估價 (1.0–1.5)"}
    if peg <= 2.5:
        return {"tone": "warn", "label": "成長溢價偏高 (1.5–2.5)"}
    return {"tone": "danger", "label": "估值偏貴留意 (>2.5)"}


def fetch_stock_fundamentals(
    region: str,
    code: str,
    close_price: Optional[float] = None,
    force: bool = False,
    tw_market: str = "",
) -> Dict[str, Any]:
    """統一入口：平行抓取官方季報（MOPS/SEC）＋ 法人估價（Forward PE / PEG / 3Y成長）。"""
    reg = (region or "TW").upper()
    c_key = f"{reg}:{code.upper()}"
    now = time.time()
    cached = _FUND_MEM_CACHE.get(c_key)
    if not force and cached and (now - cached["ts"]) < _FUND_TTL_SEC:
        res = dict(cached["data"])
        if close_price and res.get("ttm_eps") and res["ttm_eps"] > 0 and not res.get("pe_from_sa"):
            res["pe"] = round(close_price / res["ttm_eps"], 1)
        return res

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_sa = ex.submit(_fetch_stockanalysis_valuation, reg, code, tw_market)
        f_biz = ex.submit(_fetch_stockanalysis_biz_model, reg, code, tw_market)
        if reg == "TW":
            f_main = ex.submit(_fetch_tw_fund, code.split(".")[0], close_price)
        elif reg == "US":
            f_main = ex.submit(_fetch_us_fund, code, close_price)
        else:
            f_main = None
        main_res = f_main.result() if f_main else {"available": False}
        sa_res = f_sa.result() or {}
        biz_res = f_biz.result() or {"available": False}

    if main_res.get("available"):
        res = dict(main_res)
        # 併入 Forward PE / PEG / 3Y 法人預估成長率
        res["forward_pe"] = sa_res.get("forward_pe")
        res["peg_ratio"] = sa_res.get("peg_ratio")
        res["peg_estimated"] = bool(sa_res.get("peg_estimated"))
        res["eps_growth_3y"] = sa_res.get("eps_growth_3y")
        res["rev_growth_3y"] = sa_res.get("rev_growth_3y")
        res["roe"] = sa_res.get("roe")
        # 若因股票分割導致 FinMind 未還原股數之 PE 與 StockAnalysis 差異過大（>1.8x），採用還原後 PE/EPS 供估價更準確
        if sa_res.get("sa_pe") and res.get("pe") and (res["pe"] > 0):
            ratio_pe = max(sa_res["sa_pe"] / res["pe"], res["pe"] / sa_res["sa_pe"])
            if ratio_pe > 1.8 and sa_res.get("sa_eps"):
                res["pe"] = sa_res["sa_pe"]
                res["ttm_eps"] = sa_res["sa_eps"]
                res["pe_from_sa"] = True
        elif res.get("pe") is None and sa_res.get("sa_pe"):
            res["pe"] = sa_res["sa_pe"]
        if res.get("forward_pe") and close_price and res["forward_pe"] > 0:
            res["forward_eps"] = round(close_price / res["forward_pe"], 2)
        res["peg_hint"] = _peg_hint(res.get("peg_ratio"))
    elif sa_res and any(sa_res.get(k) is not None for k in ("forward_pe", "sa_pe", "sa_gm", "sa_om", "sa_eps")):
        # 日股或非美 SEC ADR（如 TSM、ASML）：直接以 StockAnalysis 完整補齊財報與 Forward PE / PEG！
        gm = sa_res.get("sa_gm")
        om = sa_res.get("sa_om")
        ttm_eps = sa_res.get("sa_eps")
        pe = sa_res.get("sa_pe")
        rev_yoy = sa_res.get("sa_rev_yoy")
        rev_g3 = sa_res.get("rev_growth_3y")
        eps_g3 = sa_res.get("eps_growth_3y")
        fwd_pe = sa_res.get("forward_pe")
        peg = sa_res.get("peg_ratio")

        if (gm is not None and gm < 0) or (om is not None and om < 0):
            tone, badge, summary = "danger", "⚠️ 本業虧損（負毛利／負營益）", "本業獲利率為負，建議嚴守短打紀律、不盲目長抱。"
        elif (om is not None and om >= 8.0) and ((eps_g3 is not None and eps_g3 > 10.0) or (peg is not None and 0 < peg < 1.2)):
            tone, badge, summary = "ok", "🟢 獲利穩健＋具成長估價優勢", "本業營益率健康且法人預估具成長動能，可搭配 Forward PE／PEG 評估波段或核心配置。"
        elif ttm_eps is not None and ttm_eps <= 0:
            tone, badge, summary = "danger", "⚠️ 近4季仍虧損（留意題材風險）", "目前尚未轉盈，建議嚴守 MSBK 波段紀律、不盲目長抱。"
        else:
            tone, badge, summary = "info", "🔵 基本面與估價已載入", "已取得毛利率、營益率、Forward PE 與 PEG，可結合下方合理估價計算機評估目標空間。"

        res = {
            "available": True,
            "source": "StockAnalysis 財報與法人共識",
            "quarter": "TTM / 法人預估",
            "quarter_label": "TTM",
            "month_label": None,
            "month_rev_mom": None,
            "month_rev_yoy": None,
            "month_mom_streak": 0,
            "month_yoy_streak": 0,
            "rev_qoq": None,
            "rev_yoy": rev_yoy,
            "gross_margin": gm,
            "gm_qoq_diff": None,
            "gm_yoy_diff": None,
            "gm_up_streak": 0,
            "op_margin": om,
            "om_qoq_diff": None,
            "om_yoy_diff": None,
            "om_up_streak": 0,
            "ttm_eps": ttm_eps,
            "forward_eps": round(close_price / fwd_pe, 2) if (close_price and fwd_pe and fwd_pe > 0) else None,
            "latest_q_eps": None,
            "eps_qoq_diff": None,
            "pe": pe,
            "pe_from_sa": True,
            "forward_pe": fwd_pe,
            "peg_ratio": peg,
            "peg_estimated": bool(sa_res.get("peg_estimated")),
            "eps_growth_3y": eps_g3,
            "rev_growth_3y": rev_g3,
            "roe": sa_res.get("roe"),
            "peg_hint": _peg_hint(peg),
            "recent_quarters": [],
            "recent_months": [],
            "tone": tone,
            "badge": badge,
            "summary": summary,
        }
    else:
        sym_fb = code if (reg != "JP" or code.upper().endswith(".T")) else f"{code}.T"
        res = _fetch_yahoo_summary_fallback(sym_fb, close_price)

    if isinstance(res, dict):
        res["biz_model"] = biz_res
        # 若主源（如 FinMind 配額滿）未回傳但 biz_model 有資料，仍可補齊基本面基礎欄位
        if not res.get("available") and biz_res.get("available"):
            bsum = biz_res.get("summary") or {}
            res["available"] = True
            res["source"] = biz_res.get("source", "StockAnalysis")
            res["quarter_label"] = biz_res.get("latest_label", "TTM")
            res["gross_margin"] = bsum.get("gm")
            if bsum.get("gm") is not None and bsum.get("gm_prev") is not None:
                res["gm_yoy_diff"] = round(bsum["gm"] - bsum["gm_prev"], 2)
            res["tone"] = "ok" if bsum.get("gm_up") else "info"
            res["badge"] = "🟢 營利模式財報已載入" if bsum.get("gm_up") else "🔵 基本面財報已載入"
            res["summary"] = "已載入完整 17 數字營利模式健檢與近 4 年趨勢，可搭配下方合理估價試算。"

    _FUND_MEM_CACHE[c_key] = {"ts": now, "data": res}
    return res


# ─────────────────────────────────────────────────────────────────────────────
# 公司主營業務簡介引擎（台／美／日三國通用，供 /screener Top-5 卡片直覺顯示）
# ─────────────────────────────────────────────────────────────────────────────
_PROFILE_MEM_CACHE: Dict[str, Dict[str, str]] = {}

_CURATED_PROFILES: Dict[str, Tuple[str, str]] = {
    # 🇺🇸 美股常見 AI / 半導體 / 網通 / 電力 / 軟體龍頭
    "NVDA": ("半導體／AI晶片", "全球 AI GPU 與資料中心加速運算平台龍頭（CUDA 生態系）"),
    "AVGO": ("半導體／網通", "客製化 AI 晶片（ASIC）、高速乙太網交換晶片與企業軟體（VMware）大廠"),
    "AMD": ("半導體", "伺服器 CPU（EPYC）、AI GPU（MI 系列）與個人電腦處理器設計大廠"),
    "TSM": ("晶圓代工", "台積電 ADR，全球先進製程（3nm/2nm）與 CoWoS 先進封裝晶圓代工龍頭"),
    "MU": ("記憶體", "美光科技，全球 DRAM、高頻寬記憶體（HBM）與 NAND Flash 儲存大廠"),
    "LITE": ("光通訊", "Lumentum，高速光通訊雷射晶片（EML/CW）、光收發元件與工業雷射大廠"),
    "COHR": ("光通訊／材料", "Coherent，800G/1.6T 光收發模組、矽光雷射與碳化矽（SiC）材料龍頭"),
    "ANET": ("網通設備", "Arista Networks，雲端資料中心與 AI 叢集高速乙太網交換器龍頭"),
    "CSCO": ("網通／資安", "思科，全球企業網路交換器、路由器與資安軟體設備領導廠"),
    "FTNT": ("資訊安全", "Fortinet，全球防火牆（FortiGate）與企業網路資安解決方案龍頭"),
    "PANW": ("資訊安全", "Palo Alto Networks，雲端資安平台與次世代防火牆全球龍頭"),
    "MRVL": ("半導體／網通", "Marvell，資料中心光電 DSP 晶片、客製化 AI ASIC 與高速網通晶片廠"),
    "WDC": ("儲存設備", "Western Digital，雲端資料中心大容量硬碟（HDD）儲存大廠"),
    "STX": ("儲存設備", "Seagate，企業級大容量硬碟（HAMR HDD）與資料中心儲存設備龍頭"),
    "PWR": ("電力基建", "Quanta Services，北美電網輸配電工程、再生能源與資料中心電力基建龍頭"),
    "VRT": ("資料中心散熱電力", "Vertiv，AI 資料中心液冷散熱系統、UPS 不斷電系統與機櫃配電龍頭"),
    "GEV": ("發電設備", "GE Vernova，燃氣渦輪發電機、電網設備與風力發電系統大廠"),
    "CEG": ("核能電力", "Constellation Energy，美國最大核電與無碳潔淨能源發電商"),
    "ETN": ("電力設備", "Eaton，資料中心配電設備、變壓器與航太工業動力管理龍頭"),
    "MTSI": ("化合物半導體", "MACOM，高速光通訊、射頻微波與國防航太類比半導體元件廠"),
    "CRDO": ("高速傳輸晶片", "Credo，AI 資料中心高速主動式銅纜（AEC）與 SerDes 連接晶片龍頭"),
    "ALAB": ("高速傳輸晶片", "Astera Labs，AI 伺服器 PCIe/CXL/乙太網高速連接晶片（Retimer）龍頭"),
    "CIEN": ("光通訊設備", "Ciena，長途光纖骨幹網路與資料中心互連（DCI）光傳輸設備龍頭"),
    "AAOI": ("光通訊模組", "Applied Optoelectronics，資料中心 400G/800G 光收發模組與有線電視光設備廠"),
    "ASML": ("半導體設備", "艾司摩爾，全球唯一極紫外光（EUV）微影曝光機獨佔龍頭"),
    "AMAT": ("半導體設備", "應用材料，全球最大晶圓沉積、蝕刻與先進封裝半導體設備大廠"),
    "LRCX": ("半導體設備", "科林研發，晶圓蝕刻（Etch）與沉積設備龍頭，受惠 HBM 與 3D NAND 擴產"),
    "KLAC": ("半導體檢測", "科磊，晶圓製程缺陷檢測與量測設備全球龍頭"),
    "ARM": ("矽智財 IP", "全球行動裝置與 AI 伺服器處理器架構矽智財（IP）授權龍頭"),
    "PLTR": ("AI 軟體", "Palantir，國防情報與企業級 AI 決策分析平台（AIP）軟體龍頭"),
    "MSFT": ("雲端／AI軟體", "微軟，Azure 雲端運算、Office/Copilot AI 軟體與作業系統全球龍頭"),
    "AMZN": ("雲端／電商", "亞馬遜，全球最大 AWS 雲端基礎架構與電商物流巨頭"),
    "GOOGL": ("雲端／AI", "Alphabet，Google 搜尋、YouTube、GCP 雲端與 Gemini AI 平台巨頭"),
    "META": ("社群／AI", "Meta，Facebook/Instagram/WhatsApp 社群廣告與大型開源 AI 模型巨頭"),
    "AAPL": ("消費電子", "蘋果，iPhone/Mac/iPad 硬體生態系與雲端訂閱服務全球龍頭"),
    "TSLA": ("電動車／機器人", "特斯拉，電動車、儲能系統（Megapack）、自動駕駛與人形機器人廠"),
    "ORCL": ("雲端／資料庫", "甲骨文，企業級資料庫軟體與 OCI AI 雲端算力基礎設施大廠"),
    "APP": ("AI 廣告軟體", "AppLovin，行動遊戲與電商 AI 精準廣告投放平台（AXON）龍頭"),
    # 🇯🇵 日股常見 AI 半導體設備／材料／旗艦龍頭
    "4004.T": ("半導體材料", "Resonac 力森諾科，全球 AI 晶片先進封裝材料、CMP 研磨液與石墨電極大廠"),
    "3697.T": ("資訊軟體服務", "SHIFT Inc.，日本軟體品質保證測試（QA）、企業系統開發與 IT 顧問龍頭"),
    "6920.T": ("半導體設備", "Lasertec 雷泰光電，全球極紫外光（EUV）光罩缺陷檢測設備獨佔龍頭"),
    "6976.T": ("被動元件", "太陽誘電（Taiyo Yuden），高階積層陶瓷電容（MLCC）、電感與通訊元件大廠"),
    "6254.T": ("半導體設備", "野村微科學，晶圓廠製程關鍵「超純水系統」設備與水處理工程龍頭"),
    "3436.T": ("半導體材料", "SUMCO 勝高，全球前二大 12 吋半導體矽晶圓製造大廠"),
    "4062.T": ("IC 載板", "Ibiden 揖斐電，AI GPU 伺服器高階 ABF IC 載板與車用陶瓷濾網龍頭"),
    "3110.T": ("玻纖材料", "日東紡（Nittobo），AI 高速 PCB／載板關鍵低介電（T-Glass）特種玻纖布龍頭"),
    "8035.T": ("半導體設備", "東京威力科創（TEL），全球前四大晶圓塗佈顯影與蝕刻設備大廠"),
    "6857.T": ("半導體測試", "愛德萬測試（Advantest），AI GPU 與 HBM 晶片自動測試設備（ATE）全球龍頭"),
    "6146.T": ("半導體設備", "DISCO 迪思科，晶圓切割機、研磨機與先進封裝減薄設備全球獨佔龍頭"),
    "7735.T": ("半導體設備", "SCREEN 網屏，全球晶圓濕式清洗設備市佔第一大廠"),
    "6526.T": ("IC 設計", "Socionext，日系客製化 SoC／先進製程 ASIC 晶片設計大廠"),
    "5801.T": ("光纖電纜", "古河電工，資料中心高速光纖電纜、銅箔與電力線纜大廠"),
    "5802.T": ("光纖／電力線", "住友電工，全球車用線束、光纖通訊電纜與高壓海底電力電纜大廠"),
    "5803.T": ("光纖電纜", "藤倉（Fujikura），AI 資料中心高密度細徑光纖纜線與熔接機龍頭"),
    "4063.T": ("半導體材料", "信越化學，全球最大半導體矽晶圓、光阻劑與 PVC 化工材料龍頭"),
    "6981.T": ("被動元件", "村田製作所（Murata），全球最大 MLCC 陶瓷電容與通訊模組龍頭"),
    "6762.T": ("電子零組件", "TDK，磁性材料、感測器、車用被動元件與微型鋰電池大廠"),
    "6758.T": ("電子／娛樂", "Sony 索尼，全球影像感測器（CMOS）龍頭與遊戲、音樂、影視娛樂集團"),
    "6501.T": ("重電／數位基建", "日立製作所，全球電網設備（Hitachi Energy）、鐵道與企業數位系統巨頭"),
    "7011.T": ("重電／國防航太", "三菱重工，燃氣渦輪發電機、核電、航太國防與大型工業機械龍頭"),
    "7203.T": ("汽車製造", "豐田汽車，全球銷量第一油電混合與乘用車製造龍頭"),
    "9984.T": ("科技投資", "軟銀集團（SoftBank），控股 Arm 與全球 AI／願景基金科技投資巨頭"),
    "9983.T": ("服飾零售", "迅銷集團（Fast Retailing），旗下擁有 UNIQLO 與 GU 全球快時尚品牌"),
}

_EN_INDUSTRY_RULES: List[Tuple[Tuple[str, ...], str]] = [
    (("semiconductor", "wafer", "gpu", "integrated circuit", "chip", "memory", "dram", "foundry"), "半導體"),
    (("optical", "photonic", "fiber", "laser", "transceiver"), "光通訊／光電"),
    (("cybersecurity", "firewall", "security software", "endpoint"), "資訊安全"),
    (("networking", "ethernet", "switch", "router", "telecommunications", "wireless", "5g"), "網通／電信"),
    (("cloud", "software", "saas", "artificial intelligence", "data analytics", "database", "it services"), "軟體／雲端服務"),
    (("data storage", "hard disk", "flash", "storage"), "資料儲存"),
    (("electric", "power", "utility", "grid", "nuclear", "renewable", "solar", "energy", "turbine"), "電力／能源"),
    (("aerospace", "defense", "military", "satellite", "aviation"), "航太／國防"),
    (("biotechnology", "pharmaceutical", "biopharma", "oncology", "therapeutic", "drug", "clinical"), "生技製藥"),
    (("medical device", "healthcare", "diagnostic", "hospital", "surgical"), "醫療器材／健康"),
    (("chemical", "materials", "polymer", "specialty chemical", "glass", "ceramic"), "化工／特用材料"),
    (("electronic component", "capacitor", "sensor", "connector", "circuit board", "pcb"), "電子零組件"),
    (("bank", "financial", "insurance", "asset management", "payment", "credit", "brokerage"), "金融／保險"),
    (("oil", "gas", "petroleum", "refining", "drilling", "pipeline"), "石油／天然氣"),
    (("mining", "gold", "copper", "steel", "aluminum", "metal"), "金屬／礦業"),
    (("automotive", "vehicle", "truck", "mobility"), "汽車／移動載具"),
    (("industrial", "machinery", "automation", "robotics", "manufacturing", "equipment"), "工業機械／自動化"),
    (("retail", "e-commerce", "consumer", "apparel", "food", "beverage", "restaurant", "cruise", "hotel"), "消費／零售觀光"),
    (("real estate", "reit", "property"), "不動產／REIT"),
]


def _infer_zh_industry(en_text: str) -> str:
    low = (en_text or "").lower()
    for keys, zh in _EN_INDUSTRY_RULES:
        if any(k in low for k in keys):
            return zh
    return "綜合產業"


def _fetch_tw_yahoo_profile(code: str, tw_market: str = "") -> Optional[Dict[str, str]]:
    """從 Yahoo 奇摩股市基本資料頁擷取台股官方繁體中文「產業類別」與「主要經營業務」。"""
    tw_num = code.split(".")[0].strip()
    syms = [f"{tw_num}.TWO", f"{tw_num}.TW"] if tw_market == "otc" else [f"{tw_num}.TW", f"{tw_num}.TWO"]
    for sym in syms:
        try:
            url = f"https://tw.stock.yahoo.com/quote/{sym}/profile"
            req = urllib.request.Request(url, headers={"User-Agent": WEB_UA})
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=7) as r:
                html = r.read().decode("utf-8", errors="ignore")
            m_ind = re.search(r"產業類別.*?<div[^>]*>([^<]{2,40})</div>", html, re.S)
            m_biz = re.search(r"主要經營業務.*?<div[^>]*>([^<]{3,450})</div>", html, re.S)
            ind = m_ind.group(1).strip() if m_ind else ""
            if ind.startswith("櫃") and len(ind) >= 3:
                ind = ind[1:]
            biz_raw = m_biz.group(1) if m_biz else ""
            if biz_raw:
                # 清理換行、編號與多餘空白，整合成緊湊易讀的一行業務簡介
                lines = [re.sub(r"^[\d一二三四五六七八九十]+[、.\s）)]+", "", ln.strip()) for ln in re.split(r"[\r\n]+", biz_raw)]
                lines = [ln.rstrip("。;；,，") for ln in lines if ln and len(ln) >= 2]
                biz = "、".join(lines)
                biz = re.sub(r"\s+", " ", biz).strip()
                if len(biz) > 68:
                    biz = biz[:66].rstrip("、,， ") + "…"
                return {"industry": ind or "台股個股", "business": biz}
        except Exception:
            continue
    return None


def _fetch_stockanalysis_profile(region: str, code: str) -> Optional[Dict[str, str]]:
    """針對美股／日股未收錄在精選字典的個股，自動抓取 StockAnalysis 公司業務簡介。"""
    reg = (region or "US").upper()
    if reg == "US":
        url = f"https://stockanalysis.com/stocks/{code.lower().replace('.', '-')}/company/"
    elif reg == "JP":
        jp_num = code.upper().replace(".T", "").strip()
        url = f"https://stockanalysis.com/quote/tyo/{jp_num}/company/"
    else:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": WEB_UA})
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=7) as r:
            html = r.read().decode("utf-8", errors="ignore")
        m_d = re.search(r'description:"(.*?)",', html)
        if not m_d:
            return None
        raw = m_d.group(1)
        # 反解 \u003C 等跳脫字元與 HTML 標籤
        try:
            txt = json.loads(f'"{raw}"')
        except Exception:
            txt = raw.replace("\\u003C", "<").replace("\\u003E", ">").replace("\\n", " ")
        txt = re.sub(r"<[^>]+>", " ", txt)
        txt = txt.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
        txt = re.sub(r"\s+", " ", txt).strip()
        if not txt:
            return None
        # 取前 1～2 句精要描述
        sents = re.split(r"(?<=[.!?])\s+", txt)
        brief = sents[0]
        if len(brief) < 65 and len(sents) > 1:
            brief = f"{brief} {sents[1]}"
        if len(brief) > 120:
            brief = brief[:118].rstrip(" ,;.") + "…"
        return {"industry": _infer_zh_industry(txt), "business": brief}
    except Exception:
        return None


def fetch_company_profile(region: str, code: str, tw_market: str = "") -> Dict[str, str]:
    """取得公司所屬產業與主營業務簡介（優先精選中文 → 台股奇摩官方資料 → 美日 StockAnalysis）。"""
    reg = (region or "TW").upper()
    norm_code = code.upper().strip()
    if reg == "JP" and not norm_code.endswith(".T") and norm_code.isdigit():
        norm_code = f"{norm_code}.T"
    c_key = f"{reg}:{norm_code}"
    if c_key in _PROFILE_MEM_CACHE:
        return _PROFILE_MEM_CACHE[c_key]

    out: Optional[Dict[str, str]] = None
    if norm_code in _CURATED_PROFILES:
        ind, biz = _CURATED_PROFILES[norm_code]
        out = {"industry": ind, "business": biz}
    elif reg == "TW":
        out = _fetch_tw_yahoo_profile(norm_code, tw_market=tw_market)
    else:
        out = _fetch_stockanalysis_profile(reg, norm_code)

    if not out:
        out = {"industry": "", "business": ""}
    _PROFILE_MEM_CACHE[c_key] = out
    return out
