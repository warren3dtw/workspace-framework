---
name: ops-001-rhino-cadcraft
description: ops-001-rhino-cadcraft：操作 Rhino MCP 或 cadcraft-cli 之前使用。決定這件事該用哪個工具、依工作大小決定要走多少流程、用一次預檢取得事實、把一件工作寫成一支腳本、遇到逾時或空回傳時怎麼停；附 cadcraft-cli 共用入口（查指令、批次執行、錯誤檢查、來源與交付保護）和 Rhino 預檢、任務腳本骨架。Rhino 建模、DWG 讀取與修改、Make2D、排版、出 PDF 都適用。
metadata:
  version: "0.11.1"
  export: "bare"
  status: "confirmed"
---

# Rhino MCP 與 CADCraft CLI 的操作守則


用完會得到：這件工作該用的工具、一次就夠的預檢結果、一支可重跑的腳本，以及有數值的驗收證據。設定和修復工具連線是另一個技能 `setup-001-tools` 的事。

## 何時使用

- 要操作 Rhino（建模、查詢、Make2D、匯出）或 CADCraft（讀 DWG、修改、排版、出 PDF）之前，不論工作大小。
- 工具呼叫逾時、回傳是空的、slot 不見了，要決定下一步的時候。
- Rhino 跳出視窗（授權提示、確認框）擋住 MCP 的時候：用 `scripts/rhino_dialogs.py` 看是哪個視窗（規則七）。
- 不要用在：工具沒出現或設定壞了（用 `setup-001-tools`）。

## 開始前需要

- 目前工作階段原生注入的 Rhino MCP 工具（名稱是 `mcp__rhino__<工具>`，由外掛安裝時是 `mcp__plugin_<外掛>_rhino__<工具>`）。沒出現就停止並回報。
- `cadcraft-cli`：位置讀環境變數 `CADCRAFT_CLI`。版本以 `--version` 實測為準，和工作架構 ENVIRONMENT 記的不同時先更新 ENVIRONMENT（PROJECT 不記工具版本）。
- 這個技能沒有專案慣例；尺寸、公差、圖層、紙張、比例讀專案的 PROJECT。
- 流程上的規定（第一準則、開工順序、出錯怎麼停、slot 和 lease、使用者要看檔時）以工作架構的 `docs/harness/RHINO.md` 為準；這份技能寫的是怎麼做。兩邊不同時照 RHINO，並把不同的地方記在專案 LOG。

## 規則

### 一、先選工具

| 要做的事 | 用什麼 | 不要用 |
|---|---|---|
| 讀 DWG／DXF：版本、單位、圖層、物件、座標 | `cadcraft_tool.py inspect`（唯讀，幾秒） | Rhino 的 `open_doc`：它是匯入，曾讓 slot 卡住〔經驗〕 |
| 改 DWG、標註、文字、版面、視埠、出 PDF | `cadcraft-cli run`，經 `cadcraft_tool.run()` | 在 Rhino 裡改 DWG |
| 讀 3dm：盤點、量測、取資料 | `run_python` 裡 `RhinoDoc.OpenHeadless(路徑)`，或 `Rhino.FileIO.File3dm.Read` | `open_doc`、`RhinoDoc.Open`、Rhino 指令 `_Open` |
| 建模、修改幾何、Make2D（`HiddenLineDrawing`）、匯出 | `run_python`／`run_csharp` 呼叫 RhinoCommon | `run_command`、`RhinoApp.RunScript`、`rs.Command` |
| 使用者要在 Rhino 視窗裡看結果、看某個 3dm | 腳本把成果寫進 slot 目前的文件（`__rhino_doc__`）；要看某個檔就用 `scripts/rhino_slot.py` 的 `load` 載進自己的 slot（規則 49） | 叫使用者自己開；用 `RhinoDoc.Open` 換掉 slot 的文件 |
| DWG 裡封閉圖形的面積、周長、形心 | `cadcraft_tool.py shapes <dwg> --layer <圖層>`（CADCraft 的 `shapes` 指令，含弧線的精確值） | 取座標自己算、匯入 Rhino 算 |
| DWG 裡沒有封閉的線段圍成的範圍 | CADCraft 的 `loops` 指令：回傳圍成的迴圈、面積，以及沒接上的缺口位置 | 逐線描一次 |
| 在 DWG 裡找文字和它的位置 | `cadcraft_tool.py texts <dwg> --contains <字>`（`texts` 指令） | 讀全部物件再篩 |
| 哪些圖層、block、字型、線型有用到 | CADCraft 的 `usage` 指令 | 逐一查 |
| 其他計算（3D、體積、投影） | 需要 Rhino 幾何運算才進 Rhino，用座標建幾何，不匯入 DWG | 為了一個數字開檔匯入 |

