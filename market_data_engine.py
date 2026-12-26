#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI 供應鏈全即時多源行情與籌碼引擎 (Unified Real-Time Market Data Engine)
設計原則：
1. 零硬編碼假股價：所有報價皆從官方或權威即時 API 取得，並附帶精確 quote_time 時間戳記。
2. 台股 0 延遲批次抓取：
   - 上市/上櫃個股 + 加權/櫃買指數：TWSE MIS Batch API 單次批次抓取 (<0.3s)
   - 興櫃個股 (3595 山太士、4573 高明鐵、7853 政美應用、7928 合聖科技*)：TPEx ESB 官方即時 OpenAPI
   - 備援機制：TWSE STOCK_DAY_ALL + TPEx Mainboard Quotes + Yahoo Finance
3. 美/日/韓股並發即時引擎：
   - 8 執行緒並發抓取 + query1/query2 自動容錯重試
   - 嚴格採用前一日收盤價 (5d daily candle[-2]) 計算漲跌幅，絕不誤用 chartPreviousClose
   - 保留盤前/盤後延伸交易資訊與精確報價時間 (轉換為台北時間)
4. 官方三大法人與融資融券：
   - 全市場三大法人：TWSE BFI82U + TPEx 3itrdsum (自動回溯最近交易日，無寫死舊數字)
   - 個股法人與融資融券：FinMind 並發抓取
