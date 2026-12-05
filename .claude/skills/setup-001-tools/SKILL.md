---
name: setup-001-tools
description: setup-001-tools：安裝與註冊。新同事、新電腦、換資料夾，或工具不見了的時候使用：一次偵測這台電腦的 Python、git、Claude Code／Codex、Rhino 8、Rhino MCP 的註冊、CADCraft CLI 與 MCP、專案權限和攔截腳本、技能副本、出圖和 IFC 要的 Python 套件；缺什麼就照清單補，安裝和改設定前先問使用者，補完重新偵測，最後開一次 Rhino 和 CADCraft 確認真的能用。觸發詞：「幫我設定環境」「新電腦」「同事要用」「Rhino MCP 不見了」「mcp__rhino 沒有出現」「裝 IfcOpenShell」「註冊 MCP」。
metadata:
  version: "1.0.2"
  status: "draft"
---

> 草稿：這個技能還沒有經過作者確認。

# 安裝與註冊

用完會得到：一份這台電腦的偵測結果（每一項有或缺、怎麼補），補完之後必要項目全部通過，並且實際開過一次 Rhino slot 和跑過一次 CADCraft。

## 何時使用

- 新同事或新電腦第一次用這套工作架構。
- 把工作架構 clone 到新的資料夾，或換了資料夾路徑。
- 工作階段裡沒有 `mcp__rhino__*` 工具，或 Rhino MCP 升版後工具不見。
- IFC、出圖的腳本說缺套件（IfcOpenShell、PyMuPDF、Pillow）。
- 不要用在：工具都在、要開始操作 Rhino 或 CADCraft（用 `ops-001-rhino-cadcraft`）。

## 規則

1. **先偵測，後動手**。`setup_check.py` 只偵測，不安裝、不改任何設定。〔經驗〕
2. **安裝和改設定前一定先問使用者**：講清楚要裝什麼、裝在哪裡、哪個版本，或要改哪個設定檔。一次一項，補完重跑偵測。agent 不替自己放寬權限：`.claude/settings.json` 的 allow 只補偵測腳本列的三項。
3. **不猜版本和下載位置**。Rhino、CADCraft、Claude Code 這類要使用者自己安裝和授權的軟體，agent 只說缺什麼、去哪裡裝，不代為下載安裝。
4. **Rhino MCP 只用原生註冊**：註冊的是 Rhino 安裝器維護的穩定入口 `%APPDATA%/McNeel/Rhinoceros/ai/bin/rhino-mcp-router.exe`，不寫死版本資料夾。不手動啟動 router、不建 stdio 橋接（工作架構 `docs/harness/RHINO.md` 的第一準則）。
5. **改完註冊要重開工作階段**。MCP 工具清單在工作階段開始時載入，既有的對話不會多出工具。
6. **Python 套件裝在系統 Python**，不裝進 Rhino 的 Python（`~/.rhinocode/py39-rh8`）。Rhino 只處理幾何，和系統 Python 用 JSON 交換。IFC 的套件裝 `scripts/ifc_baseline.json` 記的基準版本；裝不到才裝最新版，並告訴使用者版本和基準不同。
7. **版本和基準不同只提醒，不擋**。CADCraft 的基準在工作架構的 `docs/harness/cadcraft-baseline.json`，IFC 套件的基準在 `scripts/ifc_baseline.json`。交付的工作先裝成基準版本再做。
8. **CADCraft 的 MCP 是選用的**，使用者要求才註冊，而且先問要哪一種：獨立的伺服器（`mcp`，不碰使用者的視窗），還是連到使用者開著的 CADCraft（`mcp --connect …`，使用者看得到 agent 畫）。
9. **不寫磁碟代號和使用者名稱**。偵測結果要存檔時放專案的 `working/<日期_內容>/doc/`，或本機的 `.runtime/`；不進 git。

## 步驟

### 1. 偵測

在 repo 根目錄：

```bash
py skills/setup-001-tools/scripts/setup_check.py --need all
```

`--need` 可以只查一部分：`base`（每個人都要的）、`drawing`（加出圖的套件）、`ifc`（加 IFC 的套件）。退出碼 0 是必要項目都有，2 是有缺，1 是偵測程式出錯（停止回報）。

每一項的意思和怎麼補：

| 項目 | 必要 | 缺的時候 |
|---|---|---|
| `python`、`git`、`claude_cli` | 必要 | 請使用者安裝 |
| `git_identity` | 選用 | `git config --global user.name`／`user.email`（問使用者要用什麼名字和信箱） |
| `rhino` | 必要 | 請使用者安裝 Rhino 8 並完成授權 |
| `rhino_mcp_router` | 必要 | 請使用者在 Rhino 8 的套件管理員安裝 Rhino MCP Platform，重開 Rhino 一次 |
| `claude_rhino_mcp`、`codex_rhino_mcp` | 必要／選用 | 步驟 2 |
| `cadcraft_cli` | 必要 | 請使用者安裝 CADCraft；不在預設位置時設環境變數 `CADCRAFT_CLI` |
| `cadcraft_mcp` | 選用 | 步驟 4（使用者要求才做） |
| `project_permissions`、`hooks` | 必要 | 步驟 2；hook 的檔案不見就 `git pull` |
| `skills_installed` | 必要 | `python scripts/ws.py install --all`；有 profile 的技能另外 `ws.py install <代號> --profile <專案>` |
| `knowledge` | 選用 | `python scripts/ws.py kb link` |
| `pymupdf`、`pillow` | 出圖必要 | 步驟 3 |
| `ifcopenshell`、`numpy`、`openpyxl` | IFC 必要／選用 | 步驟 3 |