1. Rhino 只用 SDK，不下指令。互動提示（選取、選項、對話框）MCP 無法回應，會佔住 slot。〔經驗；官方文件也建議用 API 取代 `RunScript`〕
2. `open_doc` 實際是匯入（`doc.Import`），不採用檔案的單位和公差，`clearFirst` 也可能留下重複物件；腳本裡的 `RhinoDoc.Open` 會換掉文件，router 會失去這個 slot。〔來源：Rhino MCP 原始碼庫的問題回報；經驗〕
3. 腳本一律用注入的 `__rhino_doc__`，不用 `scriptcontext.doc`、`RhinoDoc.ActiveDoc` 或 `rhinoscriptsyntax`。〔來源：`run_python`、`run_csharp` 的工具說明〕
4. `cadcraft-cli` 的 `run --export` 和 `convert` 只輸出模型空間；正式圖紙用 `plot` 指定版面（Layout）。〔來源：CADCraft 文件；經驗〕

### 二、依工作大小決定流程

工作分三級，級別只影響要寫多少文件，不影響安全規則（來源唯讀、交付不覆寫、只用 SDK、每次帶 slot）。分級的定義在工作架構的 DEVELOPMENT「工作分級」；沒有那份文件時照下表。

| 級別 | 判斷 | 要做的 |
|---|---|---|
| 查詢 | 只讀取，不產生要交付的檔案 | 直接做，回答時附數值和來源檔。不開計畫、不寫 LOG |
| 小任務 | 一次對話做得完，範圍和驗收使用者一句話說得清楚，不改已確認的規格 | 不開計畫。做完在專案 LOG 記一筆：做了什麼、來源和成果的路徑與 SHA256、怎麼驗證的 |
| 計畫 | 跨對話、有多個階段、要交付整套圖或影片、或改了已確認的規格 | plan／specs／tasks 全流程 |

5. 不確定是哪一級時問一句，不自行升級成計畫。

### 三、用最少的呼叫

6. **預檢只做一次**：`list_slots` 確認 slot，接著把 `scripts/rhino_preflight.py` 的內容傳給 `run_python`。它一次回傳版本、文件路徑、單位、公差、未存修改、物件數（含隱藏和鎖定）、圖層數。同一個工作階段、同一個 slot 不重做；文件換了才重做。新開的 slot 接著用 `rhino_slot.py` 的 `claim` 寫入標記（規則 50）。
7. **一件工作一支腳本**：把要做的事寫成一支腳本、一次送出，最後 `print` 一段 JSON 結果（數量、尺寸、路徑、SHA256）。不要一個物件一次呼叫，也不要先送一小段「試試看」再送正式的。照 `scripts/rhino_task_template.py` 的骨架寫。
8. **不用截圖當檢查**：數量、尺寸、範圍用 SDK 的數值確認。`get_viewport_image` 會改視圖設定並把文件標成已修改，回傳也可能超過上限〔經驗〕。真的需要看圖時用預設的小尺寸（480×270），或在腳本裡把視圖存成圖檔再讀檔。
9. **CADCraft 不要整份讀指令目錄**：目錄有四百多個指令。用 `cadcraft_tool.py find <關鍵字>` 只看符合的幾列（結果依版本快取）；CLI 本身也有 `cadcraft-cli commands <關鍵字> --compact`。先找有沒有現成的查詢指令（`shapes`、`loops`、`texts`、`usage`、`dist`、`area`）再決定要不要自己算。
10. **CADCraft 一次送完**：同一張圖的指令放在同一次 `run`。每次 `run` 都是新的工作階段，目前圖層、樣式、變數不會留到下一次，要在指令開頭設定。指令太多時 `cadcraft_tool.run()` 會自動分批，用 `restore` 指定每批開頭要重送的指令。
11. **指令很長時用腳本檔**：`cadcraft-cli run` 接受 `--script-file <檔案.scr>`，和 `--cmd` 依指令列的順序執行；`{last}` 會代入前一個 `--cmd` 回傳的 handle。〔來源：CADCraft 文件；待本機查證〕
12. **腳本留在專案裡重用**：一次性的指令也寫成腳本放 `working/<日期_內容>/script/`，下次同類工作改參數重跑，不重新摸索。

### 四、寫入的保護

