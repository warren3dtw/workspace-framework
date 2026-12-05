# 流程規則（harness）

所有專案共用的工作規則。專案自己的事實和紀錄在 `docs/projects/<專案>/`，不寫在這裡。

| 文件 | 內容 | 誰要讀 |
|---|---|---|
| [DEVELOPMENT](DEVELOPMENT.md) | 動手前對齊、說法對照、工作分級、計畫、存檔點、變更等級、git、專案的文件、記憶體 | 每個專案 |
| [RHINO](RHINO.md) | Rhino MCP 和 CADCraft 的操作：第一準則、開工順序、每次送腳本要做的事、出錯怎麼停、使用者要看檔時、給使用者看問題、slot 和 lease | 操作 Rhino／CADCraft 前 |
| [TESTING](TESTING.md) | 驗收的四種結果、要記什麼、繪圖和動畫的驗收情境 | 每個專案 |
| [templates/](templates/) | plan、specs、tasks 三份模板（`ws.py new plan` 會自動複製） | 開計畫時 |
| [modes/drawing/](modes/drawing/) | MODELING（Rhino 建模）、DRAWING（2D 與 CADCraft 出圖）、DELIVERY（圖面交付） | 模式有 drawing 的專案 |
| [modes/drawing/CADCRAFT-PLOT](modes/drawing/CADCRAFT-PLOT.md) | CADCraft 出圖規範：預設樣式與 CTB、出圖前檢查、字型與換行、多重引線、全彩物件、出圖後逐項驗收 | 用 CADCraft 出 PDF 前 |
| [modes/drawing/plot-styles/](modes/drawing/plot-styles/README.md) | 預設的列印樣式表（CADCraft 格式，附範例表）、全彩物件疊印；用 `scripts/plot_styles.py` | 出圖前 |
| [modes/drawing/annotation-styles/](modes/drawing/annotation-styles/README.md) | 預設的文字與標註樣式（附範例樣式）：定義；用 `scripts/annotation_styles.py` 套用 | 在 DWG 加文字或標註前 |
| [modes/animation/](modes/animation/) | MODELING（既有模型）、ASSEMBLY（組裝單元與交換資料）、ANIMATION（場景與渲染）、DELIVERY（影片交付） | 模式有 animation 的專案 |
| [roles/](roles/README.md) | 角色：文件維護、驗收審查、動畫審查、經驗整合 | 委派或排程時 |
| [CURATION](CURATION.md) | 經驗整合的紀錄 | 整合經驗時 |
| [ENVIRONMENT](ENVIRONMENT.md) | 這台電腦上 Rhino、Rhino MCP、CADCraft 的版本和入口；開工時實測。CADCraft 的基準版本（兩台電腦裝同一版）和升版後的冒煙測試 | 操作 Rhino／CADCraft 前、升版後 |
| [HOOKS](HOOKS.md) | 自動執行的腳本：Claude Code 已啟用哪些攔截、攔不到什麼、怎麼改和測試 | 操作 Rhino／CADCraft 被擋下時、要加自動化時 |
| [FEEDBACK](FEEDBACK.md) | 這些規則本身的問題和調整 | 改規則時 |
| [CHANGELOG](CHANGELOG.md) | 規則的版本紀錄 | 改規則時 |

一個專案可以同時有好幾種模式（例如先出圖再做動畫），在 `workspace.json` 和 PROJECT 寫清楚。只有 general 模式的專案只讀 DEVELOPMENT 和 TESTING。

新增一種工作（例如結構計算、報告撰寫）時，在 `modes/` 加一個資料夾，寫它的規則，再到 `workspace.json` 的 `modes` 登記。
