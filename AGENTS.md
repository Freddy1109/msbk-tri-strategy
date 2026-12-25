---
description: 自動維護並同步「MSBK 三軌策略獨立實驗室」活文件至本機與 Google Drive
---

# MSBK 三軌策略獨立實驗室文件同步規則

每當 `msbk-tri-strategy` 專案中任何影響評分公式、融合權重、濾網門檻、挑股排序或自動排程之程式碼被修改（如 `tri_engine.py`、`scan_top10.py`、`index.html`、`top10.html`、`.github/workflows/daily_top10.yml`）：

1. 同步更新 [MSBK_三軌策略實驗室_濾網邏輯與改版紀錄.md](./MSBK_三軌策略實驗室_濾網邏輯與改版紀錄.md)（遞增版本號、更新對應章節並於 Changelog 新增一列）。
2. 原地更新至 Google 雲端硬碟「肌肉書僮股市交戰守則」資料夾（File ID：`1O_yXYitWvsDkDCdlf2YMeXhWoKQtRgRx`）：
   ```bash
   gdrive mutate update 1O_yXYitWvsDkDCdlf2YMeXhWoKQtRgRx "/Users/cschang/Documents/Gemini Antigravity/msbk-tri-strategy/MSBK_三軌策略實驗室_濾網邏輯與改版紀錄.md"
   ```
3. 連同程式碼變更一併納入本專案獨立 Git 版控。