13. `raw/` 唯讀。要改先複製到 `working/<日期_內容>/`。`cadcraft_tool.run()` 和腳本骨架都會拒絕寫進 `raw/`。
14. `output/` 裡已經有的檔案不覆寫，用 `cadcraft_tool.next_version()` 取沒用過的版本號。
15. `cadcraft-cli` 的 `--save` 預設拒絕存回輸入檔，要加 `--in-place`；但放在 `--cmd` 裡的 `saveas`、`qsave` 不受這個檢查，不要用它們存檔，存檔一律用 `--save`。〔來源：CADCraft 文件〕
16. 另存 DWG 時明確指定版本（`saveas` 的 `version`），不依賴預設值。〔來源：CADCraft 說明；待本機查證〕

### 五、出錯時怎麼停

17. **一次呼叫的上限是五分鐘**（Claude Code 以 `MCP_TOOL_TIMEOUT` 設定；router 自己也有上限）。預期會超過的工作（大模型的 Make2D、網格匯出）先拆小：分樓層、分批、降低網格密度，並在送出前告訴使用者預計多久。逾時不代表腳本停了，Rhino 可能還在跑。
18. **同一步最多重試一次**，重試前先找原因：`list_slots` 看 slot 還在不在、`get_context` 看文件狀態。第二次還是失敗就停止並回報現象和已排除的原因，不換另一種做法碰運氣。
19. **空回傳**：`run_python`／`run_csharp` 回傳空的，是腳本沒有 `print`，或 slot 的腳本佇列被前一個操作（多半是開檔或匯入的對話框）卡住。先確認腳本有印結果：每一支送進 `run_python` 的腳本，連幾行的查詢也一樣，都包在 `try/except`，例外時印 `traceback.format_exc()`（骨架 `rhino_task_template.py` 的最後一段可以直接抄），出錯才不會看起來像空回傳。確認是卡住就不再對這個 slot 送腳本，先跑 `rhino_dialogs.py list` 看 Rhino 有沒有開著對話框（規則七），把視窗標題和按鈕回報給使用者。沒有對話框、送 `print("ok")` 也是空的，照規則 29a 送一次 Esc。〔經驗〕
20. **剛建立的 slot 第一次呼叫失敗**（`rhino_closed`）是已知現象：重新 `list_slots`，確認 slot 仍是自己建立的（不是別的 router 接管的）再重試一次。〔經驗；來源：Rhino MCP 原始碼庫的問題回報〕
21. **`cadcraft-cli` 的錯誤要看兩個地方**：退出碼（1 是指令失敗、2 是用法錯誤，訊息在 stderr），以及 stdout 每列 JSON 裡的 `error`。沒有結果的指令不會印任何一列，所以回傳列數少於指令數不代表失敗。`cadcraft_tool.run()` 兩個都檢查，有錯就停，後面的批次不送。
22. 做不到就說做不到。SDK 沒有對應功能、工具沒注入、Codex 建不了 slot，都停止並回報，不改走指令、鍵盤模擬或手動啟動 router。例外只有規則七的兩件事：白名單裡的對話框可以用 `rhino_dialogs.py` 關掉；腳本卡住又沒有對話框時可以送一次 Esc（規則 29a）。

### 六、CADCraft 的 MCP 模式

`cadcraft-cli mcp` 是 CLI 內建的 MCP 伺服器：圖面在多次呼叫之間保持開啟，不必每次重開檔、重設圖層。本機有沒有註冊、怎麼註冊的（獨立的伺服器，或用 `--connect` 連到使用者開著的 CADCraft），看工作架構的 ENVIRONMENT，並以工作階段裡有沒有 `mcp__cadcraft__<工具>` 為準。設定方式見 `setup-001-tools`。

