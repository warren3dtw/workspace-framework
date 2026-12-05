# Hooks（自動執行的腳本）

Hook 是 agent 工具在特定事件（例如呼叫工具之前）自動執行的腳本。Hook 是自動化機制，AGENTS.md 和 `docs/harness/` 是行為規則；hook 只攔得到下面列出的情況，其餘仍靠規則遵守，不可稱為強制保護。

## 目前啟用的

只有 Claude Code：設定在 `.claude/settings.json` 的 `hooks`，腳本是 `scripts/hooks/agent_guard.py`（只用 Python 標準庫）。Codex 沒有對應設定，下表的每一條在 Codex 都靠規則遵守。

| 時機 | 攔什麼 | 為什麼 |
|---|---|---|
| 呼叫 Rhino MCP 之前 | `run_command` | 第一準則：只用 SDK。指令的互動提示會卡住 slot |
| 呼叫 Rhino MCP 之前 | `open_doc`（任何檔案） | 實際是匯入，不採用檔案的單位和公差；DWG 曾讓 slot 卡住。DWG 交給 cadcraft-cli，3dm 用 `RhinoDoc.OpenHeadless` |
| 呼叫 Rhino MCP 之前 | `run_python`／`run_csharp` 的腳本裡有 `RhinoApp.RunScript`、`rs.Command`、`RhinoDoc.Open` | 前兩個等於下指令；`RhinoDoc.Open` 會讓 router 失去 slot |
| 呼叫 Rhino MCP 之前 | 沒帶 `slot`（`list_slots`、`spawn_slot` 除外） | 多個 router 同時執行時，預設 slot 可能是別人的 |
| 呼叫 CADCraft MCP 之前 | `command_line` | 它模擬鍵盤輸入，空白等於 Enter；改用 `execute` |
| 呼叫 CADCraft MCP 之前 | `save`，以及 `execute` 的 `saveas`、`qsave`、`wblock`、`plot`、`exportpdf`：路徑在 `raw/`，或是 `output/` 裡已經存在的檔案 | MCP 的存檔沒有 CLI 的保護（來源唯讀、交付不覆寫） |
| 寫檔之前（Write、Edit） | 路徑在 `work/<專案>/raw/` | 來源唯讀 |
| 執行指令之前（Bash、PowerShell） | 把 `rhino-mcp-router` 當指令執行 | 不手動啟動 router |
| 執行指令之前（Bash、PowerShell） | 同一行裡 `cadcraft-cli` 的 `--cmd` 用空白接 `-` 開頭的指令代號 | 會被當成旗標，要用等號形式 `--cmd=-xref {…}` |
| Rhino 腳本回傳之後 | 回傳是空的：補一段提醒，不擋 | 空回傳多半是腳本沒印結果或 slot 卡住，提醒不要連續重試；沒有對話框時可以送一次 `rhino_dialogs.py esc --pid` |
| 執行 shell 指令之前 | `rhino_dialogs.py esc` 沒有帶 `--pid` | Esc 只送給自己 slot 的 Rhino，不送給別人的實例 |

同一份設定另外把一次 MCP 工具呼叫的上限設成五分鐘（`env` 的 `MCP_TOOL_TIMEOUT`，單位毫秒），並設 `PYTHONUTF8=1`：主控台編碼不是 UTF-8 的電腦（例如 cp950、cp932），Python 腳本印某些中文字會中斷。設定在新的工作階段才生效；Codex 沒有這個設定，腳本要自己把輸出設成 UTF-8。

## 攔不到的

- CADCraft MCP 不帶路徑的 `save`（存回目前開啟的檔案）：所以只 `open` 放在 `working/` 的副本。
- 腳本、`cadcraft-cli` 或其他程式自己寫檔（例如腳本把檔案寫進 `raw/` 或覆寫 `output/`）。這部分由 `cadcraft_tool.py` 和 Rhino 腳本骨架裡的檢查負責，沒用它們的腳本沒有保護。
- 重試次數、呼叫花了多久、是否採用了別的 router 接管的 slot。
- Codex 的所有操作。
- hook 腳本自己出錯或逾時（10 秒）時一律放行，不擋工作。

## 誤擋

比對的是文字，所以指令裡只是「提到」被攔的寫法（例如把範例寫進文件的指令）也可能被擋。遇到時換一種方式做（例如改用寫檔工具），不要為此關掉 hook；確定是規則太寬，就改腳本並補一個測試。

## 修改和測試

- 規則寫在 `scripts/hooks/agent_guard.py`；工具本來就沒有 `slot` 參數而被誤擋時，把工具名稱加進腳本的 `NO_SLOT_NEEDED`。
- 改完執行 `python scripts/hooks/test_agent_guard.py`（用模擬的事件測該擋和該放行的情況），通過才 commit。
- 設定的指令在有 `py` 的電腦用 `py -3`，否則用 `python3`，由 Claude Code 的 bash 執行。Windows 上如果 hook 改由 PowerShell 執行，這行指令要改寫。
- 新增 hook 前確認 host 的事件和參數、作業系統、腳本位置和輸出；腳本不存在就不註冊。腳本放在 `scripts/hooks/`，不放在 `.claude/` 或 `.agents/`。
- 要讓 Codex 有同樣的行為時，先查當時 Codex 的 hook 文件（事件名稱、能不能比對 MCP 工具），確認後兩邊一起設定；只有一邊做得到的，在上表寫明。