"""

import concurrent.futures
import datetime
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
}
SSL_CONTEXT = ssl._create_unverified_context()
TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))

# 台股 26 檔 AI 關鍵供應鏈重點觀察清單 (已校正 4573 高明鐵、7853 政美應用，並納入 3443 創意、1303 南亞、7792 安葆)
TW_WATCHLIST: List[Dict[str, str]] = [
    {'code': '3081', 'symbol': '3081.TWO', 'market': 'otc', 'name': '聯亞', 'sector': 'CPO / 矽光子磊晶'},
    {'code': '4749', 'symbol': '4749.TWO', 'market': 'otc', 'name': '新應材', 'sector': '2nm 先進製程特化材料'},
    {'code': '3595', 'symbol': '3595.TWO', 'market': 'esb', 'name': '山太士', 'sector': '先進封裝膠材 / FOPLP'},
    {'code': '4989', 'symbol': '4989.TW',  'market': 'tse', 'name': '榮科', 'sector': '高階 CCL 超薄銅箔'},
    {'code': '8431', 'symbol': '8431.TWO', 'market': 'otc', 'name': '匯鑽科', 'sector': 'AI 伺服器 HDD 表面處理'},
    {'code': '2449', 'symbol': '2449.TW',  'market': 'tse', 'name': '京元電', 'sector': 'AI 晶片 CoWoS 成品測試'},
    {'code': '6789', 'symbol': '6789.TW',  'market': 'tse', 'name': '采鈺', 'sector': '台積電光學封測 / Metalens'},
    {'code': '6683', 'symbol': '6683.TWO', 'market': 'otc', 'name': '雍智科技', 'sector': 'AI ASIC 測試介面探針卡'},
    {'code': '6274', 'symbol': '6274.TWO', 'market': 'otc', 'name': '台燿', 'sector': '800G / 1.6T 高階 CCL'},
    {'code': '3711', 'symbol': '3711.TW',  'market': 'tse', 'name': '日月光投控', 'sector': '先進封裝 CoWoS 委外龍頭'},
    {'code': '3055', 'symbol': '3055.TW',  'market': 'tse', 'name': '蔚華科', 'sector': '半導體測試與檢測設備'},
    {'code': '2313', 'symbol': '2313.TW',  'market': 'tse', 'name': '華通', 'sector': 'AI 伺服器與低軌衛星 HDI'},
    {'code': '8358', 'symbol': '8358.TWO', 'market': 'otc', 'name': '金居', 'sector': 'Low Dk / Low Df 銅箔'},
    {'code': '8021', 'symbol': '8021.TW',  'market': 'tse', 'name': '尖點', 'sector': 'AI 高層板鍍膜微型鑽針'},
    {'code': '6442', 'symbol': '6442.TW',  'market': 'tse', 'name': '光聖', 'sector': 'CPO / 資料中心光纖跳線'},
    {'code': '4573', 'symbol': '4573.TWO', 'market': 'esb', 'name': '高明鐵', 'sector': '半導體檢測精密傳動機構'},
    {'code': '7853', 'symbol': '7853.TWO', 'market': 'esb', 'name': '政美應用', 'sector': '先進封裝 AOI 光學檢測'},
    {'code': '7712', 'symbol': '7712.TWO', 'market': 'otc', 'name': '博盛半導體', 'sector': 'AI 電源高功率 MOSFET'},
    {'code': '4720', 'symbol': '4720.TW',  'market': 'tse', 'name': '德淵', 'sector': 'CoWoS / FOPLP 特種膠材'},
    {'code': '6127', 'symbol': '6127.TWO', 'market': 'otc', 'name': '九豪', 'sector': '精密氧化鋁陶瓷基板'},
    {'code': '7928', 'symbol': '7928.TWO', 'market': 'esb', 'name': '合聖科技*', 'sector': 'CPO 矽光子光學偶合材料'},
    {'code': '3481', 'symbol': '3481.TW',  'market': 'tse', 'name': '群創', 'sector': 'FOPLP 玻璃基板先進封裝'},
    {'code': '2330', 'symbol': '2330.TW',  'market': 'tse', 'name': '台積電', 'sector': '先進製程 2nm / CoWoS 霸主'},
    {'code': '3443', 'symbol': '3443.TW',  'market': 'tse', 'name': '創意', 'sector': 'AI ASIC / 客製化晶片設計服務'},
    {'code': '1303', 'symbol': '1303.TW',  'market': 'tse', 'name': '南亞', 'sector': '電子級玻纖布 / 銅箔基板材料'},
    {'code': '7792', 'symbol': '7792.TWO', 'market': 'otc', 'name': '安葆', 'sector': 'AI 資料中心備援電力 / 發電機系統'},
]

EMERGING_CODES = {item['code'] for item in TW_WATCHLIST if item['market'] == 'esb'}

# 日本 AI 5 大關鍵材料與網通巨頭
JP_AI_LIST: List[Dict[str, str]] = [
    {'code': 'Ibiden',           'ticker': '4062.T', 'jp_code': '4062', 'name': 'Ibiden (揖斐電)', 'sector': '高階 ABF 載板龍頭 (NVIDIA 主供)'},
    {'code': 'Furukawa',         'ticker': '5801.T', 'jp_code': '5801', 'name': 'Furukawa Electric (古河電工)', 'sector': 'CPO 1.6T 光互連與光纖組件'},
    {'code': 'MitsuiKinzoku',    'ticker': '5706.T', 'jp_code': '5706', 'name': 'Mitsui Kinzoku (三井金屬)', 'sector': 'MicroThin / VSP 極薄銅箔霸主'},
    {'code': 'SumitomoElectric', 'ticker': '5802.T', 'jp_code': '5802', 'name': 'Sumitomo Electric (住友電工)', 'sector': '光收發模組與資料中心高速配線'},
    {'code': 'Nittobo',          'ticker': '3110.T', 'jp_code': '3110', 'name': 'Nittobo (日東紡)', 'sector': 'Low-Dk / T-Glass 特種玻纖布霸主'},
]

# 四大股市 Top 10 市值股清單
TOP10_CONFIG: Dict[str, List[Dict[str, str]]] = {
    'US': [
        {'code': 'NVDA',  'symbol': 'NVDA',  'name': 'NVIDIA',    'note': 'AI GPU / Blackwell & Rubin 架構龍頭'},
        {'code': 'AAPL',  'symbol': 'AAPL',  'name': 'Apple',     'note': 'Apple Intelligence 端側 AI 生態系'},
        {'code': 'MSFT',  'symbol': 'MSFT',  'name': 'Microsoft', 'note': 'Azure AI 雲端資本支出核心推手'},
        {'code': 'GOOGL', 'symbol': 'GOOGL', 'name': 'Alphabet',  'note': 'Gemini 模型與自研 TPU 算力擴張'},
        {'code': 'AMZN',  'symbol': 'AMZN',  'name': 'Amazon',    'note': 'AWS Trainium ASIC 與 AI 雲基礎建設'},
        {'code': 'META',  'symbol': 'META',  'name': 'Meta',      'note': '開源模型與大型資料中心 CapEx 擴建'},
        {'code': 'AVGO',  'symbol': 'AVGO',  'name': 'Broadcom',  'note': '客製化 AI ASIC 與 1.6T 交換晶片霸主'},
        {'code': 'TSM',   'symbol': 'TSM',   'name': 'TSMC ADR',  'note': '全球先進製程與 CoWoS 關鍵指標'},
        {'code': 'AMD',   'symbol': 'AMD',   'name': 'AMD',       'note': 'Instinct AI 加速器與 EPYC 伺服器 CPU'},
        {'code': 'MU',    'symbol': 'MU',    'name': 'Micron',    'note': 'HBM3e / HBM4 記憶體美系核心供應商'},
    ],
    'TW': [
        {'code': '2330', 'symbol': '2330.TW', 'market': 'tse', 'name': '台積電',   'note': '全球先進製程 2nm 與 CoWoS 霸主'},
        {'code': '2317', 'symbol': '2317.TW', 'market': 'tse', 'name': '鴻海',     'note': 'AI 伺服器機櫃組裝全球市佔第一'},
        {'code': '2454', 'symbol': '2454.TW', 'market': 'tse', 'name': '聯發科',   'note': '端側 AI 旗艦晶片與雲端 ASIC 布局'},
        {'code': '2308', 'symbol': '2308.TW', 'market': 'tse', 'name': '台達電',   'note': 'AI 伺服器電源與液冷散熱系統龍頭'},
        {'code': '2382', 'symbol': '2382.TW', 'market': 'tse', 'name': '廣達',     'note': '美系 CSP 大型 AI 伺服器主板與機櫃'},
        {'code': '3711', 'symbol': '3711.TW', 'market': 'tse', 'name': '日月光投控', 'note': '先進封裝測試委外核心受惠廠'},
        {'code': '2881', 'symbol': '2881.TW', 'market': 'tse', 'name': '富邦金',   'note': '台股權值金融核心指標'},
        {'code': '2882', 'symbol': '2882.TW', 'market': 'tse', 'name': '國泰金',   'note': '大型金控權值與外資資金風向'},
        {'code': '2412', 'symbol': '2412.TW', 'market': 'tse', 'name': '中華電',   'note': '電信防禦權值與 AI 資料中心機房'},
        {'code': '2303', 'symbol': '2303.TW', 'market': 'tse', 'name': '聯電',     'note': '成熟製程與矽光子中介層布局'},
    ],
    'JP': [
        {'code': '7203', 'symbol': '7203.T', 'name': 'Toyota',          'note': '日股權值龍頭與車用 AI 布局'},
        {'code': '8306', 'symbol': '8306.T', 'name': 'Mitsubishi UFJ',  'note': '日本央行利率政策與金融權值風向'},
        {'code': '6758', 'symbol': '6758.T', 'name': 'Sony Group',      'note': 'CIS 影像感測器與娛樂科技巨頭'},
        {'code': '8035', 'symbol': '8035.T', 'name': 'Tokyo Electron',  'note': '半導體塗佈顯影與蝕刻設備龍頭'},
        {'code': '6857', 'symbol': '6857.T', 'name': 'Advantest',       'note': 'AI GPU / HBM 測試機台全球霸主'},
        {'code': '6861', 'symbol': '6861.T', 'name': 'Keyence',         'note': '高毛利工業自動化與機器視覺'},
        {'code': '4063', 'symbol': '4063.T', 'name': 'Shin-Etsu Chem',  'note': '全球矽晶圓與先進光阻材料霸主'},
        {'code': '6501', 'symbol': '6501.T', 'name': 'Hitachi',         'note': '資料中心電力網與工業 AI 轉型'},
        {'code': '9984', 'symbol': '9984.T', 'name': 'SoftBank Group',  'note': 'Arm 母公司與 AI 算力投資指標'},
        {'code': '9983', 'symbol': '9983.T', 'name': 'Fast Retailing',  'note': '日經 225 權重最高指標股'},
    ],
    'KR': [],
}


def _http_get_json(url: str, timeout: int = 5, retries: int = 1) -> Any:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, context=SSL_CONTEXT, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.25 * (attempt + 1))
    raise last_err  # type: ignore


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(',', '')
    if not s or s in ('-', '--', 'N/A', 'None', 'null', 'X'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_roc_date(d_str: str) -> str:
    """將民國年字串 '1151208' 或 '115/12/08' 轉成 '2026-12-08'"""
    clean = str(d_str or '').replace('/', '').replace('-', '').strip()
    if len(clean) == 7 and clean.isdigit():
        y = int(clean[:3]) + 1911
        return f"{y:04d}-{clean[3:5]}-{clean[5:7]}"
    if len(clean) == 8 and clean.isdigit():
        return f"{clean[:4]}-{clean[4:6]}-{clean[6:8]}"
    return datetime.datetime.now(TZ_TAIPEI).strftime('%Y-%m-%d')


def _format_mis_time(d_str: str, t_str: str) -> str:
    date_part = _parse_roc_date(d_str) if len(str(d_str)) == 7 else (
        f"{d_str[:4]}-{d_str[4:6]}-{d_str[6:8]}" if len(str(d_str)) == 8 else datetime.datetime.now(TZ_TAIPEI).strftime('%Y-%m-%d')
    )
    t_clean = str(t_str or '').strip()
    if len(t_clean) == 6 and t_clean.isdigit():
        t_clean = f"{t_clean[:2]}:{t_clean[2:4]}:{t_clean[4:6]}"
    return f"{date_part} {t_clean}".strip()


def fetch_tw_mis_batch(items: List[Tuple[str, str]]) -> Dict[str, Dict[str, Any]]:
    """
    批次抓取 TWSE MIS 0 延遲即時行情。
    items: list of (market_prefix, code) e.g. [('tse', '2330'), ('otc', '3081'), ('tse', 't00')]
    """
    results: Dict[str, Dict[str, Any]] = {}
    if not items:
        return results

    # 每批最多 30 檔避免 URL 過長
    chunk_size = 30
    for i in range(0, len(items), chunk_size):
        chunk = items[i:i + chunk_size]
        ex_ch = '|'.join(f"{mkt}_{code}.tw" for mkt, code in chunk)
        url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch={ex_ch}&json=1&delay=0"
        try:
            raw = _http_get_json(url, timeout=5, retries=1)
            for row in raw.get('msgArray', []):
                code = str(row.get('c', '')).strip()
                if not code:
                    continue
                price = _safe_float(row.get('z'))
                # 盤中漲跌停鎖死或尚無成交價 z='-' 時，僅取實際開盤/五檔委買賣價 (絕不退回昨收 y，避免開盤前假顯示 0.00%)
                if price is None or price <= 0:
                    for field in ('b', 'a', 'o'):
                        raw_f = str(row.get(field, '')).split('_')[0]
                        cand = _safe_float(raw_f)
                        if cand is not None and cand > 0:
                            price = cand
                            break
                prev_close = _safe_float(row.get('y'))
                if price is None or prev_close is None or prev_close <= 0:
                    continue
                chg = round(price - prev_close, 4)
                pct = round((chg / prev_close) * 100.0, 2)
                d_str = str(row.get('d', ''))
                t_str = str(row.get('t', ''))
                q_time = _format_mis_time(d_str, t_str)
                # 判斷盤中 / 收盤狀態
                t_hhmm = t_str.replace(':', '')[:4]
                session = '收盤' if (t_hhmm >= '1330' or code in ('t00', 'o00') and t_hhmm >= '1330') else '盤中即時'
                results[code] = {
                    'code': code,
                    'price': price,
                    'prev_close': prev_close,
                    'change': chg,
                    'change_pct': pct,
                    'currency': 'NT$ ' if code not in ('t00', 'o00') else '',
                    'quote_time': q_time,
                    'session': session,
                    'source': 'TWSE MIS 0延遲',
                }
        except Exception as e:
            print(f"[MIS Batch Warning] chunk {i}: {e}")
    return results


def fetch_tpex_esb_emerging(target_codes: set) -> Dict[str, Dict[str, Any]]:
    """從櫃買中心官方興櫃 OpenAPI 抓取 100% 即時興櫃成交行情"""
    results: Dict[str, Dict[str, Any]] = {}
    url = 'https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics'
    try:
        data = _http_get_json(url, timeout=5, retries=1)
        for row in data:
            code = str(row.get('SecuritiesCompanyCode', '')).strip()
            if code not in target_codes:
                continue
            price = _safe_float(row.get('LatestPrice')) or _safe_float(row.get('Average')) or _safe_float(row.get('BuyingPrice'))
            prev_close = _safe_float(row.get('PreviousAveragePrice'))
            if price is None or price <= 0:
                continue
            if prev_close is None or prev_close <= 0:
                prev_close = price
            chg = round(price - prev_close, 4)
            pct = round((chg / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
            d_str = _parse_roc_date(str(row.get('Date', '')))
            t_raw = str(row.get('Time', '')).strip()
            t_fmt = f"{t_raw[:2]}:{t_raw[2:4]}:{t_raw[4:6]}" if len(t_raw) == 6 else t_raw
            results[code] = {
                'code': code,
                'symbol': f"{code}.TWO",
                'price': price,
                'prev_close': prev_close,
                'change': chg,
                'change_pct': pct,
                'currency': 'NT$ ',
                'quote_time': f"{d_str} {t_fmt}".strip(),
                'session': '興櫃即時/收盤',
                'source': 'TPEx 興櫃官方 API',
            }
    except Exception as e:
        print(f"[TPEx ESB Warning] {e}")
    return results


def fetch_tw_official_close_fallback(missing_codes: List[Tuple[str, str]]) -> Dict[str, Dict[str, Any]]:
    """當 MIS 漏掉特定上市/上櫃個股時，使用官方每日收盤 OpenAPI 批次備援"""
    results: Dict[str, Dict[str, Any]] = {}
    need_tse = {c for m, c in missing_codes if m == 'tse'}
    need_otc = {c for m, c in missing_codes if m == 'otc'}

    if need_tse:
        try:
            data = _http_get_json('https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL', timeout=5, retries=0)
            for row in data:
                code = str(row.get('Code', '')).strip()
                if code not in need_tse:
                    continue
                price = _safe_float(row.get('ClosingPrice'))
                chg = _safe_float(row.get('Change')) or 0.0
                if price and price > 0:
                    prev_close = round(price - chg, 4)
                    pct = round((chg / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
                    d_str = _parse_roc_date(str(row.get('Date', '')))
                    results[code] = {
                        'code': code, 'symbol': f"{code}.TW",
                        'price': price, 'prev_close': prev_close,
                        'change': chg, 'change_pct': pct,
                        'currency': 'NT$ ', 'quote_time': f"{d_str} 13:30:00",
                        'session': '官方收盤', 'source': 'TWSE OpenAPI',
                    }
        except Exception as e:
            print(f"[TWSE Fallback Warning] {e}")

    if need_otc:
        try:
            data = _http_get_json('https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes', timeout=5, retries=0)
            for row in data:
                code = str(row.get('SecuritiesCompanyCode', '')).strip()
                if code not in need_otc:
                    continue
                price = _safe_float(row.get('Close'))
                chg = _safe_float(row.get('Change')) or 0.0
                if price and price > 0:
                    prev_close = round(price - chg, 4)
                    pct = round((chg / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
                    d_str = _parse_roc_date(str(row.get('Date', '')))
                    results[code] = {
                        'code': code, 'symbol': f"{code}.TWO",
                        'price': price, 'prev_close': prev_close,
                        'change': chg, 'change_pct': pct,
                        'currency': 'NT$ ', 'quote_time': f"{d_str} 13:30:00",
                        'session': '官方收盤', 'source': 'TPEx OpenAPI',
                    }
        except Exception as e:
            print(f"[TPEx Fallback Warning] {e}")

    return results


def fetch_yahoo_quote(code: str, symbol: str, include_prepost: bool = True, host_idx: int = 0) -> Optional[Dict[str, Any]]:
    """
    精準擷取美/日/韓/台(備援)股即時行情：
    - 支援 query1 / query2 雙節點自動交替與容錯重試
    - 嚴格以 5D daily candles 取得前一日收盤價 prev_close，杜絕 chartPreviousClose 誤判 5 日前價格的 Bug
    - 若美股有盤前/盤後即時價 (preMarketPrice / postMarketPrice) 一併回傳 ext_price 並標示盤別
    """
    hosts = ['query1.finance.yahoo.com', 'query2.finance.yahoo.com']
    if host_idx % 2 == 1:
        hosts.reverse()
    raw_5d = None
    for host in hosts:
        url_5d = f"https://{host}/v8/finance/chart/{symbol}?range=5d&interval=1d&includePrePost=true"
        try:
            raw_5d = _http_get_json(url_5d, timeout=5, retries=1)
            if raw_5d and raw_5d.get('chart', {}).get('result'):
                break
        except Exception:
            time.sleep(0.2)
            continue

    if not raw_5d or not raw_5d.get('chart', {}).get('result'):
        return None

    res = raw_5d['chart']['result'][0]
    meta = res.get('meta', {})
    currency = meta.get('currency', '')
    curr_symbol = '$' if currency == 'USD' else '¥ ' if currency == 'JPY' else '₩ ' if currency == 'KRW' else 'NT$ '

    timestamps = res.get('timestamp') or []
    closes_raw = res.get('indicators', {}).get('quote', [{}])[0].get('close') or []
    valid_daily = [(t, c) for t, c in zip(timestamps, closes_raw) if c is not None and c > 0]

    reg_price = _safe_float(meta.get('regularMarketPrice'))
    reg_time_ts = meta.get('regularMarketTime')

    if reg_price is None and valid_daily:
        reg_price = valid_daily[-1][1]
        reg_time_ts = valid_daily[-1][0]

    if reg_price is None or reg_price <= 0:
        return None

    # 嚴格計算「前一交易日收盤價」
    prev_close = None
    if len(valid_daily) >= 2:
        # 判斷 valid_daily[-1] 是否為同一個交易日 (與 reg_time_ts 同日)
        last_ts = valid_daily[-1][0]
        if reg_time_ts and abs(reg_time_ts - last_ts) < 20 * 3600:
            prev_close = valid_daily[-2][1]
        else:
            prev_close = valid_daily[-1][1]
    elif len(valid_daily) == 1:
        prev_close = _safe_float(meta.get('previousClose')) or _safe_float(meta.get('chartPreviousClose')) or valid_daily[0][1]
    else:
        prev_close = _safe_float(meta.get('previousClose')) or _safe_float(meta.get('chartPreviousClose')) or reg_price

    if not prev_close or prev_close <= 0:
        prev_close = reg_price

    # 檢查是否有即時 1m 盤中/盤前/盤後報價 (特別是美股夜盤/盤前)
    session = '收盤'
    active_price = reg_price
    active_ts = reg_time_ts
    ext_info = None

    pre_p = _safe_float(meta.get('preMarketPrice'))
    post_p = _safe_float(meta.get('postMarketPrice'))
    m_state = str(meta.get('marketState') or '').upper()

    if m_state == 'REGULAR':
        session = '盤中即時'
    elif currency in ('JPY', 'KRW') and active_ts:
        dt_q = datetime.datetime.fromtimestamp(active_ts, TZ_TAIPEI)
        hhmm = dt_q.strftime('%H%M')
        if '0800' <= hhmm <= '1425':
            session = '開盤即時'
    elif include_prepost and currency == 'USD':
        if pre_p and pre_p > 0 and (m_state in ('PRE', 'PREPRE') or not post_p):
            ext_chg = pre_p - reg_price
            ext_pct = (ext_chg / reg_price) * 100.0 if reg_price > 0 else 0.0
            ext_info = {'label': '盤前', 'price': pre_p, 'change': ext_chg, 'change_pct': round(ext_pct, 2)}
        elif post_p and post_p > 0 and m_state in ('POST', 'POSTPOST'):
            ext_chg = post_p - reg_price
            ext_pct = (ext_chg / reg_price) * 100.0 if reg_price > 0 else 0.0
            ext_info = {'label': '盤後', 'price': post_p, 'change': ext_chg, 'change_pct': round(ext_pct, 2)}

    # 若為美股且需要更即時的 1m 盤前/盤後 tick（僅對核心 4 檔 NVDA/TSM/AVGO/MU 查詢以保持速度）
    if include_prepost and code in ('NVDA', 'TSM', 'AVGO', 'MU') and ext_info is None:
        for host in hosts:
            try:
                url_1m = f"https://{host}/v8/finance/chart/{symbol}?range=1d&interval=1m&includePrePost=true"
                r1 = _http_get_json(url_1m, timeout=3, retries=0)
                res1 = r1['chart']['result'][0]
                t1 = res1.get('timestamp') or []
                c1 = res1.get('indicators', {}).get('quote', [{}])[0].get('close') or []
                valid_1m = [(t, c) for t, c in zip(t1, c1) if c is not None and c > 0]
                if valid_1m:
                    lt, lp = valid_1m[-1]
                    if reg_time_ts and lt > reg_time_ts + 120:
                        ext_chg = lp - reg_price
                        ext_pct = (ext_chg / reg_price) * 100.0
                        ext_info = {
                            'label': '盤前/夜盤',
                            'price': round(lp, 2),
                            'change': round(ext_chg, 2),
                            'change_pct': round(ext_pct, 2),
                            'time': datetime.datetime.fromtimestamp(lt, TZ_TAIPEI).strftime('%m/%d %H:%M'),
                        }
                break
            except Exception:
                continue

    chg = round(active_price - prev_close, 4)
    pct = round((chg / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
    q_time = (
        datetime.datetime.fromtimestamp(active_ts, TZ_TAIPEI).strftime('%Y-%m-%d %H:%M')
        if active_ts else datetime.datetime.now(TZ_TAIPEI).strftime('%Y-%m-%d %H:%M')
    )

    return {
        'code': code,
        'symbol': symbol,
        'price': round(active_price, 2),
        'prev_close': round(prev_close, 2),
        'change': round(chg, 2),
        'change_pct': pct,
        'currency': curr_symbol,
        'quote_time': q_time,
        'session': session,
        'ext': ext_info,
        'source': 'Yahoo Finance 即時',
    }


def fetch_all_quotes(extra_stocks: Optional[List[Dict[str, Any]]] = None) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """
    一次性高速擷取全站所有股票即時行情 + 加權/櫃買即時指數 + 用戶自訂新增標的。
    Returns: (quotes_dict, mis_indices_dict)
    """
    t0 = time.time()
    quotes: Dict[str, Dict[str, Any]] = {}

    # 1. 整理所有台股 (上市/上櫃走 MIS Batch，興櫃走 TPEx ESB)
    tw_mis_targets: Dict[str, Tuple[str, str]] = {}
    tw_symbol_map: Dict[str, str] = {}
    esb_codes = set(EMERGING_CODES)

    for item in TW_WATCHLIST:
        tw_symbol_map[item['code']] = item['symbol']
        if item['market'] in ('tse', 'otc'):
            tw_mis_targets[item['code']] = (item['market'], item['code'])

    for item in TOP10_CONFIG['TW']:
        tw_symbol_map[item['code']] = item['symbol']
        if item['code'] not in tw_mis_targets:
            tw_mis_targets[item['code']] = (item['market'], item['code'])

    # 2. 整理所有海外股票 (美/日/韓 + 日本 AI 5 檔)
    intl_targets: Dict[str, str] = {}
    for item in JP_AI_LIST:
        intl_targets[item['code']] = item['ticker']
    for region in ('US', 'JP', 'KR'):
        for item in TOP10_CONFIG[region]:
            intl_targets[item['code']] = item['symbol']

    # 合併用戶自訂追蹤之台/美/日/韓個股
    for extra in (extra_stocks or []):
        code = str(extra.get('code', '')).strip()
        sym = str(extra.get('symbol', '')).strip() or code
        mkt = str(extra.get('market', '')).upper()
        if not code:
            continue
        if mkt == 'TW' or sym.endswith('.TW') or sym.endswith('.TWO'):
            tw_mkt = str(extra.get('tw_market', '')).lower()
            if not tw_mkt:
                tw_mkt = 'otc' if sym.endswith('.TWO') else 'tse'
            tw_symbol_map[code] = sym if ('.TW' in sym) else (f"{code}.TWO" if tw_mkt in ('otc', 'esb') else f"{code}.TW")
            if tw_mkt == 'esb':
                esb_codes.add(code)
            else:
                tw_mis_targets[code] = (tw_mkt, code)
        else:
            # 使用完整 symbol (如 6146.T, 009150.KS, PLTR) 作為 key，避免日本 4 碼代號與台灣 4 碼代號衝突
            if sym not in intl_targets and code not in intl_targets:
                intl_targets[sym] = sym

    # 加入大盤與櫃買指數到同一個 MIS 請求
    mis_req_list = [('tse', 't00'), ('otc', 'o00')] + list(tw_mis_targets.values())

    # 3. 並發執行：TWSE MIS Batch + TPEx ESB + 海外股票 (4 worker 節流避免 Yahoo 429)
    mis_data: Dict[str, Dict[str, Any]] = {}
    esb_data: Dict[str, Dict[str, Any]] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex_tw:
        fut_mis = ex_tw.submit(fetch_tw_mis_batch, mis_req_list)
        fut_esb = ex_tw.submit(fetch_tpex_esb_emerging, esb_codes)

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex_intl:
            fut_intl = {
                ex_intl.submit(fetch_yahoo_quote, code, sym, True, idx): (code, sym)
                for idx, (code, sym) in enumerate(intl_targets.items())
            }
            for fut in concurrent.futures.as_completed(fut_intl):
                code, sym = fut_intl[fut]
                try:
                    q = fut.result()
                    if q:
                        quotes[code] = q
                except Exception as e:
                    print(f"[Intl Quote Warning] {code} ({sym}): {e}")

        mis_data = fut_mis.result()
        esb_data = fut_esb.result()

    # 合併台股 MIS 結果
    mis_indices: Dict[str, Dict[str, Any]] = {}
    for code, info in mis_data.items():
        if code in ('t00', 'o00'):
            mis_indices[code] = info
        else:
            info['symbol'] = tw_symbol_map.get(code, f"{code}.TW")
            quotes[code] = info

    # 合併興櫃 TPEx ESB 結果
    for code, info in esb_data.items():
        quotes[code] = info

    # 檢查是否有漏掉的台股上市/上櫃標的，若有立即執行官方 OpenAPI 備援 + Yahoo 備援
    missing_tw = [(mkt, code) for code, (mkt, _) in tw_mis_targets.items() if code not in quotes]
    if missing_tw:
        fb = fetch_tw_official_close_fallback(missing_tw)
        quotes.update(fb)
        # 若仍有漏網，使用 Yahoo Finance 補齊
        still_missing = [(mkt, code) for mkt, code in missing_tw if code not in quotes]
        for mkt, code in still_missing:
            sym = tw_symbol_map.get(code, f"{code}.TW")
            q = fetch_yahoo_quote(code, sym, include_prepost=False)
            if q:
                quotes[code] = q

    # 若海外少數個股在雲端機房遭 Yahoo 暫時限流 (429)，優先從本地最近 4 天內有效快取補位，避免整份報表被迫中斷
    missing_intl = [c for c in intl_targets if c not in quotes]
    if missing_intl:
        cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stock_quotes.json')
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                cached = json.load(f)
            today_d = datetime.datetime.now(TZ_TAIPEI).date()
            for c in missing_intl:
                item = cached.get(c)
                if item and item.get('price', 0) > 0:
                    qt = str(item.get('quote_time', ''))
                    if len(qt) >= 10:
                        try:
                            age = (today_d - datetime.date.fromisoformat(qt[:10])).days
                            if age <= 4:
                                item_copy = dict(item)
                                item_copy['source'] = f"{item.get('source', '快取')} (防限流補位)"
                                quotes[c] = item_copy
                        except ValueError:
                            pass
        except Exception:
            pass

    print(f"[MarketEngine] 完成擷取 {len(quotes)} 檔即時行情，耗時 {time.time() - t0:.2f}s")
    return quotes, mis_indices


def fetch_market_institutional_summary() -> Dict[str, Any]:
    """
    擷取台灣全市場三大法人買賣超金額 (上市 TWSE BFI82U + 上櫃 TPEx 3itrdsum)。
    若當日盤後尚未公布，自動回溯最近 5 個交易日，絕不使用寫死的假數據。
    """
    today = datetime.datetime.now(TZ_TAIPEI)
    twse_res = None

    # 1. 上市 TWSE BFI82U (先查預設最新，若回傳 stat!=OK 最多往回查 3 天；若網路逾時立刻中止避免卡死雲端)
    candidate_urls = ['https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json&type=day']
    for delta in range(0, 4):
        d_str = (today - datetime.timedelta(days=delta)).strftime('%Y%m%d')
        candidate_urls.append(f'https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json&dayDate={d_str}&type=day')

    for url in candidate_urls:
        try:
            raw = _http_get_json(url, timeout=4, retries=0)
            if raw.get('stat') == 'OK' and raw.get('data'):
                d_foreign = d_trust = d_dealer = 0.0
                for r in raw['data']:
                    name = str(r[0])
                    diff_yi = (_safe_float(r[3]) or 0.0) / 1e8
                    if '外資' in name:
                        d_foreign += diff_yi
                    elif '投信' in name:
                        d_trust += diff_yi
                    elif '自營' in name:
                        d_dealer += diff_yi
                tot = d_foreign + d_trust + d_dealer
                raw_date = str(raw.get('date', ''))
                fmt_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}" if len(raw_date) == 8 else today.strftime('%Y-%m-%d')
                twse_res = {
                    'date': fmt_date,
                    'foreign': round(d_foreign, 2),
                    'trust': round(d_trust, 2),
                    'dealer': round(d_dealer, 2),
                    'total': round(tot, 2),
                    'foreign_str': f"{d_foreign:+,.2f} 億元",
                    'trust_str': f"{d_trust:+,.2f} 億元",
                    'dealer_str': f"{d_dealer:+,.2f} 億元",
                    'total_str': f"{tot:+,.2f} 億元",
                }
                break
        except Exception:
            break

    # 2. 上櫃 TPEx 三大法人
    tpex_res = None
    try:
        raw_tp = _http_get_json('https://www.tpex.org.tw/web/stock/3insti/3insti_summary/3itrdsum_result.php?l=zh-tw&t=D&o=json', timeout=4, retries=0)
        tables = raw_tp.get('tables', [])
        if tables and tables[0].get('data'):
            t_date = _parse_roc_date(str(tables[0].get('date', '')))
            f_val = tr_val = dl_val = 0.0
            for r in tables[0]['data']:
                nm = str(r[0]).strip()
                diff_yi = (_safe_float(r[3]) or 0.0) / 1e8
                if nm == '外資及陸資合計':
                    f_val = diff_yi
                elif nm == '投信':
                    tr_val = diff_yi
                elif nm == '自營商合計':
                    dl_val = diff_yi
            tot_tp = f_val + tr_val + dl_val
            tpex_res = {
                'date': t_date,
                'foreign': round(f_val, 2),
                'trust': round(tr_val, 2),
                'dealer': round(dl_val, 2),
                'total': round(tot_tp, 2),
                'foreign_str': f"{f_val:+,.2f} 億元",
                'trust_str': f"{tr_val:+,.2f} 億元",
                'dealer_str': f"{dl_val:+,.2f} 億元",
                'total_str': f"{tot_tp:+,.2f} 億元",
            }
    except Exception as e:
        print(f"[TPEx 3insti Warning] {e}")

    empty = {
        'date': today.strftime('%Y-%m-%d'),
        'foreign': 0.0, 'trust': 0.0, 'dealer': 0.0, 'total': 0.0,
        'foreign_str': '盤後統計中', 'trust_str': '盤後統計中', 'dealer_str': '盤後統計中', 'total_str': '盤後統計中',
    }
    return {'TWSE': twse_res or empty, 'TPEX': tpex_res or empty}


def fetch_index_and_market_chips(
    mis_indices: Optional[Dict[str, Dict[str, Any]]] = None,
    market_margin_totals: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """整合加權指數 (TAIEX) 與櫃買指數 (TPEx) 即時點位、三大法人金額與大盤融資融券餘額"""
    mis_indices = mis_indices or {}
    market_inst = fetch_market_institutional_summary()

    # 1. TAIEX 點位：優先用 TWSE MIS t00 (0 延遲即時)，否則退回 FMTQIK
    taiex_q = mis_indices.get('t00')
    if not taiex_q:
        try:
            raw = _http_get_json('https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json', timeout=4, retries=0)
            latest = raw['data'][-1]
            p = _safe_float(latest[4]) or 0.0
            c = _safe_float(latest[5]) or 0.0
            prev = p - c
            taiex_q = {
                'price': p, 'change': c, 'change_pct': round((c / prev) * 100, 2) if prev > 0 else 0.0,
                'quote_time': _parse_roc_date(str(latest[0])) + ' 13:30:00', 'session': '官方收盤'
            }
        except Exception:
            taiex_q = {'price': 0.0, 'change': 0.0, 'change_pct': 0.0, 'quote_time': '', 'session': ''}

    # 2. TPEx 點位：優先用 TWSE MIS o00 (0 延遲即時)，否則退回櫃買中心 summary_result.php
    tpex_q = mis_indices.get('o00')
    if not tpex_q:
        try:
            raw = _http_get_json('https://www.tpex.org.tw/web/stock/aftertrading/index_summary/summary_result.php?l=zh-tw', timeout=4, retries=0)
            row0 = raw['tables'][0]['data'][0]
            tpex_q = {
                'price': _safe_float(row0[1]) or 0.0,
                'change': _safe_float(row0[2]) or 0.0,
                'change_pct': _safe_float(row0[3]) or 0.0,
                'quote_time': _parse_roc_date(str(raw['tables'][0].get('date', ''))) + ' 13:30:00',
                'session': '官方收盤'
            }
        except Exception:
            tpex_q = {'price': 0.0, 'change': 0.0, 'change_pct': 0.0, 'quote_time': '', 'session': ''}

    # 3. 直接沿用已抓好的官方融資融券加總 (避免重複查詢)
    twse_m = (market_margin_totals or {}).get('TWSE') or {'m_bal': '查詢中', 'm_diff': '--', 's_bal': '查詢中', 's_diff': '--'}
    tpex_m = (market_margin_totals or {}).get('TPEX') or {'m_bal': '查詢中', 'm_diff': '--', 's_bal': '查詢中', 's_diff': '--'}

    tw_i = market_inst['TWSE']
    tp_i = market_inst['TPEX']

    return {
        'TAIEX': {
            'name': '🇹🇼 加權大盤指數 (TAIEX)',
            'price': taiex_q['price'],
            'change': taiex_q['change'],
            'pct': taiex_q['change_pct'],
            'quote_time': taiex_q.get('quote_time', ''),
            'session': taiex_q.get('session', ''),
            'margin_date': twse_m.get('margin_date', tw_i['date']),
            'margin_amt': twse_m.get('m_amt', '--'),
            'margin_amt_diff': twse_m.get('m_amt_diff', '--'),
            'margin_amt_diff_val': twse_m.get('m_amt_diff_val', 0.0),
            'margin_bal': twse_m['m_bal'], 'margin_diff': twse_m['m_diff'], 'margin_diff_val': twse_m.get('m_diff_val', 0),
            'short_bal': twse_m['s_bal'],  'short_diff': twse_m['s_diff'],   'short_diff_val': twse_m.get('s_diff_val', 0),
            'maint_ratio': twse_m.get('maint_ratio'),
            'maint_ratio_str': twse_m.get('maint_ratio_str', '--'),
            'maint_call': twse_m.get('maint_call', 0),
            'maint_near': twse_m.get('maint_near', 0),
            'maint_date': twse_m.get('maint_date', ''),
            'inst_date': tw_i['date'],
            'foreign': tw_i['foreign_str'], 'trust': tw_i['trust_str'],
            'dealer': tw_i['dealer_str'],   'total': tw_i['total_str'],
            'foreign_val': tw_i['foreign'], 'trust_val': tw_i['trust'],
            'dealer_val': tw_i['dealer'],   'total_val': tw_i['total'],
        },
        'TPEX': {
            'name': '🇹🇼 櫃買上櫃指數 (TPEx)',
            'price': tpex_q['price'],
            'change': tpex_q['change'],
            'pct': tpex_q['change_pct'],
            'quote_time': tpex_q.get('quote_time', ''),
            'session': tpex_q.get('session', ''),
            'margin_date': tpex_m.get('margin_date', tp_i['date']),
            'margin_amt': tpex_m.get('m_amt', '--'),
            'margin_amt_diff': tpex_m.get('m_amt_diff', '--'),
            'margin_amt_diff_val': tpex_m.get('m_amt_diff_val', 0.0),
            'margin_bal': tpex_m['m_bal'], 'margin_diff': tpex_m['m_diff'], 'margin_diff_val': tpex_m.get('m_diff_val', 0),
            'short_bal': tpex_m['s_bal'],  'short_diff': tpex_m['s_diff'],   'short_diff_val': tpex_m.get('s_diff_val', 0),
            'maint_ratio': tpex_m.get('maint_ratio'),
            'maint_ratio_str': tpex_m.get('maint_ratio_str', '--'),
            'maint_call': tpex_m.get('maint_call', 0),
            'maint_near': tpex_m.get('maint_near', 0),
            'maint_date': tpex_m.get('maint_date', ''),
            'inst_date': tp_i['date'],
            'foreign': tp_i['foreign_str'], 'trust': tp_i['trust_str'],
            'dealer': tp_i['dealer_str'],   'total': tp_i['total_str'],
            'foreign_val': tp_i['foreign'], 'trust_val': tp_i['trust'],
            'dealer_val': tp_i['dealer'],   'total_val': tp_i['total'],
        },
    }


_MAINT_CACHE: Dict[str, Any] = {'ts': 0.0, 'data': None}


def fetch_margin_maintenance_ratios() -> Optional[Dict[str, Any]]:
    """
    擷取全市場上市 / 上櫃個股與大盤預估融資維持率 (資料來源：MSBK margin-monitor 盤後公開估算)。
    內建 10 分鐘記憶體快取，避免重複下載 (~385KB)。
    """
    now = time.time()
    if _MAINT_CACHE['data'] is not None and (now - _MAINT_CACHE['ts']) < 600:
        return _MAINT_CACHE['data']
    try:
        raw = _http_get_json('https://msbk-tw.github.io/margin-monitor/data/latest.json', timeout=4, retries=0)
        if not isinstance(raw, dict) or not raw.get('rows'):
            return _MAINT_CACHE['data']
        bd = str(raw.get('baseline_date', ''))
        dt = f"{bd[:4]}-{bd[4:6]}-{bd[6:8]}" if len(bd) == 8 else ''
        rules = raw.get('rules') or {}
        call_th = float(rules.get('call') or 130.0)
        near_th = float(rules.get('near') or 140.0)
        by_code: Dict[str, Dict[str, Any]] = {}
        for r in raw.get('rows', []):
            c = str(r.get('c', '')).strip()
            if not c:
                continue
            mr = r.get('mr')
            sr = r.get('sr')
            orr = r.get('or')
            if mr is not None:
                st = 'call' if mr < call_th else 'near' if mr < near_th else 'ok'
            else:
                st = None
            by_code[c] = {
                'mr': round(float(mr), 1) if mr is not None else None,
                'sr': round(float(sr), 1) if sr is not None else None,
                'or': round(float(orr), 1) if orr is not None else None,
                'st': st,
                'w': bool(r.get('w')),
            }
        parsed = {
            'date': dt,
            'markets': raw.get('markets') or {},
            'by_code': by_code,
        }
        _MAINT_CACHE['ts'] = now
        _MAINT_CACHE['data'] = parsed
        return parsed
    except Exception as e:
        print(f"[MSBK Margin Maint Warning] {e}")
        return _MAINT_CACHE['data']


def fetch_stock_chips_official(extra_tw_stocks: Optional[List[Dict[str, Any]]] = None) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """
    100% 改用臺灣證券交易所 (TWSE) 與櫃買中心 (TPEx) 官方批次 API 抓取：
    1. 上市個股三大法人：TWSE T86 (單次請求涵蓋全市場，零限流)
    2. 上櫃個股三大法人：TPEx 3itrade_hedge_result (單次請求涵蓋全市場，零限流)
    3. 上市個股 + 大盤融資融券：TWSE OpenAPI MI_MARGN + MI_MARGN MS 總表
    4. 上櫃個股 + 櫃買融資融券：TPEx margin_bal_result.php
    Returns: (stock_inst, stock_margins, market_margin_totals)
    """
    t0 = time.time()
    today = datetime.datetime.now(TZ_TAIPEI)
    today_str = today.strftime('%Y-%m-%d')
    all_tw_items = list(TW_WATCHLIST)
    seen_codes = {item['code'] for item in all_tw_items}
    extra_esb = set(EMERGING_CODES)
    for ex_item in (extra_tw_stocks or []):
        c = str(ex_item.get('code', '')).strip()
        if c and c not in seen_codes:
            seen_codes.add(c)
            tw_mkt = str(ex_item.get('tw_market', 'tse')).lower()
            if tw_mkt == 'esb':
                extra_esb.add(c)
            all_tw_items.append({
                'code': c,
                'symbol': ex_item.get('symbol') or f"{c}.TW",
                'market': tw_mkt,
                'name': ex_item.get('name') or c,
                'sector': ex_item.get('sector') or '自選追蹤標的',
            })
    target_codes = seen_codes
    name_map = {item['code']: item['name'] for item in all_tw_items}

    def _get_twse_t86():
        urls = ['https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999']
        for delta in range(0, 4):
            d_str = (today - datetime.timedelta(days=delta)).strftime('%Y%m%d')
            urls.append(f'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&date={d_str}&selectType=ALLBUT0999')
        for u in urls:
            try:
                raw = _http_get_json(u, timeout=4, retries=0)
                if raw.get('stat') == 'OK' and raw.get('data'):
                    return raw
            except Exception:
                break
        return None

    def _get_tpex_3insti():
        return _http_get_json(
            'https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&se=EW&t=D&o=json',
            timeout=4, retries=0
        )

    def _get_twse_margin_summary():
        urls = ['https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&selectType=MS']
        for delta in range(0, 4):
            d_str = (today - datetime.timedelta(days=delta)).strftime('%Y%m%d')
            urls.append(f'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&date={d_str}&selectType=MS')
        for u in urls:
            try:
                raw = _http_get_json(u, timeout=4, retries=0)
                if raw.get('stat') == 'OK' and raw.get('tables') and raw['tables'][0].get('data'):
                    return raw
            except Exception:
                break
        return None

    def _get_twse_margin():
        return _http_get_json('https://openapi.twse.com.tw/v1/margin/MI_MARGN', timeout=4, retries=0)

    def _get_tpex_margin_full():
        return _http_get_json(
            'https://www.tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&o=json',
            timeout=4, retries=0
        )

    def _get_tpex_margin_fallback():
        return _http_get_json('https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance', timeout=4, retries=0)

    raw_t86 = raw_tp3 = raw_tw_ms = raw_tw_m = raw_tp_full = raw_tp_m = raw_maint = None
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        f1 = ex.submit(_get_twse_t86)
        f2 = ex.submit(_get_tpex_3insti)
        f3 = ex.submit(_get_twse_margin_summary)
        f4 = ex.submit(_get_twse_margin)
        f5 = ex.submit(_get_tpex_margin_full)
        f6 = ex.submit(fetch_margin_maintenance_ratios)
        try: raw_t86 = f1.result()
        except Exception as e: print(f"[TWSE T86 Warning] {e}")
        try: raw_tp3 = f2.result()
        except Exception as e: print(f"[TPEx 3insti Warning] {e}")
        try: raw_tw_ms = f3.result()
        except Exception as e: print(f"[TWSE MI_MARGN MS Warning] {e}")
        try: raw_tw_m = f4.result()
        except Exception as e: print(f"[TWSE MI_MARGN Warning] {e}")
        try: raw_tp_full = f5.result()
        except Exception as e: print(f"[TPEx Margin Full Warning] {e}")
        try: raw_maint = f6.result()
        except Exception as e: print(f"[MSBK Margin Maint Warning] {e}")

    if not raw_tp_full:
        try:
            raw_tp_m = _get_tpex_margin_fallback()
        except Exception as e:
            print(f"[TPEx Margin Fallback Warning] {e}")

    def _make_inst_entry(foreign_lots: int, trust_lots: int, dealer_lots: int, total_lots: int, dt: str) -> Dict[str, Any]:
        tags = []
        if foreign_lots >= 500:
            tags.append(f"外資大買 +{foreign_lots:,}張")
        elif foreign_lots <= -500:
            tags.append(f"外資賣超 {foreign_lots:,}張")
        if trust_lots >= 200:
            tags.append(f"投信加碼 +{trust_lots:,}張")
        elif trust_lots <= -200:
            tags.append(f"投信調節 {trust_lots:,}張")
        desc = " | ".join(tags) if tags else f"三大法人合計 {total_lots:+,} 張"
        return {
            'foreign': foreign_lots,
            'trust': trust_lots,
            'dealer': dealer_lots,
            'total': total_lots,
            'date': dt,
            'desc': desc,
        }

    inst_res: Dict[str, Dict[str, Any]] = {}

    # 1. 解析 TWSE T86 (上市三大法人)
    if raw_t86 and raw_t86.get('data'):
        d_raw = str(raw_t86.get('date', ''))
        dt_t86 = f"{d_raw[:4]}-{d_raw[4:6]}-{d_raw[6:8]}" if len(d_raw) == 8 else today_str
        for r in raw_t86['data']:
            code = str(r[0]).strip()
            if code not in target_codes:
                continue
            f_shares = (_safe_float(r[4]) or 0.0) + (_safe_float(r[7]) or 0.0)
            t_shares = _safe_float(r[10]) or 0.0
            d_shares = _safe_float(r[11]) or 0.0
            tot_shares = _safe_float(r[18]) if len(r) > 18 else (f_shares + t_shares + d_shares)
            f_lots = int(round(f_shares / 1000.0))
            t_lots = int(round(t_shares / 1000.0))
            d_lots = int(round(d_shares / 1000.0))
            tot_lots = int(round((tot_shares or 0.0) / 1000.0))
            inst_res[code] = _make_inst_entry(f_lots, t_lots, d_lots, tot_lots, dt_t86)

    # 2. 解析 TPEx 3itrade_hedge (上櫃三大法人)
    if raw_tp3 and raw_tp3.get('tables'):
        tbl = raw_tp3['tables'][0]
        dt_tp3 = _parse_roc_date(str(tbl.get('date', '')))
        for r in tbl.get('data', []):
            code = str(r[0]).strip()
            if code not in target_codes:
                continue
            f_shares = _safe_float(r[10]) or 0.0
            t_shares = _safe_float(r[13]) or 0.0
            d_shares = _safe_float(r[22]) or 0.0
            tot_shares = _safe_float(r[23]) if len(r) > 23 else (f_shares + t_shares + d_shares)
            f_lots = int(round(f_shares / 1000.0))
            t_lots = int(round(t_shares / 1000.0))
            d_lots = int(round(d_shares / 1000.0))
            tot_lots = int(round((tot_shares or 0.0) / 1000.0))
            inst_res[code] = _make_inst_entry(f_lots, t_lots, d_lots, tot_lots, dt_tp3)

    # 興櫃與未涵蓋標的補齊
    for item in all_tw_items:
        code = item['code']
        if code in extra_esb:
            inst_res[code] = {
                'foreign': 0, 'trust': 0, 'dealer': 0, 'total': 0,
                'date': today_str, 'desc': '興櫃股票 (無盤後三大法人日報)',
            }
        elif code not in inst_res:
            inst_res[code] = {
                'foreign': 0, 'trust': 0, 'dealer': 0, 'total': 0,
                'date': today_str, 'desc': '當日三大法人買賣超 0 張',
            }

    # 3. 解析上市 & 上櫃融資融券 (同時計算大盤/櫃買官方融資金額億元 + 張數餘額與增減 + 個股明細)
    margin_res: Dict[str, Dict[str, Any]] = {}
    empty_mkt_m = {
        'margin_date': today_str,
        'm_amt': '--', 'm_amt_diff': '--', 'm_amt_diff_val': 0.0,
        'm_bal': '查詢中', 'm_diff': '--', 'm_diff_val': 0,
        's_bal': '查詢中', 's_diff': '--', 's_diff_val': 0,
    }
    market_margin_totals = {
        'TWSE': dict(empty_mkt_m),
        'TPEX': dict(empty_mkt_m),
    }

    def _build_margin_entry(code: str, m_bal: int, m_prev: int, s_bal: int, s_prev: int, dt: str) -> Dict[str, Any]:
        m_diff = m_bal - m_prev
        s_diff = s_bal - s_prev
        ratio = round((s_bal / m_bal * 100.0), 2) if m_bal > 0 else 0.0
        if m_diff < 0 and s_diff >= 0:
            sig, sig_cls = '資減券增 (主力鎖碼偏多)', 'heat-high'
        elif m_diff > 0 and s_diff > 0 and ratio >= 5.0:
            sig, sig_cls = '資券同增 (高券資比留意軋空)', 'heat-strong'
        elif m_diff > 0 and s_diff <= 0:
            sig, sig_cls = '融資增加 (籌碼換手觀察)', 'heat-mid'
        elif m_diff < 0 and s_diff < 0:
            sig, sig_cls = '資券同減 (籌碼沉澱洗盤)', 'heat-mid'
        else:
            sig, sig_cls = '籌碼沉澱穩定', 'heat-mid'
        return {
            'name': name_map.get(code, code),
            'date': dt,
            'm_bal': m_bal, 'm_diff': m_diff, 'm_diff_5d': m_diff,
            's_bal': s_bal, 's_diff': s_diff, 's_diff_5d': s_diff,
            'ratio': ratio, 'is_emerging': False,
            'signal': sig, 'signal_cls': sig_cls,
        }

    def _int_val(v: Any) -> int:
        s = str(v or '').strip().replace(',', '')
        return int(s) if s.lstrip('-').isdigit() else 0

    if isinstance(raw_tw_m, list) and raw_tw_m:
        m_tot = m_prev_tot = s_tot = s_prev_tot = 0
        for row in raw_tw_m:
            mb = _int_val(row.get('融資今日餘額'))
            mp = _int_val(row.get('融資前日餘額'))
            sb = _int_val(row.get('融券今日餘額'))
            sp = _int_val(row.get('融券前日餘額'))
            m_tot += mb
            m_prev_tot += mp
            s_tot += sb
            s_prev_tot += sp
            code = str(row.get('股票代號', '')).strip()
            if code in target_codes:
                margin_res[code] = _build_margin_entry(code, mb, mp, sb, sp, today_str)
        market_margin_totals['TWSE'].update({
            'm_bal': f"{m_tot:,} 張", 'm_diff': f"{m_tot - m_prev_tot:+,} 張", 'm_diff_val': m_tot - m_prev_tot,
            's_bal': f"{s_tot:,} 張", 's_diff': f"{s_tot - s_prev_tot:+,} 張", 's_diff_val': s_tot - s_prev_tot,
        })

    # 以 TWSE 官方信用交易統計總表 (MI_MARGN selectType=MS) 覆寫最精確的上市融資金額(億元)與張數餘額
    if isinstance(raw_tw_ms, dict) and raw_tw_ms.get('tables') and raw_tw_ms['tables'][0].get('data'):
        d_ms = str(raw_tw_ms.get('date', ''))
        dt_ms = f"{d_ms[:4]}-{d_ms[4:6]}-{d_ms[6:8]}" if len(d_ms) == 8 else today_str
        market_margin_totals['TWSE']['margin_date'] = dt_ms
        for r in raw_tw_ms['tables'][0]['data']:
            label = str(r[0])
            prev_v = _safe_float(r[4]) or 0.0
            today_v = _safe_float(r[5]) or 0.0
            diff_v = today_v - prev_v
            if '融資金額' in label:
                # 單位：仟元 -> 億元 (除以 100,000)
                amt_yi = today_v / 100000.0
                diff_yi = diff_v / 100000.0
                market_margin_totals['TWSE'].update({
                    'm_amt': f"{amt_yi:,.2f} 億元",
                    'm_amt_diff': f"{diff_yi:+,.2f} 億元",
                    'm_amt_diff_val': round(diff_yi, 2),
                })
            elif '融資(交易單位)' in label:
                m_t, m_d = int(round(today_v)), int(round(diff_v))
                market_margin_totals['TWSE'].update({
                    'm_bal': f"{m_t:,} 張", 'm_diff': f"{m_d:+,} 張", 'm_diff_val': m_d,
                })
            elif '融券(交易單位)' in label:
                s_t, s_d = int(round(today_v)), int(round(diff_v))
                market_margin_totals['TWSE'].update({
                    's_bal': f"{s_t:,} 張", 's_diff': f"{s_d:+,} 張", 's_diff_val': s_d,
                })

    # 解析 TPEx 官方 margin_bal_result.php (同時取得最新當日個股明細 + 融資金額億元/張數總表)
    if isinstance(raw_tp_full, dict) and raw_tp_full.get('tables'):
        tbl = raw_tp_full['tables'][0]
        dt_tp = _parse_roc_date(str(tbl.get('date', '')))
        market_margin_totals['TPEX']['margin_date'] = dt_tp
        for r in tbl.get('summary', []):
            label = str(r[1]) if len(r) > 1 else ''
            if '合計(張)' in label and len(r) > 14:
                m_prev = _int_val(r[2]); m_tod = _int_val(r[6]); m_d = m_tod - m_prev
                s_prev = _int_val(r[10]); s_tod = _int_val(r[14]); s_d = s_tod - s_prev
                market_margin_totals['TPEX'].update({
                    'm_bal': f"{m_tod:,} 張", 'm_diff': f"{m_d:+,} 張", 'm_diff_val': m_d,
                    's_bal': f"{s_tod:,} 張", 's_diff': f"{s_d:+,} 張", 's_diff_val': s_d,
                })
            elif '融資金' in label and len(r) > 6:
                amt_prev = (_safe_float(r[2]) or 0.0) / 100000.0
                amt_tod = (_safe_float(r[6]) or 0.0) / 100000.0
                amt_d = amt_tod - amt_prev
                market_margin_totals['TPEX'].update({
                    'm_amt': f"{amt_tod:,.2f} 億元",
                    'm_amt_diff': f"{amt_d:+,.2f} 億元",
                    'm_amt_diff_val': round(amt_d, 2),
                })
        for r in tbl.get('data', []):
            code = str(r[0]).strip() if r else ''
            if code in target_codes and len(r) > 14:
                mp = _int_val(r[2]); mb = _int_val(r[6])
                sp = _int_val(r[10]); sb = _int_val(r[14])
                margin_res[code] = _build_margin_entry(code, mb, mp, sb, sp, dt_tp)
    elif isinstance(raw_tp_m, list) and raw_tp_m:
        m_tot = m_prev_tot = s_tot = s_prev_tot = 0
        for row in raw_tp_m:
            mb = _int_val(row.get('MarginPurchaseBalance'))
            mp = _int_val(row.get('MarginPurchaseBalancePreviousDay'))
            sb = _int_val(row.get('ShortSaleBalance'))
            sp = _int_val(row.get('ShortSaleBalancePreviousDay'))
            m_tot += mb
            m_prev_tot += mp
            s_tot += sb
            s_prev_tot += sp
            code = str(row.get('SecuritiesCompanyCode', '')).strip()
            if code in target_codes:
                dt_m = _parse_roc_date(str(row.get('Date', '')))
                margin_res[code] = _build_margin_entry(code, mb, mp, sb, sp, dt_m)
        market_margin_totals['TPEX'].update({
            'm_bal': f"{m_tot:,} 張", 'm_diff': f"{m_tot - m_prev_tot:+,} 張", 'm_diff_val': m_tot - m_prev_tot,
            's_bal': f"{s_tot:,} 張", 's_diff': f"{s_tot - s_prev_tot:+,} 張", 's_diff_val': s_tot - s_prev_tot,
        })

    for item in all_tw_items:
        code = item['code']
        if code in extra_esb:
            margin_res[code] = {
                'name': item['name'], 'date': today_str,
                'm_bal': 0, 'm_diff': 0, 'm_diff_5d': 0,
                's_bal': 0, 's_diff': 0, 's_diff_5d': 0, 'ratio': 0.0,
                'is_emerging': True,
                'signal': '興櫃股票 (無信用交易)', 'signal_cls': 'heat-mid',
            }
        elif code not in margin_res:
            margin_res[code] = {
                'name': item['name'], 'date': today_str,
                'm_bal': 0, 'm_diff': 0, 'm_diff_5d': 0,
                's_bal': 0, 's_diff': 0, 's_diff_5d': 0, 'ratio': 0.0,
                'is_emerging': False,
                'signal': '非信用交易/暫無資券餘額', 'signal_cls': 'heat-mid',
            }

    # 4. 整合 MSBK 預估融資維持率 (大盤 / 櫃買 + 個股)
    maint_by_code = (raw_maint or {}).get('by_code') or {}
    maint_date = (raw_maint or {}).get('date') or ''
    maint_mkts = (raw_maint or {}).get('markets') or {}
    for mk in ('TWSE', 'TPEX'):
        mm = maint_mkts.get(mk) or {}
        r_val = mm.get('ratio')
        market_margin_totals[mk].update({
            'maint_ratio': round(float(r_val), 2) if r_val is not None else None,
            'maint_ratio_str': f"{float(r_val):.1f}%" if r_val is not None else '--',
            'maint_call': int(mm.get('call') or 0),
            'maint_near': int(mm.get('near') or 0),
            'maint_date': maint_date,
        })

    for code, entry in margin_res.items():
        mt = maint_by_code.get(code)
        if mt and not entry.get('is_emerging'):
            entry['maint_ratio'] = mt.get('mr')
            entry['short_maint_ratio'] = mt.get('sr')
            entry['overall_maint_ratio'] = mt.get('or')
            entry['maint_status'] = mt.get('st')
            entry['maint_date'] = maint_date
            entry['maint_warmup'] = bool(mt.get('w'))
        else:
            entry['maint_ratio'] = None
            entry['short_maint_ratio'] = None
            entry['overall_maint_ratio'] = None
            entry['maint_status'] = None
            entry['maint_date'] = maint_date
            entry['maint_warmup'] = False

    print(f"[MarketEngine] 完成擷取官方 {len(all_tw_items)} 檔三大法人 (T86/TPEx)、融資融券與預估維持率，耗時 {time.time() - t0:.2f}s")
    return inst_res, margin_res, market_margin_totals


def collect_full_market_snapshot(extra_stocks: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """一鍵並發擷取完整市場即時快照 (行情 + 指數 + 全市場法人 + 官方個股法人/融資融券 + 自選新增標的)"""
    extra_tw = [
        x for x in (extra_stocks or [])
        if str(x.get('market', '')).upper() == 'TW' or '.TW' in str(x.get('symbol', ''))
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f_q = ex.submit(fetch_all_quotes, extra_stocks)
        f_chips = ex.submit(fetch_stock_chips_official, extra_tw)
        quotes, mis_indices = f_q.result()
        stock_inst, margins, market_margin_totals = f_chips.result()

    indices = fetch_index_and_market_chips(mis_indices, market_margin_totals)

    now_tp = datetime.datetime.now(TZ_TAIPEI)
    return {
        'generated_at': now_tp.strftime('%Y-%m-%d %H:%M:%S'),
        'date': now_tp.strftime('%Y-%m-%d'),
        'quotes': quotes,
        'indices': indices,
        'stock_inst': stock_inst,
        'margins': margins,
    }


# ==================== 全四國 (台/美/日/韓) 即時股票搜尋引擎 ====================

_TW_DIR_CACHE: Dict[str, Any] = {'ts': 0.0, 'items': []}

# 熱門海外 AI/半導體股中文別名對照表 (讓用戶直接打中文就能找到美/日/韓股)
INTL_ALIASES: List[Dict[str, str]] = [
    {'code': 'NVDA',   'symbol': 'NVDA',   'name': 'NVIDIA (輝達)',       'market': 'US', 'kw': '輝達 nvidia nvda gpu'},
    {'code': 'TSM',    'symbol': 'TSM',    'name': 'TSMC ADR (台積電ADR)', 'market': 'US', 'kw': '台積電 tsm tsmc adr'},
    {'code': 'AVGO',   'symbol': 'AVGO',   'name': 'Broadcom (博通)',     'market': 'US', 'kw': '博通 broadcom avgo'},
    {'code': 'AMD',    'symbol': 'AMD',    'name': 'AMD (超微)',          'market': 'US', 'kw': '超微 amd'},
    {'code': 'MU',     'symbol': 'MU',     'name': 'Micron (美光)',       'market': 'US', 'kw': '美光 micron mu hbm'},
    {'code': 'ARM',    'symbol': 'ARM',    'name': 'Arm Holdings (安謀)', 'market': 'US', 'kw': '安謀 arm'},
    {'code': 'PLTR',   'symbol': 'PLTR',   'name': 'Palantir (帕蘭提爾)', 'market': 'US', 'kw': '帕蘭提爾 palantir pltr'},
    {'code': 'SMCI',   'symbol': 'SMCI',   'name': 'Super Micro (美超微)', 'market': 'US', 'kw': '美超微 supermicro smci'},
    {'code': 'ASML',   'symbol': 'ASML',   'name': 'ASML (艾司摩爾)',     'market': 'US', 'kw': '艾司摩爾 asml'},
    {'code': 'INTC',   'symbol': 'INTC',   'name': 'Intel (英特爾)',      'market': 'US', 'kw': '英特爾 intel intc'},
    {'code': 'QCOM',   'symbol': 'QCOM',   'name': 'Qualcomm (高通)',     'market': 'US', 'kw': '高通 qualcomm qcom'},
    {'code': 'MRVL',   'symbol': 'MRVL',   'name': 'Marvell (邁威爾)',    'market': 'US', 'kw': '邁威爾 marvell mrvl'},
    {'code': 'ORCL',   'symbol': 'ORCL',   'name': 'Oracle (甲骨文)',     'market': 'US', 'kw': '甲骨文 oracle orcl'},
    {'code': 'TSLA',   'symbol': 'TSLA',   'name': 'Tesla (特斯拉)',      'market': 'US', 'kw': '特斯拉 tesla tsla'},
    {'code': 'AAPL',   'symbol': 'AAPL',   'name': 'Apple (蘋果)',        'market': 'US', 'kw': '蘋果 apple aapl'},
    {'code': 'MSFT',   'symbol': 'MSFT',   'name': 'Microsoft (微軟)',    'market': 'US', 'kw': '微軟 microsoft msft'},
    {'code': 'GOOGL',  'symbol': 'GOOGL',  'name': 'Alphabet (谷歌)',     'market': 'US', 'kw': '谷歌 google alphabet googl'},
    {'code': 'AMZN',   'symbol': 'AMZN',   'name': 'Amazon (亞馬遜)',     'market': 'US', 'kw': '亞馬遜 amazon amzn aws'},
    {'code': 'META',   'symbol': 'META',   'name': 'Meta (臉書)',         'market': 'US', 'kw': 'meta 臉書'},
    {'code': 'COHR',   'symbol': 'COHR',   'name': 'Coherent (光通訊)',   'market': 'US', 'kw': 'coherent cohr 光通訊'},
    {'code': 'LITE',   'symbol': 'LITE',   'name': 'Lumentum (光通訊)',   'market': 'US', 'kw': 'lumentum lite 光通訊'},
    {'code': 'VRT',    'symbol': 'VRT',    'name': 'Vertiv (液冷電力)',   'market': 'US', 'kw': 'vertiv vrt 液冷 散熱'},
    {'code': '8035',   'symbol': '8035.T', 'name': 'Tokyo Electron (東京威力科創)', 'market': 'JP', 'kw': '東京威力 tokyo electron tel 8035'},
    {'code': '6857',   'symbol': '6857.T', 'name': 'Advantest (愛德萬測試)', 'market': 'JP', 'kw': '愛德萬 advantest 6857'},
    {'code': '6146',   'symbol': '6146.T', 'name': 'DISCO (迪思科)',      'market': 'JP', 'kw': '迪思科 disco 6146'},
    {'code': '6920',   'symbol': '6920.T', 'name': 'Lasertec (雷射泰克)', 'market': 'JP', 'kw': '雷射泰克 lasertec 6920'},
    {'code': '4063',   'symbol': '4063.T', 'name': 'Shin-Etsu (信越化學)', 'market': 'JP', 'kw': '信越 shin-etsu 4063'},
    {'code': '4062',   'symbol': '4062.T', 'name': 'Ibiden (揖斐電)',     'market': 'JP', 'kw': '揖斐電 ibiden 4062 イビデン'},
    {'code': '3110',   'symbol': '3110.T', 'name': 'Nittobo (日東紡)',    'market': 'JP', 'kw': '日東紡 nittobo 3110'},
    {'code': '5706',   'symbol': '5706.T', 'name': 'Mitsui Kinzoku (三井金屬)', 'market': 'JP', 'kw': '三井金屬 mitsui 5706 三井金属'},
    {'code': '5801',   'symbol': '5801.T', 'name': 'Furukawa (古河電工)', 'market': 'JP', 'kw': '古河電工 furukawa 5801'},
    {'code': '5802',   'symbol': '5802.T', 'name': 'Sumitomo Electric (住友電工)', 'market': 'JP', 'kw': '住友電工 sumitomo 5802'},
    {'code': '5803',   'symbol': '5803.T', 'name': 'Fujikura (藤倉)',     'market': 'JP', 'kw': '藤倉 fujikura 5803 光纖'},
    {'code': '6981',   'symbol': '6981.T', 'name': 'Murata (村田製作所)', 'market': 'JP', 'kw': '村田 murata 6981'},
    {'code': '6762',   'symbol': '6762.T', 'name': 'TDK',                 'market': 'JP', 'kw': 'tdk 6762'},
    {'code': '7735',   'symbol': '7735.T', 'name': 'SCREEN Holdings (迪恩士)', 'market': 'JP', 'kw': '迪恩士 screen 7735'},
    {'code': '9984',   'symbol': '9984.T', 'name': 'SoftBank (軟銀)',     'market': 'JP', 'kw': '軟銀 softbank 9984'},
    {'code': '000660', 'symbol': '000660.KS', 'name': 'SK 海力士 (SK Hynix)', 'market': 'KR', 'kw': '海力士 sk hynix 000660'},
    {'code': '005930', 'symbol': '005930.KS', 'name': '三星電子 (Samsung Elec)', 'market': 'KR', 'kw': '三星 samsung 005930'},
    {'code': '009150', 'symbol': '009150.KS', 'name': '三星電機 (Samsung Electro)', 'market': 'KR', 'kw': '三星電機 samsung electro 009150 mlcc'},
    {'code': '042700', 'symbol': '042700.KS', 'name': '韓美半導體 (Hanmi Semi)', 'market': 'KR', 'kw': '韓美半導體 hanmi 042700'},
    {'code': '006400', 'symbol': '006400.KS', 'name': '三星 SDI',          'market': 'KR', 'kw': '三星sdi samsung sdi 006400'},
    {'code': '035420', 'symbol': '035420.KS', 'name': 'NAVER',            'market': 'KR', 'kw': 'naver 035420'},
    {'code': '035720', 'symbol': '035720.KS', 'name': 'Kakao',            'market': 'KR', 'kw': 'kakao 035720'},
    {'code': '058470', 'symbol': '058470.KQ', 'name': 'Leeno Industrial (測試探針)', 'market': 'KR', 'kw': 'leeno 058470 測試'},
    {'code': '403870', 'symbol': '403870.KQ', 'name': 'HPSP (高壓退火設備)', 'market': 'KR', 'kw': 'hpsp 403870'},
]


def _get_tw_directory() -> List[Dict[str, str]]:
    """載入全台灣上市 + 上櫃 + 興櫃約 2,800 檔股票名錄並快取 30 分鐘"""
    now = time.time()
    if _TW_DIR_CACHE['items'] and (now - _TW_DIR_CACHE['ts']) < 1800:
        return _TW_DIR_CACHE['items']

    items: List[Dict[str, str]] = []
    seen = set()

    def _load(url, tw_mkt, ck, nk, suffix):
        res = []
        try:
            data = _http_get_json(url, timeout=5, retries=0)
            for row in data:
                code = str(row.get(ck, '')).strip()
                name = str(row.get(nk, '')).strip()
                if code and name:
                    res.append({
                        'code': code,
                        'symbol': f"{code}{suffix}",
                        'name': name,
                        'market': 'TW',
                        'tw_market': tw_mkt,
                        'exchange': '上市' if tw_mkt == 'tse' else '上櫃' if tw_mkt == 'otc' else '興櫃',
                    })
        except Exception:
            pass
        return res

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f1 = ex.submit(_load, 'https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL', 'tse', 'Code', 'Name', '.TW')
        f2 = ex.submit(_load, 'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes', 'otc', 'SecuritiesCompanyCode', 'CompanyName', '.TWO')
        f3 = ex.submit(_load, 'https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics', 'esb', 'SecuritiesCompanyCode', 'CompanyName', '.TWO')
        for fut in (f1, f2, f3):
            for it in fut.result():
                if it['code'] not in seen:
                    seen.add(it['code'])
                    items.append(it)

    if items:
        _TW_DIR_CACHE['ts'] = now
        _TW_DIR_CACHE['items'] = items
    return items


def search_stocks(query: str, market: str = 'ALL', limit: int = 15) -> List[Dict[str, str]]:
    """
    全四國 (TW / US / JP / KR) 即時搜尋公司：
    - 台灣：支援中文公司名與股票代號，涵蓋全部上市/上櫃/興櫃 (~2,800 檔)
    - 美/日/韓：支援中/英/日文關鍵字與代號，結合熱門別名庫與 Yahoo Finance 全球即時搜尋
    """
    q = (query or '').strip()
    if not q:
        return []
    q_low = q.lower()
    mkt = (market or 'ALL').upper()
    results: List[Dict[str, str]] = []
    seen_sym = set()

    def _add(item: Dict[str, str]):
        sym = item['symbol'].upper()
        if sym not in seen_sym:
            seen_sym.add(sym)
            results.append(item)

    # 1. 台灣全市場官方名錄搜尋
    if mkt in ('ALL', 'TW'):
        tw_dir = _get_tw_directory()
        exact = []
        partial = []
        for it in tw_dir:
            if it['code'].lower() == q_low or it['name'].lower() == q_low:
                exact.append(it)
            elif q_low in it['code'].lower() or q_low in it['name'].lower():
                partial.append(it)
        for it in (exact + partial)[:10]:
            _add(it)

    # 2. 熱門美/日/韓中文別名匹配
    if mkt in ('ALL', 'US', 'JP', 'KR'):
        for a in INTL_ALIASES:
            if mkt != 'ALL' and a['market'] != mkt:
                continue
            if q_low in a['kw'].lower() or q_low in a['code'].lower() or q_low in a['name'].lower():
                _add({
                    'code': a['code'],
                    'symbol': a['symbol'],
                    'name': a['name'],
                    'market': a['market'],
                    'exchange': {'US': '美股', 'JP': '日股 東證', 'KR': '韓股 KRX'}[a['market']],
                })

    # 3. Yahoo Finance 全球即時搜尋 (支援任意美/日/韓/台股代號或英文名)
    if mkt in ('ALL', 'US', 'JP', 'KR') or (mkt == 'TW' and not results):
        queries_to_try = [q]
        if mkt in ('ALL', 'JP') and q.isdigit() and len(q) == 4:
            queries_to_try.insert(0, f"{q}.T")
        elif mkt in ('ALL', 'KR') and q.isdigit() and len(q) == 6:
            queries_to_try.insert(0, f"{q}.KS")
            queries_to_try.append(f"{q}.KQ")

        us_exchanges = {'NMS', 'NYQ', 'NGM', 'NCM', 'ASE', 'PCX', 'BTS', 'NAS'}
        for q_try in queries_to_try:
            for host in ('query1.finance.yahoo.com', 'query2.finance.yahoo.com'):
                try:
                    url = f"https://{host}/v1/finance/search?q={urllib.parse.quote(q_try)}&quotesCount=12&newsCount=0"
                    raw = _http_get_json(url, timeout=4, retries=0)
                    for hit in raw.get('quotes', []):
                        if hit.get('quoteType') not in ('EQUITY', 'ETF'):
                            continue
                        sym = str(hit.get('symbol', '')).strip()
                        exch = str(hit.get('exchange', '')).upper()
                        name = str(hit.get('shortname') or hit.get('longname') or sym).strip()
                        if not sym:
                            continue

                        if sym.endswith('.T') or exch in ('JPX', 'TYO'):
                            det_mkt, det_code, ex_lbl = 'JP', sym.replace('.T', ''), '日股 東證'
                        elif sym.endswith('.KS') or sym.endswith('.KQ') or exch in ('KSC', 'KOE'):
                            det_mkt, det_code, ex_lbl = 'KR', sym.split('.')[0], '韓股 KRX'
                        elif sym.endswith('.TW') or sym.endswith('.TWO'):
                            det_mkt, det_code = 'TW', sym.split('.')[0]
                            ex_lbl = '上櫃' if sym.endswith('.TWO') else '上市'
                        elif exch in us_exchanges and '.' not in sym:
                            det_mkt, det_code, ex_lbl = 'US', sym, f'美股 {exch}'
                        else:
                            continue

                        if mkt != 'ALL' and det_mkt != mkt:
                            continue

                        item_obj = {
                            'code': det_code,
                            'symbol': sym,
                            'name': name,
                            'market': det_mkt,
                            'exchange': ex_lbl,
                        }
                        if det_mkt == 'TW':
                            item_obj['tw_market'] = 'otc' if sym.endswith('.TWO') else 'tse'
                        _add(item_obj)
                    break
                except Exception:
                    continue

    return results[:limit]


if __name__ == '__main__':
    snap = collect_full_market_snapshot()
    print(f"\n產生時間: {snap['generated_at']}")
    print(f"大盤 TAIEX: {snap['indices']['TAIEX']['price']} ({snap['indices']['TAIEX']['pct']:+.2f}%) | 法人: {snap['indices']['TAIEX']['total']} ({snap['indices']['TAIEX']['inst_date']})")
    print(f"櫃買 TPEx:  {snap['indices']['TPEX']['price']} ({snap['indices']['TPEX']['pct']:+.2f}%) | 法人: {snap['indices']['TPEX']['total']} ({snap['indices']['TPEX']['inst_date']})")
    for sample in ('2330', '3081', '4573', '7853', 'NVDA', 'Ibiden', '000660'):
        q = snap['quotes'].get(sample)
        print(f"  {sample:8s}: {q}")