23. **什麼時候用哪一個**：要來回試的工作（調版面、調標註位置、邊改邊看）用 MCP；可以一次寫完、之後要重跑的工作（整張圖的建立、批次出 PDF）用 CLI 腳本。MCP 做過、之後還會重做的事，收斂後寫成 CLI 腳本存進專案。
24. **工具**：`open {path}`、`save {path?}`、`execute {command, params}`（任何指令，不會跳對話框）、`list_commands {filter?}`、`inspect_drawing`、`query_entities`（可用圖層、類型、視窗篩選，分頁）、`find_text`、`render`（回傳 PNG，可指定 `window` 和 `plot_style`）。用 `execute`，不用 `command_line`（它模擬鍵盤輸入，空白等於 Enter，容易誤觸）。
25. **MCP 的 `save` 沒有 CLI 的保護**：它直接寫到目前的檔名。所以只 `open` 放在 `working/` 的工作副本，不直接開 `raw/` 或 `output/` 的檔案來改；交付另存新版本。正式 PDF 仍用 `plot` 指定版面，`save` 到 `.pdf` 是匯出目前畫面，不是圖紙。
26. **失敗的樣子**：指令失敗回傳 `isError: true` 和訊息；參數型別錯是 JSON-RPC 錯誤 `-32602`。兩種都不要原樣重試，先看訊息。
27. MCP 註冊成 `--connect` 時，連到的是使用者正在用的 CADCraft 視窗：只在使用者要看著 agent 畫、或明講要用 MCP 時才用它；其餘的工作用 CLI（每次 `run` 是獨立的工作階段，不碰使用者的視窗）。
27a. **MCP 工具的幾個行為**（cadcraft-cli 0.17.1）：`inspect_drawing` 預設回傳約 100 KB，要帶 `limit: 0`；不認得的參數不報錯、直接被忽略（`find_text` 的參數是 `contains`，寫成 `text` 會回傳全部文字），所以結果多得不合理時先查參數名稱；`save` 不帶路徑直接寫回原檔、不能指定版本，另存用 `execute` 的 `saveas`；文字樣式清單用 `style.list`，圖層清單用 `layer {}`；`mtext` 不帶 `height` 時用 TEXTSIZE。伺服器自己的說明建議用 `command_line`，不要照做（規則 24）。

### 七、Rhino 跳出視窗時

Rhino 或外掛跳出的視窗（授權過期、確認框、錯誤訊息）MCP 看不到也回應不了，呼叫會一直等到逾時。`scripts/rhino_dialogs.py` 從外面讀 Rhino 程序的視窗，只用 Python 標準庫，只能在 Windows 執行。

28. **開 Rhino 之前先啟動監看**：`spawn_slot` 之前，在背景執行 `py <技能目錄>/scripts/rhino_dialogs.py watch --seconds 150 --log <暫存檔>`，再呼叫 `spawn_slot`。啟動時跳出的視窗符合白名單就會被關掉，其餘寫進紀錄。`spawn_slot` 回來後讀紀錄，有 `not_whitelisted` 或 `failed` 就回報。router 等 Rhino 啟動的上限是 120 秒，逾時回報 `startup_timeout`。
29. **呼叫逾時或空回傳時先看視窗**：`py <技能目錄>/scripts/rhino_dialogs.py list`（唯讀）。有對話框就把標題、文字、按鈕回報給使用者；沒有對話框才往別的原因查。這一步不算重試。
29a. **沒有對話框、腳本還是卡住時送一次 Esc**：`py <技能目錄>/scripts/rhino_dialogs.py esc --pid <自己 slot 的 PID>`（PID 從 `list_slots` 取）。它只對那個 Rhino 的主視窗用 PostMessage 送 Esc，不搶焦點；那個程序有對話框時拒絕。送完用 `run_python` 送 `print("ok")` 確認；仍是空的就停止，請使用者在 Rhino 按 Esc。只送給自己的 slot，保護機制會擋沒帶 PID 的 esc。
30. **只關白名單裡的**：`rhino_dialogs.py dismiss` 只處理 `scripts/rhino_dialog_whitelist.json` 列出的視窗（標題完全相同，而且指定的文字都出現），其餘一律不碰。關閉的方式是直接觸發按鈕或送關閉訊息；不送按鍵、不移動滑鼠、不用截圖找座標點擊。
31. **白名單只收關掉不會遺失資料的視窗**：授權或更新提示、外掛的啟動通知可以收；存檔確認、覆寫確認、刪除確認、錯誤訊息不收，遇到就停下來回報。新增一條要先問使用者，並在這個技能的 CHANGELOG 記一筆；不為了讓工作繼續而自己加。
32. **能消除來源就消除**：同一個視窗每次啟動都出現時，告訴使用者來源（例如停用過期的外掛、更新授權）。白名單是繞行，不是修正。

### 八、從模型到圖紙的共用函式

「建模 → Make2D → 標註排版 → PDF」這段流程裡工具本身都很快（建模和 Make2D 各一次呼叫、CADCraft 建圖不到一秒、出一張圖 0.2 秒），時間花在重寫樣板程式、抄座標和反覆調整標籤位置；下面兩支函式庫把這些收起來。

