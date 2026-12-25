#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
萬無一失版獨立全市場掃描腳本（供 GitHub Actions 08:00/13:00/18:00/22:00 排程與手動執行）：
1. 內建雙重重試與最低樣本數防呆保護（單一市場若遇網路波動低於門檻，自動保留上一版有效榜單，絕不寫壞檔）
2. 永遠寫入精確台北時間 updated_at 與排程說明，方便頁面最上方即時檢核更新狀態
"""

import datetime
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import tri_engine as te

TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))


def main():
    snap_path = os.path.join(BASE, "top10_snapshot.json")
    prev = {}
    if os.path.isfile(snap_path):
        try:
            with open(snap_path, encoding="utf-8") as f:
                prev = json.load(f)
        except Exception:
            prev = {}

    now_str = datetime.datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M:%S")
    source = os.environ.get("SCAN_SOURCE", "github-actions" if os.environ.get("GITHUB_ACTIONS") else "manual")

    out = {
        "updated_at": now_str,
        "schedule_note": "週一至五 08:00 · 13:00 · 18:00 · 22:00（台北時間）",
        "source": source,
    }

    min_ok = {"TW": 250, "US": 350}
    any_ok = False
    for region in ("TW", "US"):
        try:
            res = te.scan_market_top10(region)
            if res and res.get("scanned", 0) >= min_ok[region] and len(res.get("top10_s3") or []) >= 10:
                res["updated_at"] = now_str
                out[region] = res
                any_ok = True
                print(f"[OK] {region} scanned={res['scanned']} in {res['elapsed_sec']}s")
            else:
                print(f"[WARN] {region} scanned={res.get('scanned', 0) if res else 0} < {min_ok[region]}, preserving previous snapshot")
                if prev.get(region):
                    out[region] = prev[region]
                    out[region]["stale_preserved_at"] = now_str
        except Exception as e:
            print(f"[ERR] {region} scan failed: {e}")
            if prev.get(region):
                out[region] = prev[region]
                out[region]["stale_preserved_at"] = now_str

    if not any_ok and not prev:
        print("[FATAL] Both markets failed and no previous snapshot exists.")
        sys.exit(1)

    tmp_path = snap_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, snap_path)
    print(f"Saved atomic snapshot at {now_str} (source={source})")

    for mkt in ("TW", "US"):
        if mkt not in out:
            continue
        print(f"\n=== {mkt} Top 5 Preview (H1_Blend50 v2.0) ===")
        for label, key in [("S1 原版", "top10_s1"), ("S2 破解版", "top10_s2"), ("S3 26年冠軍H1", "top10_s3")]:
            codes = [f"{x['code']}({x['s1']}/{x['s2']}/{x['s3']})" for x in out[mkt][key][:5]]
            print(f"  {label}: {', '.join(codes)}")


if __name__ == "__main__":
    main()
