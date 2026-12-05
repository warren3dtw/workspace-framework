# 工具環境

這台電腦上 Rhino、Rhino MCP、CADCraft 的版本和操作入口。這是電腦的事實，不屬於任何一個專案；各專案的 PROJECT 引用這裡，不複製。

## 規則

- **新電腦、新同事第一次用**：照技能 `setup-001-tools`，先跑 `py skills/setup-001-tools/scripts/setup_check.py`，再把量到的值填進下表。
- **版本以開工時實測為準**，這張表只是上次量到的值：CADCraft 用技能 `ops-001-rhino-cadcraft` 的 `cadcraft_tool.py doctor`，Rhino 用同一個技能的 `rhino_preflight.py`（回傳裡的 `rhino`）。
- 實測和表上不同時，先改這張表（值、日期、怎麼量的），再做事。技能裡「已知的工具行為」標了版本的案例，換版本後要重新查證才能沿用。
- 成果是用哪個版本做的，記在那次工作的紀錄裡：計畫 tasks 的「工具版本」欄，或小任務在 LOG 的那一筆。PROJECT 不記工具版本。
- 不寫磁碟代號和使用者資料夾。執行檔位置用環境變數表示。
- 換電腦時整張表重新量，量不到的填「未查證」，不沿用舊值。

## CADCraft 的基準版本（多台電腦）

CADCraft 兩三天發一版，多台電腦容易裝到不同版本。做法是訂一個基準版本，每台都裝這一版，不追每一版。

- **基準版本**記在 [cadcraft-baseline.json](cadcraft-baseline.json)（進 git，每台電腦讀同一份）：版本、commit、驗證日期、冒煙測試的結果和當時量到的工具行為。由腳本寫入，不手改。
- **每台電腦實際裝的版本**不進 git：`python scripts/ws.py status` 每次開工都會量，寫在本機的 `.runtime/environment/<電腦名稱>.json`，並在輸出最後一段印出和基準版本比對的結果。不同只提醒，不擋工作。
- **出現提醒時**：要交付的工作先把這台裝成基準版本再做；只讀取的查詢可以照做，回答時附上實際的版本。
- **升版**是刻意的動作：需要新功能或修正時才升。在一台電腦裝新版 → `python scripts/cadcraft_smoke.py` → 全部通過後 `python scripts/cadcraft_smoke.py --set-baseline` → commit → 其他電腦裝同一版，`ws.py status` 不再提醒才算完成。
- **冒煙測試**（`scripts/cadcraft_smoke.py`，約半分鐘，檔案都寫在暫存資料夾）有 6 個案例：建立預設樣式並重開比對、畫中文文字和標註後重開、另存 DWG、匯出 PDF／PNG 預覽、這個工作架構用到的指令都還在、MCP 伺服器能開圖查詢渲染。另外記錄「行為」（例如不指定版本時另存成哪一版 DWG、`mtext` 不帶字高時用多少）：和基準不同不算失敗，但技能 `ops-001` 的「已知的工具行為」和既有腳本要跟著查證。沒有涵蓋：由 Layout 用 `plot` 出正式 PDF、`--connect`。
- 下表 CADCraft 那兩列是這台電腦上次量到的值；其他電腦以它自己的 `ws.py status` 為準。

## 上次量到的值

| 工具 | 版本 | 入口 | 量測日期和方式 |
|---|---|---|---|
| 作業系統 | 未查證 | — | — |
| Rhino | 未查證 | 由 Rhino MCP 的 slot 操作 | — |
| Rhino MCP | 未查證 | 工作階段原生注入的 `mcp__rhino__*`；穩定入口在 `%APPDATA%/McNeel/Rhinoceros/ai/bin/` | — |
| CADCraft CLI | 未查證 | `cadcraft-cli`；位置讀環境變數 `CADCRAFT_CLI`，預設在 `%ProgramFiles%/ArtCraft/CADCraft/` | — |
| CADCraft MCP | 未查證 | `cadcraft-cli mcp`（stdio）；註冊做法見技能 `setup-001-tools` | — |

CADCraft 發版很頻繁。升版前先看發行說明，升版後跑 `scripts/cadcraft_smoke.py`（見上面「CADCraft 的基準版本」）。