33. **Rhino 的腳本放在檔案裡，用 `scripts/rhino_run.py` 送出**：腳本寫在 `working/<日期_內容>/script/`（或技能的 `scripts/`），`run_python` 只送幾行：設 `WS_ROOT`、設 `RUN`（腳本路徑、專案、agent、變數）、`exec` `rhino_run.py`。它會先核對 slot 的標記（專案和 agent，只讀取的設 `readonly`），執行腳本，出錯時印一列帶 traceback 的 JSON。腳本的參數有兩種給法：`vars` 設成全域變數（新寫法，大寫變數）；`override` 把腳本開頭「NAME = 值」那一行換掉（舊寫法）。腳本裡要用共用函式時 `import rhino_common as rc`（列舉含隱藏和鎖定、刪除、核對標記、另存讀回、`emit()` 印結果），不要每支腳本各寫一份。
34. **Make2D 用 `rhino_draw_lib.make2d()`**：給它實體、視圖（視線方向、上方、要不要剖切、哪些圖層畫隱藏線）和填充設定，它寫出一份 DWG 和一份報告（JSON）。直線寫成 LINE；視圖自動拉開距離；報告裡有每個視圖的位置（offset）和範圍（bbox）。
35. **排版腳本讀報告，不抄座標**：每個視圖用它自己的座標寫標註，再加上報告裡的 offset。視圖位置改了，標註跟著走。
36. **標註和圖紙用 `cadcraft_sheet`**：`dim_chain()` 連續尺寸（會擋下量到 0 的寫法）、`label()`／`label_column()` 文字加引線（字寬用字型量，一欄標籤自動排到引線不交叉）、`sheet()` 圖框、標題欄和視埠（視埠中心由內容範圍算，放不下會報錯）、`preview()` 試出圖成 PNG、`plot_merged()` 正式出圖並合併成一份 PDF。
37. **先 `preview` 再 `plot`**：`preview` 出在工作資料夾，看圖調整；滿意了才 `plot` 到 `output/` 的新版本。工作 DWG 每次重建用新的版本號。
38. **看模型用 `rhino_draw_lib.capture()`**：把視圖存成 PNG 再用讀檔工具看。`get_viewport_image` 640×480 就超過回傳上限。
39. **Make2D 的線數每次會差幾條**：同一個模型重跑，`HiddenLineDrawing` 切出來的線段數不固定（實測 568～576）。驗收比的是各視圖的範圍、填充數、DWG 讀回的物件數等於寫入數，不是和上一次的線數相同。

### 九、出圖後的文字檢查與全彩物件

40. **出 PDF 後一定跑文字碰撞檢查**：`python scripts/pdf_check.py clash <檔.pdf>`。它找文字被線穿過、文字疊到文字（含超出圖號圈、標題欄換行疊字），只碰到邊不算（底線、引線接到文字尾）。0 處才算通過；換字型、改字高、移動文字或引線之後必跑。原圖本來就有的碰撞也列給使用者。
41. **換字型會讓文字變寬**：同一字高，正黑體比 Arial、Arial Narrow 寬。圖號圈裡的圖號用 Arial Narrow 粗體（`ARIALNB.TTF`）；原本設計成一行的 MText（沒有換段、用原字型量放得下文字框）把文字框寬設 0，不讓 CADCraft 自己換行；靠右或置中對齊的文字要確認沒有超出視埠被裁。
42. **全彩物件用疊印保留顏色**：CADCraft 用色彩相依 CTB 出圖時，全彩（RGB）物件先換成最接近的色號再查表（AutoCAD 保留全彩顏色），彩色標誌會印成黑色。另出一份「線寬照表、顏色用物件原色」的 PDF，用 `pdf_check.py overlay` 把全彩物件的範圍疊回正式 PDF；不改 DWG 的顏色。
43. **改不到的屬性先查回來**：`properties.set` 遇到不支援的欄位（文字的 `style`、多重引線的 `leaders`）會回 `changed: 1` 但沒有改。改完一定用 `entities`／`texts` 讀回核對；CADCraft 沒有指令可改的，DWG 轉 DXF 改群碼再轉回（先驗證來回轉換出圖逐像素相同）。

### 十、大模型分階段建、和子 agent 分工

適用於上萬件的模型和它的圖面。