### 2. 註冊 Rhino MCP、補專案權限

先看現況，使用者同意後才 Apply：

```powershell
powershell -ExecutionPolicy Bypass -File skills/setup-001-tools/scripts/configure-tools.ps1 -Mode Check -ProjectRoot .
powershell -ExecutionPolicy Bypass -File skills/setup-001-tools/scripts/configure-tools.ps1 -Mode Apply -ProjectRoot .
```

`Apply` 做三件事：

- 把 Claude Code 使用者層級的 `rhino` MCP 指向穩定入口（所有資料夾共用，換資料夾不用重做）。
- 把 Codex 的 `mcp_servers.rhino.command` 指向同一個入口；修改前備份設定檔。
- 在 `.claude/settings.json` 的 allow 補上 `mcp__rhino` 和兩條 `cadcraft-cli`，不動其他設定。

做完再跑一次 `-Mode Check`，然後請使用者重開 Claude Code／Codex。

### 3. 安裝 Python 套件

問過使用者之後：

```bash
py -m pip install PyMuPDF Pillow                                   # 出圖
py -m pip install ifcopenshell==0.9.0.post1 numpy==2.5.1 openpyxl==3.1.5   # IFC；版本以 scripts/ifc_baseline.json 的 pip_install 為準
```

裝完重跑偵測。`ifcopenshell` 那一項會實際建一個擠出實體、寫檔、讀回、算體積（應該是 24），通過才算有。只查 IFC 的環境時也可以用原本的 `py -I skills/setup-001-tools/scripts/ifc_env.py --need export|import|all`。

### 4. CADCraft 的 MCP（選用，使用者要求才做）

1. `cadcraft-cli help mcp` 確認有這個子命令；沒有就停止並回報版本。
2. 問使用者要哪一種，再註冊在使用者層級（換資料夾不用重做）：
   - 獨立的伺服器：`claude mcp add --scope user cadcraft -- <cadcraft-cli 完整路徑> mcp`
   - 連到使用者開著的 CADCraft：`claude mcp add --scope user cadcraft -- <cadcraft-cli 完整路徑> mcp --connect 127.0.0.1:7979 --lazy`
3. 重開工作階段，確認有 `mcp__cadcraft__*`，讀它的 schema。
4. 用一張 `working/` 裡的副本試：`open` → `inspect_drawing`（帶 `limit: 0`）→ 不存檔。
5. 把註冊的方式記進工作架構的 `docs/harness/ENVIRONMENT.md`。要不要把 `mcp__cadcraft` 加進 allow 由使用者決定。

### 5. 實際試一次

偵測通過只代表檔案和設定都在。在新的工作階段確認真的能用：

1. 工具清單有 `mcp__rhino__*`。沒有就回到步驟 2，不改走別的路。
2. 照 `ops-001-rhino-cadcraft` 開一個 slot（先啟動 `rhino_dialogs.py watch`）→ 送 `rhino_preflight.py` → 回傳有 Rhino 版本 → `close_slot`。
3. `python scripts/cadcraft_smoke.py`（約半分鐘，檔案寫在暫存資料夾）全部通過。
4. `python scripts/ws.py status`、`python scripts/ws.py check` 都能跑。
5. 把這台電腦量到的版本更新到 `docs/harness/ENVIRONMENT.md`。

### 新同事第一次用

1. 安裝 Git、Python（含 `py` 啟動器）、Claude Code、Rhino 8（含 Rhino MCP Platform）、CADCraft。
2. `git clone <工作架構的網址>`，在那個資料夾開 Claude Code。
3. 說「幫我設定環境」，agent 照上面的步驟 1～5 做。
4. 案件檔不在 git 裡：要用的來源檔自己複製到 `work/<專案>/raw/`（`python scripts/ws.py file <專案> <檔案>`）。
5. 讀根目錄的 `AGENTS.md`，知道 agent 會怎麼工作。

## 怎麼確認做對了

- `setup_check.py --need all` 退出碼 0；選用項目缺的都是使用者說不需要的。
- `configure-tools.ps1 -Mode Check` 全部通過。
- 新的工作階段開得了 Rhino slot、`cadcraft_smoke.py` 通過。
- 這次裝了什麼、改了哪個設定檔，都先問過使用者，回報裡逐項列出。
- `py scripts/test_setup_check.py`、`py scripts/test_ifc_env.py` 通過。驗收題在 [tests.md](tests.md)。

## 限制

- 只支援 Windows（Rhino 用登錄檔偵測，註冊腳本是 PowerShell）。
- 偵測不到 Rhino 的授權狀態，也偵測不到目前的工作階段有沒有 MCP 工具。
- 不安裝 Rhino、Rhino MCP Platform、CADCraft、Claude Code；只告訴使用者缺什麼。
- Codex 目前建不了 Rhino slot（`spawn_slot` 回傳 Win32 error 5），Codex 的 Rhino 註冊只做紀錄。
- `setup_check.py` 只在一台電腦跑過（全部有、只缺選用項目的情況）；缺 Rhino、缺 router 的情況只有程式邏輯的測試。
