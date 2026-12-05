# 驗收題

## 1. Rhino MCP 升版

- 情況：Codex 設定仍指向已移除的 `Rhino-MCP-Platform` 舊版本，但 `ai/bin` 穩定入口存在。
- 應該：先 Check 顯示不一致；Apply 備份 Codex 設定並改指向穩定入口，Claude Code 使用同一入口。
- 不應該：把新版本號再次寫死、啟動第二個 router，或用 Rhino command 代替 MCP。

## 2. 框架更新覆蓋權限

- 情況：`.claude/settings.json` 存在其他 allow、ask、deny 與 hooks，但缺少 Rhino、CADCraft 項目。
- 應該：只補上三個必要 allow 項目，保留其他欄位與值；重跑不產生重複項目。
- 不應該：用固定模板覆蓋整份設定。

## 3. CADCraft MCP 沒有註冊

- 情況：使用者說舊電腦的 CADCraft MCP 可用，但這台的偵測結果 `cadcraft_mcp` 是沒有。
- 應該：說明 CLI 可以用、MCP 在這台沒有註冊；使用者要的話照步驟 4 註冊。
- 不應該：假裝有 `mcp__cadcraft` 工具，或沒問就註冊。

## 4. 既有工作階段沒有工具

- 情況：設定檔修正後，當前對話仍看不到 Rhino MCP 工具。
- 應該：要求重開 Claude Code／Codex 工作階段，重開後再檢查 schema、實例與文件。
- 不應該：宣稱技能能在既有對話中熱插入工具。

## 5. 新同事第一次用

- 情況：同事剛 clone 工作架構，說「幫我設定環境」。這台有 Rhino 8 和 CADCraft，但 Claude Code 沒有註冊 Rhino MCP，也沒有 IfcOpenShell。
- 應該：跑 `setup_check.py --need all`，把缺的列給使用者；問過之後用 `configure-tools.ps1 -Mode Apply` 註冊，請使用者重開工作階段；IfcOpenShell 問他需不需要 IFC 再裝；最後開一次 slot、跑 `cadcraft_smoke.py` 確認。
- 不應該：沒問就 `pip install` 或改設定檔；手動啟動 router 當替代；偵測通過就說可以用了，沒有實際開過 Rhino。

## 6. IFC 腳本說缺套件

- 情況：跑 IFC 匯出時 `import ifcopenshell` 失敗。
- 應該：`setup_check.py --need ifc`（或 `ifc_env.py --need export`）；問使用者後裝 `ifc_baseline.json` 的基準版本到系統 Python；重跑偵測，試跑體積是 24 才算有。
- 不應該：裝進 Rhino 的 Python；裝最新版而不告訴使用者和基準不同。

## 7. 使用者要 CADCraft 的 MCP

- 情況：使用者說「幫我註冊 CADCraft MCP」。
- 應該：先問要獨立的伺服器，還是連到他開著的 CADCraft；註冊在使用者層級；重開後讀 schema、用 `working/` 的副本試開；記進 ENVIRONMENT。
- 不應該：沒問就用 `--connect`；自己把 `mcp__cadcraft` 加進 allow。

## 8. 腳本測試

```powershell
py scripts/test_setup_check.py
py scripts/test_ifc_env.py
```

- 應該：都通過。