44. **子 agent 可以操作 Rhino，由主 agent 開好 slot 分給它**（規則 57～61）。子 agent 的腳本失敗時，回報的要是「哪一件」，不是只有例外訊息。大模型的重建由一個 agent 分階段做還是分給幾個子 agent，看各階段能不能照圖層分開。
45. **大模型拆成階段，每階段遠低於一次呼叫的上限**。規則 17 的上限下，依構件類別分階段，每階段在 `RhinoDoc.CreateHeadless` 的新文件建、存成階段檔，彼此不依賴；失敗只重跑那一階段，最後合併成正式檔。匯出這類一次做不完的工作給時間預算，超過就存進度、回傳「沒完成」，同樣的變數再呼叫一次接著做。〔經驗〕
46. **載入程式的變數不要和腳本的全域名稱撞**。`exec` 和載入程式共用一個命名空間，腳本在最外層定義的名稱會蓋掉載入程式設的變數（或反過來）。腳本的工作全部包在一個函式裡（`def _main(g)`，用 `g.get("STAGE")` 讀變數），最外層只留 import 和底線開頭的函式；載入變數一律大寫。〔經驗〕
47. **薄板不用布林，改用幾何切分**。面板、面材這類薄件被開口切時，布林差集常失敗；在純 Python 端（不經 Rhino）把板拆成幾塊、各自是一件。和構件不相交的切除體先丟掉（見下表）。結構構件的布林失敗要中斷並回報是哪一件；非結構的可以用不切的原件加入、標屬性、列在報告裡。〔經驗〕
48. **Make2D 的範圍框裁切失敗時，改用六個平面依序裁切**。細部要先用範圍框把模型裁小再投影；`Brep.CreateBooleanIntersection(實體, 範圍框)` 常回傳空的。失敗時依序用範圍框的六個面 `Brep.Trim` 再 `CapPlanarHoles`（整件在平面保留側的不切）。兩種都失敗的件數記在報告，逐張看圖確認缺的不影響判讀；缺到看不懂就換視線方向或範圍框重投影。〔經驗〕

### 十一、自己的 slot：標記、重置、載入

在 Rhino 8 用測試檔實測過（含鎖定圖層、關閉圖層、隱藏物件、鎖定物件、block、群組、Named View）。

49. **使用者要看某個 3dm 時用 `rhino_slot.py` 的 `load`**：它把 slot 重置成空白文件，用 `OpenHeadless` 讀檔案的單位、公差、件數、Named View 和 Notes，設好單位後用 SDK 的 `doc.Import` 把檔案帶進來（圖層、block、群組、鎖定和關閉的狀態都保留），補上 Named View（匯入不會帶），寫入標記，最後核對物件數、各類型件數、圖層數和檔案相同。不一件一件刪，也不自己寫複製圖層的程式。slot 原本的內容有沒存的修改時它會拒絕：先另存新版本，再帶 `DISCARD=True`。Rhino 標題會顯示「未命名」，要先告訴使用者，並請他不要按 Ctrl+S。
50. **改 slot 的文件之前先核對標記**：標記記著專案、agent（`main`、`sub-1`…）、來源檔。用 `rhino_run.py` 送腳本時它會核對；自己送的腳本開頭呼叫 `rhino_slot.check(doc, 專案, agent)`。標記不見或不是這個專案的，代表使用者在這個視窗開了別的檔；agent 不對代表送錯 slot。停下來問使用者，不送修改。只用 `OpenHeadless` 處理別的檔案、不碰 slot 文件的腳本不用核對。
51. **刪除和列舉都含隱藏、鎖定**：列舉用 `rhino_slot.all_objects()`（或骨架裡同名的函式）；刪除用 `doc.Objects.Delete(物件, True, True)`，第三個參數讓隱藏、鎖定、在鎖定或關閉圖層上的物件也刪得掉。用預設的列舉或只傳 ID 的 `Delete`，會留下這些物件。〔實測：鎖定圖層上 3 件、關閉圖層上 4 件、隱藏和鎖定物件各 1 件，一次刪完剩 0 件〕
52. **改圖層的鎖定和可見性**：改完屬性要 `doc.Layers.Modify(layer, index, True)`；新建的圖層要關掉時，先 `SetPersistentVisibility(False)` 再 `Modify`。存檔後用 `OpenHeadless` 讀回確認。

### 十二、slot lease：多個專案、多個工作階段同時用 Rhino

lease 是本機的一份登記表（`.runtime/rhino-mcp/leases.json`，不進 git）：一個 agent 一筆，記專案、owner、role、Rhino 的 PID 和 port、負責的範圍，避免兩個 agent 操作到同一個 Rhino、或改到同一個範圍。同一個專案可以同時有好幾筆。腳本是 `scripts/rhino_slot_lease.py`。

53. **會修改或存檔的工作，開好 slot 就登記**：

    ```powershell
    py <技能目錄>/scripts/rhino_slot_lease.py --repo-root . claim --project <專案> --owner <工作階段識別> --client claude --router-id <router 識別> --role main --slot <slot-id> --rhino-pid <pid> --port <port> --document <相對路徑> --write-scope <說明>
    ```

    `owner` 和 `router-id` 要能分辨這一個工作階段，不能只寫 `claude` 或 `codex`。`--role` 主 agent 是 `main`，分給子 agent 的 slot 是 `sub-1`、`sub-2`…；`--write-scope` 寫這個 agent 負責的圖層或樓層。把回傳的 lease ID 記下來，釋放時要用。只讀取的查詢不必登記。
