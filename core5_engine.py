#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 核心五雄年線與雙動能雷達引擎 (0050 / 2330 / QQQ / SMH / AAPL)
------------------------------------------------------------------
依據 17~26 年含息還原日線實證回測打造：
1. 寬帶遲滯年線（站上 MA200 × 1.02 滿倉 100%／跌破 MA200 × 0.97 撤退）＋ 恐慌深跌抄底 50%（RSI14 ≤ 30 或距年線 ≤ -18%）
2. 月末 10 月均線（Meb Faber 經典：收盤 ≥ MA200 多方續抱／< MA200 轉現金避險）
3. 核心五雄「月度雙動能 Top-2（60% / 40%）＋ 空頭抄底」即時排名（3M + 6M 複合動能 × MA200 護盾）
4. 自動抓取即時 USD/TWD 匯率，支援前端總資金買入比例與建議股數試算。
"""

import concurrent.futures
import datetime
import time
from typing import Any, Dict, List, Optional

from market_data_engine import TZ_TAIPEI
from stock_signal_engine import (
    _fetch_twse_mis_quote,
    _fetch_yahoo_daily_candles,
    _merge_live_bar,
)

CORE5_SPECS = [
    {
        "code": "0050",
        "symbol": "0050.TW",
        "name": "元大台灣50",
        "region": "TW",
        "currency": "TWD",
        "mis_ch": "tse_0050.tw",
        "role_tag": "台股大盤核心",
        "best_rule": "寬帶年線 (+2%/-3%) ＋ 深跌抄底 50%",
        "bt_note": "16.7年 年化 +14.88%｜勝率 75%｜MDD -23.4% (Calmar 0.637)",
    },
    {
        "code": "2330",
        "symbol": "2330.TW",
        "name": "台積電",
        "region": "TW",
        "currency": "TWD",
        "mis_ch": "tse_2330.tw",
        "role_tag": "晶圓代工護國神山",
        "best_rule": "月末 10 月線 (MA200) 或寬帶年線",
        "bt_note": "25.8年 月末年線年化 +15.30%｜MDD 腰斬至 -30.6% (Calmar 0.500)",
    },
    {
        "code": "QQQ",
        "symbol": "QQQ",
        "name": "那斯達克 100 ETF",
        "region": "US",
        "currency": "USD",
        "mis_ch": "",
        "role_tag": "美股科技龍頭核心",
        "best_rule": "月末 10 月線 (MA200) 機構護盾",
        "bt_note": "26.1年 年化 +10.29% (勝死抱!)｜MDD -75.8%→-28.7% (Calmar 0.359)",
    },
    {
        "code": "SMH",
        "symbol": "SMH",
        "name": "美國半導體 ETF",
        "region": "US",
        "currency": "USD",
        "mis_ch": "",
        "role_tag": "全球 AI 算力晶片",
        "best_rule": "寬帶年線 (+2%/-3%) ＋ 深跌抄底 50%",
        "bt_note": "25.7年 年化 +13.19% (勝死抱!)｜勝率 48%｜MDD -59.4%",
    },
    {
        "code": "AAPL",
        "symbol": "AAPL",
        "name": "蘋果 Apple",
        "region": "US",
        "currency": "USD",
        "mis_ch": "",
        "role_tag": "全球現金牛消費生態",
        "best_rule": "寬帶年線 (+2%/-3%) ＋ 深跌抄底 50%",
        "bt_note": "26.1年 年化 +31.63% (勝死抱!)｜勝率 86.7%｜寬帶MDD -35.6%",
    },
]

_CORE5_CACHE: Dict[str, Any] = {"ts": 0.0, "payload": None}
_CORE5_TTL_SEC = 60.0


def _sma_series(vals: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(vals)
    s = 0.0
    for i, x in enumerate(vals):
        s += x
        if i >= period:
            s -= vals[i - period]
        if i >= period - 1:
            out[i] = s / float(period)
    return out


def _calc_rsi14_series(closes: List[float], period: int = 14) -> List[Optional[float]]:
    n = len(closes)
    out: List[Optional[float]] = [None] * n
    if n < period + 2:
        return out
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains[i] = diff
        else:
            losses[i] = -diff
    ag = sum(gains[1 : period + 1]) / float(period)
    al = sum(losses[1 : period + 1]) / float(period)
    out[period] = 100.0 if al == 0 else (100.0 - 100.0 / (1.0 + ag / al))
    for i in range(period + 1, n):
        ag = (ag * (period - 1) + gains[i]) / float(period)
        al = (al * (period - 1) + losses[i]) / float(period)
        out[i] = 100.0 if al == 0 else (100.0 - 100.0 / (1.0 + ag / al))
    return out


def _fetch_usd_twd() -> float:
    try:
        res = _fetch_yahoo_daily_candles("TWD=X", "3mo", 5)
        bars = (res or {}).get("bars") or []
        if bars and bars[-1]["close"] > 20:
            return round(float(bars[-1]["close"]), 2)
    except Exception:
        pass
    return 32.5


def _analyze_one_core(spec: Dict[str, Any], raw_chart: Optional[Dict[str, Any]], mis_q: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    bars = list((raw_chart or {}).get("bars") or [])
    is_live = False
    if bars and mis_q:
        bars, is_live = _merge_live_bar(bars, mis_q, is_index=False)

    if len(bars) < 205:
        return {
            **spec,
            "ok": False,
            "error": "日線資料不足 200 日",
        }

    closes = [b["close"] for b in bars]
    ma200_s = _sma_series(closes, 200)
    rsi14_s = _calc_rsi14_series(closes, 14)

    # Replay stateful hysteresis band (+2% buy / -3% sell) + deep dip 50% (RSI<=30 or <= -18% below MA200)
    pos = 0.0
    for i in range(200, len(bars)):
        c_i = closes[i]
        m_i = ma200_s[i]
        r_i = rsi14_s[i] if rsi14_s[i] is not None else 50.0
        if not m_i or m_i <= 0:
            continue
        deep_i = (r_i <= 30.0) or (c_i <= m_i * 0.82)
        if pos == 1.0:
            if c_i < m_i * 0.97:
                pos = 0.5 if deep_i else 0.0
        elif pos == 0.5:
            if c_i > m_i * 1.02:
                pos = 1.0
        else:
            if c_i > m_i * 1.02:
                pos = 1.0
            elif deep_i:
                pos = 0.5

    last = bars[-1]
    prev = bars[-2]
    c = last["close"]
    prev_c = prev["close"]
    chg_pct = round((c - prev_c) / prev_c * 100.0, 2) if prev_c > 0 else 0.0
    ma200 = float(ma200_s[-1])
    rsi14 = round(float(rsi14_s[-1] if rsi14_s[-1] is not None else 50.0), 1)
    buy_band = round(ma200 * 1.02, 2)
    sell_band = round(ma200 * 0.97, 2)
    dip_band = round(ma200 * 0.82, 2)
    dist_ma200_pct = round((c / ma200 - 1.0) * 100.0, 2)
    above_ma200 = bool(c >= ma200)

    ret_60d = round((c / closes[-61] - 1.0) * 100.0, 2) if len(closes) >= 61 else 0.0
    ret_126d = round((c / closes[-127] - 1.0) * 100.0, 2) if len(closes) >= 127 else 0.0
    mom_score = round(0.5 * ret_60d + 0.5 * ret_126d, 2)

    dip_rsi = rsi14 <= 30.0
    dip_ma200 = dist_ma200_pct <= -18.0
    deep_dip = dip_rsi or dip_ma200

    if pos == 1.0:
        band_status = "full"
        band_label = "🟢 滿倉 100%（站穩寬帶年線）"
        band_tone = "ok"
        if c < ma200:
            band_sub = f"略低於年線但未跌破 -3% 緩衝線（{sell_band}），續抱不洗出"
        else:
            band_sub = f"高於年線 {dist_ma200_pct:+.1f}%，距出場緩衝線 {sell_band} 仍有 {((c / sell_band) - 1) * 100:.1f}% 空間"
    elif pos == 0.5:
        band_status = "dip50"
        band_label = "💎 深跌抄底 50%（恐慌撿鑽石）"
        band_tone = "info"
        band_sub = f"已啟動年線下 50% 抄底倉（RSI {rsi14} / 距年線 {dist_ma200_pct:+.1f}%），待站回 {buy_band} 補滿 100%"
    else:
        band_status = "cash"
        band_label = "⚪ 空手避險（跌破年線 -3%）"
        band_tone = "warn"
        need_pct = round((buy_band / c - 1.0) * 100.0, 1)
        band_sub = f"保留現金避開空頭主跌段；重新站上 {buy_band}（+{need_pct}%）回買，或等 RSI≤30 / 跌破 {dip_band} 抄底 50%"

    faber_bull = above_ma200
    faber_label = "🟢 月末年線多方（≥MA200）" if faber_bull else "🔴 月末年線避險（<MA200）"
    mom_eligible = bool(above_ma200 and ret_126d > 0)

    spark_60d = [
        {"d": bars[i]["date"], "c": round(closes[i], 2), "m": round(float(ma200_s[i]), 2)}
        for i in range(max(200, len(bars) - 60), len(bars))
    ]

    return {
        **spec,
        "ok": True,
        "date": last["date"],
        "is_live": is_live,
        "close": round(c, 2),
        "prev_close": round(prev_c, 2),
        "change_pct": chg_pct,
        "ma200": round(ma200, 2),
        "buy_band": buy_band,
        "sell_band": sell_band,
        "dip_band": dip_band,
        "dist_ma200_pct": dist_ma200_pct,
        "above_ma200": above_ma200,
        "rsi14": rsi14,
        "dip_rsi": dip_rsi,
        "dip_ma200": dip_ma200,
        "deep_dip": deep_dip,
        "ret_60d": ret_60d,
        "ret_126d": ret_126d,
        "mom_score": mom_score,
        "band_weight": pos,
        "band_status": band_status,
        "band_label": band_label,
        "band_sub": band_sub,
        "band_tone": band_tone,
        "faber_bull": faber_bull,
        "faber_label": faber_label,
        "mom_eligible": mom_eligible,
        "spark_60d": spark_60d,
    }


def get_core5_radar(force: bool = False) -> Dict[str, Any]:
    now = time.time()
    if not force and _CORE5_CACHE["payload"] is not None and (now - _CORE5_CACHE["ts"]) < _CORE5_TTL_SEC:
        cached = dict(_CORE5_CACHE["payload"])
        cached["cached"] = True
        return cached

    t0 = time.time()
    mis_list = [s["mis_ch"] for s in CORE5_SPECS if s["mis_ch"]]
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        f_charts = {s["code"]: ex.submit(_fetch_yahoo_daily_candles, s["symbol"], "2y", 8) for s in CORE5_SPECS}
        f_mis = ex.submit(_fetch_twse_mis_quote, mis_list, 5)
        f_fx = ex.submit(_fetch_usd_twd)
        mis_map = f_mis.result() or {}
        usd_twd = f_fx.result()
        charts = {k: fut.result() for k, fut in f_charts.items()}

    assets: List[Dict[str, Any]] = []
    for spec in CORE5_SPECS:
        mis_q = mis_map.get(f"tse_{spec['code']}") if spec["region"] == "TW" else None
        assets.append(_analyze_one_core(spec, charts.get(spec["code"]), mis_q))

    # Rank Top-2 Dual Momentum (eligible = above MA200 AND 6M > 0, ranked by 0.5*3M + 0.5*6M)
    ok_assets = [a for a in assets if a.get("ok")]
    ok_assets.sort(key=lambda a: (1 if a["mom_eligible"] else 0, a["mom_score"]), reverse=True)

    elig = [a for a in ok_assets if a["mom_eligible"]]
    top1_code = elig[0]["code"] if len(elig) >= 1 else None
    top2_code = elig[1]["code"] if len(elig) >= 2 else None

    # Compute suggested weights inside Core-5 pool for:
    # (A) Top-2 60/40 + Bear Deep-Dip 50% (Max Return Champion: 17.7Y +23.75%, MDD -27.4%, 2022 only -7.4%)
    # (B) Independent 20% each with Band+Dip (Lowest MDD Champion: 17.7Y +21.53%, MDD -24.4%, Calmar 0.883)
    rot_used = 0.0
    for rank_idx, a in enumerate(ok_assets, 1):
        a["mom_rank"] = rank_idx
        a["ind_weight"] = round(a["band_weight"] * 0.20, 4)
        if a["code"] == top1_code:
            a["rot_weight"] = 0.60
            a["rot_role"] = "🏆 本月首選 #1（核心 60%）"
            a["rot_tone"] = "gold"
            rot_used += 0.60
        elif a["code"] == top2_code:
            a["rot_weight"] = 0.40
            a["rot_role"] = "🥈 本月次選 #2（核心 40%）"
            a["rot_tone"] = "ok"
            rot_used += 0.40
        elif a["mom_eligible"]:
            a["rot_weight"] = 0.0
            a["rot_role"] = f"⏳ 候補 #{rank_idx}（站穩年線）"
            a["rot_tone"] = "info"
        else:
            a["rot_weight"] = 0.0
            a["rot_role"] = "🔒 破年線／6月負動能（避險）"
            a["rot_tone"] = "muted"

    # Bear-market deep-dip fallback inside Top-2 60/40+Dip rule when cash remains >= 25%
    rem_cash = max(0.0, 1.0 - rot_used)
    dip_picked: List[str] = []
    if rem_cash >= 0.25:
        dips = [a for a in ok_assets if a["rot_weight"] == 0 and (a["rsi14"] <= 32.0 or a["dist_ma200_pct"] <= -15.0)]
        if dips:
            each = round(min(0.50, rem_cash) / len(dips), 4)
            for a in dips:
                a["rot_weight"] = each
                a["rot_role"] = f"💎 空頭恐慌抄底（核心 {int(round(each*100))}%）"
                a["rot_tone"] = "info"
                dip_picked.append(a["code"])
            rot_used += each * len(dips)

    above_cnt = sum(1 for a in ok_assets if a["above_ma200"])
    dip_cnt = sum(1 for a in ok_assets if a["deep_dip"])
    rot_cash_pct = round(max(0.0, 1.0 - rot_used) * 100.0, 1)
    ind_invested_pct = round(sum(a["ind_weight"] for a in ok_assets) * 100.0, 1)
    ind_cash_pct = round(max(0.0, 100.0 - ind_invested_pct), 1)

    if len(elig) >= 2:
        headline = f"🟢 雙動能全速運轉（{above_cnt}/5 檔站上年線）：本月核心五雄鎖定 #{1} {elig[0]['code']} {elig[0]['name']}（60%）＋ #{2} {elig[1]['code']} {elig[1]['name']}（40%）"
        summary_tone = "ok"
    elif len(elig) == 1:
        if dip_picked:
            headline = f"🟡 單核＋抄底模式（{above_cnt}/5 檔站上年線）：本月鎖定 #1 {elig[0]['code']} {elig[0]['name']}（60%）＋ 恐慌超跌抄底 {', '.join(dip_picked)}（{int(round((rot_used - 0.60)*100))}%）"
        else:
            headline = f"🟡 單核防禦模式（{above_cnt}/5 檔站上年線）：本月僅 {elig[0]['code']} {elig[0]['name']} 達標（60%），其餘 40% 保留現金避險"
        summary_tone = "warn"
    elif dip_picked:
        headline = f"💎 空頭恐慌抄底訊號（0/5 檔站上年線）：{', '.join(dip_picked)} 觸發超跌撿鑽石，建議先打 50% 抄底倉、50% 保留現金"
        summary_tone = "info"
    else:
        headline = f"🔒 全面空頭避險（{above_cnt}/5 檔站上年線）：五雄全數未達動能門檻且未觸及恐慌抄底線，核心資金建議 100% 停泊現金／短債"
        summary_tone = "danger"

    payload = {
        "ok": True,
        "cached": False,
        "generated_at": datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_sec": round(time.time() - t0, 2),
        "usd_twd": usd_twd,
        "summary": {
            "headline": headline,
            "tone": summary_tone,
            "above_ma200_count": above_cnt,
            "eligible_count": len(elig),
            "deep_dip_count": dip_cnt,
            "top1": top1_code,
            "top2": top2_code,
            "rot_invested_pct": round(rot_used * 100.0, 1),
            "rot_cash_pct": rot_cash_pct,
            "ind_invested_pct": ind_invested_pct,
            "ind_cash_pct": ind_cash_pct,
        },
        "assets": ok_assets,
        "allocation_presets": [
            {
                "id": "max_return",
                "name": "🚀 報酬極大化方案（核心 60% ＋ S3 衛星 40%）",
                "core_pct": 60,
                "sat_pct": 40,
                "core_mode": "rot_60_40",
                "sat_slots": 4,
                "cagr": "+26.71%",
                "mdd": "-27.0%",
                "calmar": "0.989",
                "neg_yrs": "3 / 18 年",
                "desc": "核心 60% 用「五雄雙動能 Top-2 (60%/40%)＋空頭抄底」吃滿最強龍頭；衛星 40% 分 4 格（各總資金 10%）打 MSBK S3 抓全市場飆股。16.6 年實測年化高達 +26.71%、回撤壓在 -27%！",
            },
            {
                "id": "best_calmar",
                "name": "🏆 黃金雙軌平衡（核心 70% ＋ S3 衛星 30%｜CP 值最高）",
                "core_pct": 70,
                "sat_pct": 30,
                "core_mode": "rot_60_40",
                "sat_slots": 3,
                "cagr": "+26.56%",
                "mdd": "-25.8%",
                "calmar": "1.030",
                "neg_yrs": "4 / 18 年",
                "desc": "全場風險報酬比總冠軍（Calmar 破 1.03）！核心 70% 走五雄雙動能 Top-2 (60%/40%)；衛星 30% 剛好打 3 檔 MSBK S3（各總資金 10%），報酬比單押任一邊更高、回撤卻比單押任一邊更低！",
            },
            {
                "id": "steady_core",
                "name": "🛡️ 穩健低回撤方案（五雄獨立年線 80% ＋ S3 衛星 20%）",
                "core_pct": 80,
                "sat_pct": 20,
                "core_mode": "ind_20",
                "sat_slots": 2,
                "cagr": "+22.8%",
                "mdd": "-24.0%",
                "calmar": "0.950",
                "neg_yrs": "1～2 / 18 年",
                "desc": "適合不想換股、追求極低波動者：80% 平均分給 0050/2330/QQQ/SMH/AAPL 五檔（各 16%），各自獨立守寬帶年線（+2% 買／-3% 賣＋深跌抄底 50%），18 年僅 1 年虧損；20% 撥給 2 檔 S3 衛星增添進攻彈性。",
            },
        ],
    }

    _CORE5_CACHE["ts"] = now
    _CORE5_CACHE["payload"] = payload
    return payload
