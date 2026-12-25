# MSBK 三軌策略獨立實驗室（Tri-Strategy Lab）

完全獨立的台股／美股雙頁式量化報告，支援 **Vercel 24 小時雲端部署（Mac 關機後手機隨時可用）** 與 **iPhone / Android PWA 主畫面 App 模式**。

## 兩個獨立頁面
1. **`/`（`index.html`）— 單股三軌評分診斷**：輸入任意台股（如 `6446`、`2330`、`00757`）或美股（如 `NVDA`、`IBM`、`PLTR`），雲端即時運算並並列呈現：
   - **策略一**：原本策略（MSBK 自研系統 V3.13）
   - **策略二**：剛破解原則（TradingView 原版 V8.1 ＋ Signal Candles 11/11 零誤差配分與 K 色）
   - **策略三**：10 年台美股實證回測冠軍組合（`H6` 雙強融合），並於頁尾透明呈現完整 9 組策略 10 年回測對照表
2. **`/top10.html` — 台股／美股三軌 Top 10 篩選**：針對三種濾網自動篩選出前 10 檔強勢股，標示跨濾網共識龍頭，並可一鍵點擊進入單股深度診斷。

## 3 步驟部署至獨立 Vercel 網址（免費、Mac 關機 24H 可用）
1. 開啟 **GitHub Desktop** → `File` → `Add Local Repository` → 選擇本資料夾 `msbk-tri-strategy` → 點 `Publish repository`（建立全新獨立 Repo，例如 `msbk-tri-strategy`）。
2. 登入 **Vercel** → `Add New…` → `Project` → 匯入剛剛新建的 `msbk-tri-strategy` Repo → 直接按 **`Deploy`**（已自動配置 `vercel.json`、`pyproject.toml`、`api/app.py`）。
3. 部署完成後取得專屬網址（如 `https://msbk-tri-strategy.vercel.app`），用手機 Safari 開啟 → 點分享 → **「加入主畫面」** 即可 24 小時使用；GitHub Actions（`.github/workflows/daily_top10.yml`）亦會在每週一至五 `08:15`、`13:45`、`22:30` 自動重掃並更新台美股 Top 10。