54. **claim 回報衝突就停**：同一個 Rhino（PID、port）已經有 lease、同一個 agent 已經有另一個 slot、或同一個專案已經有人登記了一樣的寫入範圍時，把 lease ID 和衝突的欄位告訴使用者；不關閉、不接管、不自動清除。`list` 會標出 Rhino 程序已經不在的 lease，列給使用者，使用者同意才 `release`。
55. **用 `list_slots` 的實際值 `verify`**，再做預檢。lease 不取代 MCP 的實測。
56. **做完先另存並讀回驗證（`rhino_slot.py` 的 `save`），視窗留著**。使用者說關、或對話結束前問過，才 `close_slot`，最後 `release --lease-id <ID> --owner <同一個 owner>`。工作階段異常結束留下的 lease 由使用者核對後處理，不因為時間久就自動清掉。

### 十三、好幾個 slot：另一個 agent、主 agent 帶子 agent

在 Rhino 8 用兩個 slot 實測過（主 agent 和一個子 agent）。流程上的規定在 RHINO「一個 agent 一個 slot」。

57. **一個 agent 一個 slot，認 PID 和標記**：`spawn_slot` 之後記下 PID。router 會把 slot 改名、改列成 `adopted`（例如從 aardvark 變成 axolotl），它還是同一個 Rhino、照常可用。名稱對不上時 `list_slots` 找同一個 PID，送 `rhino_slot.py` 的 `whoami`，PID 和標記都是自己的才繼續。變成 `adopted` 之後 `close_slot` 會被拒，要關時請使用者關那個視窗。
58. **主 agent 開好 slot 再分配**：要幾個子 agent 就開幾個，但**一個工作階段預設最多 3 個 slot**（主 agent 1 個、子 agent 2 個）。開之前把數量告訴使用者；要開第 4 個以上先問，同意後 `claim` 加 `--user-approved-slots <總數>`。模型檔超過 200 MB 時，開第 2 個之前先跑 `python scripts/ws.py mem --need <slot 數 × 檔案大小 × 3，換成 GB>`，不夠就把數字告訴使用者、問一次。需要的子 agent 比 slot 多時，分批做，不多開。每個登記 lease（role `sub-N`、各自的 `write_scope`），用 `load` 帶 `AGENT="sub-N"` 把底圖載進去。交給子 agent 的說明要有：slot 名稱和 PID、專案、`AGENT`、負責的圖層、不能碰的 slot、零件檔的路徑。子 agent 的工具是延遲載入的，說明裡叫它先用 ToolSearch 載入 `mcp__rhino__list_slots`、`mcp__rhino__run_python`。
59. **各做各的圖層**：每個 agent 只在自己負責的圖層新增或修改。底圖的物件不要動；要改底圖上的構件時，回報給主 agent，由主 agent 在主 slot 改。
60. **零件檔**：子 agent 做完用 `ACTION="export"`、`LAYER_RE`（自己的圖層）、`OUT`，把那些圖層上的物件存成零件檔，回傳件數和 SHA256。隱藏的物件也會寫進去，但零件檔裡會變成顯示的，圖層的鎖定狀態也不保留。〔實測：4 件，其中 1 件隱藏、1 件在鎖定圖層，都寫得出去；第一版漏掉隱藏的那件，讀回核對抓到〕
61. **合併**：主 agent 用 `ACTION="merge"`、`PARTS=[零件檔…]`，一個一個匯進主 slot；每個零件檔多出來的件數要等於它的件數，不等就停。同一個零件檔（看 SHA256）不會併兩次。併完 `save` 成新版本，把各零件的件數和總件數回報給使用者。

## 步驟

1. 判斷級別（規則二）和工具（規則一）。
2. Rhino：`list_slots` → 本專案沒有 slot 就先在背景啟動 `rhino_dialogs.py watch`（規則 28），再由原生 router 建立並登記 lease（規則 53～56；只讀取的查詢級工作不必登記 lease，但仍要用自己建立的 slot）→ `run_python` 送 `scripts/rhino_preflight.py` → 把檔案 `load` 進 slot（或對空白的 slot `claim`），寫入標記（規則 50）。開 slot 和開 3dm 之前不用查記憶體。會改模型的工作在 slot 的畫面上做，不在背後用 `OpenHeadless` 改完才存檔（RHINO「在畫面上做」）。
3. CADCraft：`python scripts/cadcraft_tool.py doctor`；要找指令時 `find <關鍵字>`；看圖時 `inspect <dwg> --layout <版面>`。
4. 把工作寫成一支腳本，用 `rhino_run.py` 送（規則 33）：Rhino 的腳本用 `rhino_common.py` 的函式，或照 `scripts/rhino_task_template.py` 的骨架；CADCraft 在專案腳本開頭 `import cadcraft_tool as cc`，用 `cc.run(圖, [cc.cmd(...), ...], save=新檔)`。
5. 送出一次，讀回傳的 JSON。數值不符就改腳本重跑，不手動補救。
6. 驗收：DWG 存後用 `inspect` 重開確認；PDF 直接解析和渲染檢查；3dm 記物件數和 SHA256。
7. 依級別記錄（規則二）。發現這份技能沒涵蓋的工具行為，記在專案 LOG，附版本。

## 已知的工具行為

Rhino、Rhino MCP、Grasshopper 工具、cadcraft-cli 各版本實測到的怪行為和對應做法，整理在 [references/tool-behaviors.md](references/tool-behaviors.md)。都和版本有關，換版本要重新查證。不用整份讀：工具的結果和預期不同時，用工具名稱或 API 名稱在那個檔案裡搜尋。

## 怎麼確認做對了

- 一件小任務的 Rhino 呼叫在個位數：`list_slots`、預檢、一到兩次工作腳本、必要時一次驗證。
- 沒有 `run_command`、沒有 `open_doc`、沒有手動啟動的 router；每次 Rhino 呼叫都帶 slot。
- 改 slot 文件的腳本都經過 `rhino_run.py`（或開頭有 `rhino_slot.check()`）；列舉和刪除都含隱藏、鎖定的物件。
- 使用者在畫面上看得到每一步；每個階段有一份 `save` 出來的新版本，回報裡有路徑和 SHA256。
- `raw/` 的 SHA256 前後相同；`output/` 沒有被覆寫的檔案。
- 回報裡的每個「通過」都有數值或檔案可查；沒跑的檢查標「未執行」。
- Rhino 啟動或呼叫卡住時，回報裡有 `rhino_dialogs.py` 讀到的視窗標題；被關掉的視窗都在白名單裡。
- `python scripts/test_rhino_slot_lease.py`、`python scripts/test_cadcraft_tool.py`、`python scripts/test_rhino_dialogs.py`、`python scripts/test_cadcraft_sheet.py`、`python scripts/test_pdf_check.py` 通過。驗收題在 [tests.md](tests.md)。

## 限制

- `rhino_preflight.py` 在 Rhino 8.35 實機跑過，回傳正常；`rhino_task_template.py` 還沒有實機跑過，第一次使用時把結果記在專案 LOG。`rhino_slot.py` 的載入在 Rhino 8 用小的測試檔和一千多件（約 20 MB）的模型跑過；幾百 MB、上萬件的檔案還沒試過，第一次用在大檔時把耗時記在專案 LOG。`save`、`export`、`merge`、`rhino_run.py`、`rhino_common.py` 只用幾件的測試模型試過；兩個 agent 改同一個真實模型還沒做過。
- `rhino_draw_lib.py` 和 `cadcraft_sheet.py` 只在一個案例（全部是平面構件的細部）用過：曲線的投影、block、很大的模型都沒有試過。`cadcraft_sheet.sheet()` 畫的是簡單的圖框，不是正式圖框；正式圖框用自己的範本。
- `rhino_dialogs.py` 讀得到傳統視窗（Win32、MFC、WinForms）的文字和按鈕；WPF 的視窗改用 UI Automation 讀，這條路只用測試視窗試過，沒有遇過真的 Rhino 視窗。讀不到文字的視窗不會被關。
- `rhino_dialogs.py` 只管 `Rhino.exe` 自己的視窗；Rhino 整個沒有回應（計算中）、或視窗屬於別的程序（授權管理程式）時看不到。
- `cadcraft_tool.py` 用假的 CLI 測過流程，沒有用真的 `cadcraft-cli` 跑過；回傳格式以實測為準，和這裡寫的不同時改腳本並升版本。
- 「已知的工具行為」是個案經驗和文件摘錄，不是通用規範；字高、比例、字型這類數值不放在這裡，讀專案的 PROJECT。
- 這份技能管不到權限和 hook（自動執行的腳本）；那些在工作架構的設定裡。
